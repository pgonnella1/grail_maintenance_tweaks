#!/usr/bin/env python
# encoding: utf-8

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date as Date
from enum import Enum
from typing import Dict, List, Set

from config.constants import (
    ALLOWABLE_AN_STATUSES,
    AN_STATUS,
    BENIGN_AN_STATUSES,
    DELAYED_POSTING_ALLOWANCE,
    ISSUE_STATUS,
    MAX_ERROR_TOLERANCE,
    NON_PROBLEMATIC_AN_STATUSES,
    OVERLAP_SCENARIO,
    PARALLEL_LOOKBACK,
    PROGRESSIVE_AN_STATUSES,
    SQS_CYCLING_ALLOWANCE,
    TERMINAL_AN_STATUSES,
)
from factory.adhoc_request_manager import AdhocRequestManager
from src.datasets import (
    ANMicrodata,
    ANProblems,
    CreationRegistry,
    IssueMicrodata,
    ParallelIssues,
    WrinitMicrodata,
)
from src.standards import IssueIdentifier


@dataclass
class AnomalyReport:
    triggered: bool
    report: List[str]


PROCESSING_UNIT = Enum("PROCESSING_UNIT", ["ISSUE", "AN"])


class AnomalyDetector(ABC):

    @property
    @abstractmethod
    def unit(self) -> PROCESSING_UNIT:
        pass

    @property
    @abstractmethod
    def green_report(self) -> AnomalyReport:
        pass

    @property
    @abstractmethod
    def red_report_intro(self) -> List[str]:
        pass

    @abstractmethod
    def detect_triggers(self) -> Set[str]:
        pass

    def compile_error_report(self, triggers: Set[str], verbose: bool) -> AnomalyReport:
        report = self.red_report_intro
        if len(triggers) <= 30 or verbose:
            report.append(
                f"The following {len(triggers)} {self.unit.name}s are affected:\n"
            )
            for trigger in triggers:
                report.append(f"\t- {trigger}")
        else:
            report.append(f"\n{len(triggers)} {self.unit.name}s are affected")
            report.append("Showing the first 5 examples:\n")
            for i, trigger in enumerate(triggers):
                if i > 4:
                    break
                report.append(f"\t- {trigger}")
        return AnomalyReport(report=report, triggered=True)

    def compile_report(self, verbose: bool = False) -> AnomalyReport:
        triggers = self.detect_triggers()
        return (
            self.compile_error_report(triggers=triggers, verbose=verbose)
            if len(triggers) > 0
            else self.green_report
        )


class ErrorDetector(AnomalyDetector):
    pass


class WarningDetector(AnomalyDetector):
    pass


@dataclass
class ProcessingStuck(ErrorDetector):
    an_microdata: ANMicrodata

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.AN

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(
            report=["All records have been forwarded for processing"], triggered=False
        )

    @property
    def red_report_intro(self) -> List[str]:
        return ["*** Processing appears to be stuck ***"]

    def detect_triggers(self) -> Set[str]:
        return {
            f"{k} --> {v.status.name}"
            for k, v in self.an_microdata.index.items()
            if v.status not in PROGRESSIVE_AN_STATUSES
        }


@dataclass
class IssueReset(ErrorDetector):
    wrinit_microdata: WrinitMicrodata
    creation_registry: CreationRegistry

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.ISSUE

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(report=["No reposted issues detected"], triggered=False)

    @property
    def red_report_intro(self) -> List[str]:
        return ["*** Detected Likely Issue Repostings ***"]

    def detect_triggers(self) -> Set[str]:
        return {
            wrinit_key
            for wrinit_key, wrinit_issue in self.wrinit_microdata.index.items()
            if wrinit_key in self.creation_registry.index
            and wrinit_issue.dtmagstart
            > self.creation_registry.index[wrinit_key].creation_date
        }


@dataclass
class SystemicAnomaly(ErrorDetector):
    an_microdata: ANMicrodata

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.AN

    @staticmethod
    def formulate_headline(error_pct: float, comparison: str) -> str:
        return f"Error percentage of {error_pct} " f"{comparison} {MAX_ERROR_TOLERANCE}"

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(
            report=[
                self.formulate_headline(
                    error_pct=self.an_microdata.error_pct,
                    comparison="falls below acceptable tolerance of",
                )
            ],
            triggered=False,
        )

    @property
    def red_report_intro(self) -> List[str]:
        print("Detailed error distribution:")
        self.an_microdata.tabulate_statuses()
        print("\n")
        return [
            self.formulate_headline(
                error_pct=self.an_microdata.error_pct,
                comparison="exceeds maximum tolerance of",
            )
        ]

    def detect_triggers(self) -> Set[str]:
        return (
            {
                f"{k} --> {v.status.name}"
                for k, v in self.an_microdata.index.items()
                if v.status not in BENIGN_AN_STATUSES
            }
            if self.an_microdata.error_pct > MAX_ERROR_TOLERANCE
            else set()
        )


