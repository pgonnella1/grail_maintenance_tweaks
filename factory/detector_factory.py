#!/usr/bin/env python
# encoding: utf-8

from typing import Any, Callable, Dict

from config.constants import DATASET, DETECTOR
from factory.adhoc_request_manager import AdhocRequestManager
from src.anomaly_detectors import (
    AnomalyDetector,
    AnyPostingDelay,
    CINAHLMisdirect,
    DelayedDispatch,
    ExcessiveDispatchDelay,
    ExcessivePostingDelay,
    ForbiddenStatus,
    ForgottenIssue,
    IssueReset,
    MissingAbstract,
    ProblemStatus,
    ProcessingIncomplete,
    ProcessingStuck,
    SystemicAnomaly,
    UnexcusedAbsence,
)


class DetectorFactory:

    def __init__(
        self, datasets: Dict[DATASET, Any], adhoc_manager: AdhocRequestManager
    ):
        self.datasets = datasets
        self.adhoc_manager = adhoc_manager
        self.compiler_map: Dict[DETECTOR, Callable] = {
            DETECTOR.UNEXCUSED_ABSENCE: self.compile_unexecused_absence,
            DETECTOR.DELAYED_DISPATCH: self.compile_delayed_dispatch,
            DETECTOR.PROCESSING_STUCK: self.compile_processing_stuck,
            DETECTOR.SYSTEMIC_ANOMALY: self.compile_systemic_anomaly,
            DETECTOR.EXCESSIVE_DISPATCH_DELAY: self.compile_excessive_dispatch_delay,
            DETECTOR.PROCESSING_INCOMPLETE: self.compile_processing_incomplete,
            DETECTOR.CINAHL_MISDIRECT: self.compile_cinahl_misdirect,
            DETECTOR.FORBIDDEN_STATUS: self.compile_forbidden_status,
            DETECTOR.PROBLEM_STATUS: self.compile_problem_status,
            DETECTOR.EXCESSIVE_POSTING_DELAY: self.compile_excessive_posting_delay,
            DETECTOR.ANY_POSTING_DELAY: self.compile_any_posting_delay,
            DETECTOR.ISSUE_RESET: self.compile_issue_reset,
            DETECTOR.FORGOTTEN_ISSUE: self.compile_forgotten_issue,
            DETECTOR.MISSING_ABSTRACT: self.compile_missing_abstract,
        }

    def compile_detector(self, detector: DETECTOR) -> AnomalyDetector:
        return self.compiler_map[detector]()

    def compile_unexecused_absence(self):
        return UnexcusedAbsence(
            wrinit_microdata=self.datasets[DATASET.WRINIT_MICRODATA],
            creation_registry=self.datasets[DATASET.CREATION_REGISTRY],
        )

    def compile_forgotten_issue(self):
        return ForgottenIssue(
            wrinit_microdata=self.datasets[DATASET.WRINIT_MICRODATA],
            issue_microdata=self.datasets[DATASET.ISSUE_MICRODATA],
            arm=self.adhoc_manager,
        )

    def compile_issue_reset(self):
        return IssueReset(
            wrinit_microdata=self.datasets[DATASET.WRINIT_MICRODATA],
            creation_registry=self.datasets[DATASET.CREATION_REGISTRY],
        )

    def compile_delayed_dispatch(self):
        return DelayedDispatch(issue_microdata=self.datasets[DATASET.ISSUE_MICRODATA])

    def compile_excessive_dispatch_delay(self):
        return ExcessiveDispatchDelay(
            issue_microdata=self.datasets[DATASET.CREATION_REGISTRY],
            last_dispatch=self.datasets[DATASET.ISSUE_MICRODATA].last_dispatch.python,
        )

    def compile_processing_stuck(self):
        return ProcessingStuck(an_microdata=self.datasets[DATASET.AN_MICRODATA])

    def compile_processing_incomplete(self):
        return ProcessingIncomplete(an_microdata=self.datasets[DATASET.AN_MICRODATA])

    def compile_systemic_anomaly(self):
        return SystemicAnomaly(an_microdata=self.datasets[DATASET.AN_MICRODATA])

    def compile_cinahl_misdirect(self):
        return CINAHLMisdirect(
            parallel_issues=self.datasets[DATASET.PARALLEL_MICRODATA],
            issue_microdata=self.datasets[DATASET.ISSUE_MICRODATA],
        )

    def compile_excessive_posting_delay(self):
        return ExcessivePostingDelay(
            parallel_issues=self.datasets[DATASET.PARALLEL_MICRODATA],
            arm=self.adhoc_manager,
        )

    def compile_any_posting_delay(self):
        return AnyPostingDelay(
            parallel_issues=self.datasets[DATASET.PARALLEL_MICRODATA]
        )

    def compile_forbidden_status(self):
        return ForbiddenStatus(an_microdata=self.datasets[DATASET.AN_MICRODATA])

    def compile_missing_abstract(self):
        return MissingAbstract(
            an_microdata=self.datasets[DATASET.AN_MICRODATA],
            egai_issues=self.datasets[DATASET.EGAI_ISSUES].keys,
        )

    def compile_problem_status(self):
        return ProblemStatus(
            an_problems=self.datasets[DATASET.AN_PROBLEMS], arm=self.adhoc_manager
        )