@dataclass
class UnexcusedAbsence(ErrorDetector):
    wrinit_microdata: WrinitMicrodata
    creation_registry: CreationRegistry

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.ISSUE

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(
            report=["All issues expected by the Wrinit query found in Grail"],
            triggered=False,
        )

    @property
    def red_report_intro(self) -> List[str]:
        return ["*** GrailDB is missing issues ***"]

    def detect_triggers(self) -> Set[str]:
        return {
            "{} - dtmagstart = {}".format(
                issue_key, self.wrinit_microdata.index[issue_key].dtmagstart.isoformat()
            )
            for issue_key in self.wrinit_microdata.keys - self.creation_registry.keys
            if not self.wrinit_microdata.index[issue_key].posted_late
        }


@dataclass
class ForgottenIssue(ErrorDetector):
    wrinit_microdata: WrinitMicrodata
    issue_microdata: IssueMicrodata
    arm: AdhocRequestManager

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.ISSUE

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(
            report=["All issues expected by the Wrinit query found in Grail"],
            triggered=False,
        )

    @property
    def red_report_intro(self) -> List[str]:
        return ["*** Grail appears to have forgotten about some issues ***"]

    def detect_triggers(self) -> Set[str]:
        forgotten_issues = [
            self.wrinit_microdata.index[key]
            for key in self.wrinit_microdata.keys - self.issue_microdata.keys
            if not self.wrinit_microdata.index[key].posted_late
        ]

        scenarios: Dict[IssueIdentifier, OVERLAP_SCENARIO] = (
            self.arm.compare_an_members(
                issues=[issue.identifier for issue in forgotten_issues]
            )
        )

        return {
            "{} - dtmagstart = {} [{}]".format(
                issue.key,
                issue.dtmagstart.isoformat(),
                scenarios[issue.identifier].name,
            )
            for issue in forgotten_issues
        }


@dataclass
class CINAHLMisdirect(ErrorDetector):
    parallel_issues: ParallelIssues
    issue_microdata: IssueMicrodata

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.ISSUE

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(
            report=[
                "Detected no issues flagged as procnum 32 within "
                f"the past {PARALLEL_LOOKBACK.days} days"
            ],
            triggered=False,
        )

    @property
    def red_report_intro(self) -> List[str]:
        return ["*** Detected issues flagged as procnum 32 ***"]

    def detect_triggers(self) -> Set[str]:
        return {
            issue.key
            for issue in self.parallel_issues.index.values()
            if (issue.requires_cinahl)
            and not (
                self.issue_microdata.index[issue.key].status
                == ISSUE_STATUS.SCRIPTING_MISDIRECT
            )
        }


@dataclass
class ExcessivePostingDelay(ErrorDetector):
    parallel_issues: ParallelIssues
    arm: AdhocRequestManager

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.ISSUE

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(
            report=[
                "No excessive ETT posting delays detected "
                f"within the past {PARALLEL_LOOKBACK.days} days"
            ],
            triggered=False,
        )

    @property
    def red_report_intro(self) -> List[str]:
        return [
            "*** ETT posting delays in excess of "
            f"{DELAYED_POSTING_ALLOWANCE.days} days ***"
        ]

    @staticmethod
    def attest(date) -> Date:
        if date is None:
            raise ValueError("Encountered unexpected None")
        return date

    def detect_triggers(self) -> Set[str]:
        delayed_issues = [
            issue
            for issue in self.parallel_issues.index.values()
            if (issue.ett_sent and not issue.ett_posted)
            and (Date.today() - self.attest(issue.ett_sent_date))
            > DELAYED_POSTING_ALLOWANCE
        ]
        scenarios: Dict[IssueIdentifier, OVERLAP_SCENARIO] = (
            self.arm.compare_an_members(
                issues=[issue.identifier for issue in delayed_issues]
            )
        )

        return {
            f"{issue.key} [{scenarios[issue.identifier].name}]"
            for issue in delayed_issues
        }


@dataclass
class AnyPostingDelay(WarningDetector):
    parallel_issues: ParallelIssues

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.ISSUE

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(
            report=["No ETT posting delays whatsoever detected among recent issues"],
            triggered=False,
        )

    @property
    def red_report_intro(self) -> List[str]:
        return ["*** ETT posting delays detected ***"]

    @staticmethod
    def attest(date) -> Date:
        if date is None:
            raise ValueError("Encountered unexpected None")
        return date

    def detect_triggers(self) -> Set[str]:
        return {
            issue.key
            for issue in self.parallel_issues.index.values()
            if (issue.ett_sent and not issue.ett_posted)
            and (Date.today() - self.attest(issue.ett_sent_date)).days > 0
        }


@dataclass
class ForbiddenStatus(ErrorDetector):
    an_microdata: ANMicrodata

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.AN

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(
            report=["All ANs have allowable statuses"], triggered=False
        )

    @property
    def red_report_intro(self) -> List[str]:
        return ["Detected ANs with forbidden statuses"]

    def detect_triggers(self) -> Set[str]:
        return {
            f"{k} --> {v.status.name}"
            for k, v in self.an_microdata.index.items()
            if v.status not in ALLOWABLE_AN_STATUSES
        }


@dataclass
class ProcessingIncomplete(WarningDetector):
    an_microdata: ANMicrodata

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.AN

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(report=["Processing is complete"], triggered=False)

    @property
    def red_report_intro(self) -> List[str]:
        return ["Processing is still in progress"]

    def detect_triggers(self) -> Set[str]:
        return {
            f"{k} --> {v.status.name}"
            for k, v in self.an_microdata.index.items()
            if v.status not in TERMINAL_AN_STATUSES
        }


@dataclass(frozen=True)
class MissingAbstract(WarningDetector):
    an_microdata: ANMicrodata
    egai_issues: Set[str]

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.AN

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(
            report=["No abstractless ANs found among likely abstract candidates"],
            triggered=False,
        )

    @property
    def red_report_intro(self) -> List[str]:
        return ["*** Detected ANs likely missing an abstract ***"]

    def detect_triggers(self) -> Set[str]:
        return {
            f"{key} - {an.issue}"
            for key, an in self.an_microdata.index.items()
            if an.issue.key in self.egai_issues
            and an.abstract_missing
            and an.artlang_is_en
        }


@dataclass
class CiruclatingError(WarningDetector):
    an_microdata: ANMicrodata

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.AN

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(report=["No errors in circulation"], triggered=False)

    @property
    def red_report_intro(self) -> List[str]:
        return ["Detected errors in circulation"]

    def detect_triggers(self) -> Set[str]:
        return {k for k, v in self.an_microdata.index.items() if v.circulating}


@dataclass
class ProblemStatus(WarningDetector):
    an_problems: ANProblems
    arm: AdhocRequestManager

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.AN

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(
            report=["ANs are free from problematic statuses"], triggered=False
        )

    @property
    def red_report_intro(self) -> List[str]:
        return ["Detected ANs with problematic statuses"]

    def detect_triggers(self) -> Set[str]:
        problematic_ans = {
            (k, v.status)
            for k, v in self.an_problems.index.items()
            if v.status not in NON_PROBLEMATIC_AN_STATUSES
        }

        event_counts = self.arm.get_event_counts(
            ans=[
                int(k)
                for k, status in problematic_ans
                if status == AN_STATUS.CIRCULATING_ERROR
            ]
        )

        return {
            (
                f"{an} --> {status.name} [{event_counts[int(an)]} event(s)]"
                if status == AN_STATUS.CIRCULATING_ERROR
                else f"{an} --> {status.name}"
            )
            for an, status in problematic_ans
        }


@dataclass
class ExcessiveDispatchDelay(ErrorDetector):
    issue_microdata: CreationRegistry
    last_dispatch: Date

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.ISSUE

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(
            report=[
                "All ETT dispatches have taken place with the acceptable "
                f"{SQS_CYCLING_ALLOWANCE.days}-day SQS cycling allowance"
            ],
            triggered=False,
        )

    @property
    def red_report_intro(self) -> List[str]:
        return ["Detected excessive dispatch delays"]

    def detect_triggers(self) -> Set[str]:
        return {
            k
            for k, v in self.issue_microdata.index.items()
            if (self.last_dispatch - v.creation_date) > SQS_CYCLING_ALLOWANCE
            and v.status
            not in [ISSUE_STATUS.ETT_SENT, ISSUE_STATUS.SCRIPTING_MISDIRECT]
        }


@dataclass
class DelayedDispatch(WarningDetector):
    issue_microdata: IssueMicrodata

    @property
    def unit(self) -> PROCESSING_UNIT:
        return PROCESSING_UNIT.ISSUE

    @property
    def green_report(self) -> AnomalyReport:
        return AnomalyReport(report=["All ETT dispatches are on time"], triggered=False)

    @property
    def red_report_intro(self) -> List[str]:
        return ["Detected delayed dispatches"]

    def detect_triggers(self) -> Set[str]:
        return {
            k
            for k, v in self.issue_microdata.index.items()
            if v.creation_datetime.date <= self.issue_microdata.last_dispatch.python
            and v.status
            not in [ISSUE_STATUS.ETT_SENT, ISSUE_STATUS.SCRIPTING_MISDIRECT]
        }
