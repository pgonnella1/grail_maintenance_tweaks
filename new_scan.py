#!/usr/bin/env python
# encoding: utf-8

from datetime import date as Date
from datetime import timedelta as TimeDelta

from config.constants import (
    ACCOUNT,
    DETECTOR,
    INAUGURATION_DATE,
    SLOW_CHECKS,
    SOURCE,
)
from factory.adhoc_request_manager import AdhocRequestManager
from factory.dataset_compiler import DatasetCompiler
from factory.detector_factory import DetectorFactory
from src.secrets_agent import SecretsAgent
from src.standards import DateRange, InteroperableDate


class Controller:

    def __init__(self, account: ACCOUNT, skip_slow_checks: bool = False):

        self.skip_slow_checks = skip_slow_checks

        self.focus_date = InteroperableDate(python=Date.today())

        self.credset = {
            SOURCE.GRAILDB: SecretsAgent(account=account).get_pgdb_creds(),
            SOURCE.MFS: SecretsAgent(account=account).get_oracle_creds(),
        }

        """
        Note, there is no embargo in the actual ingest step, the health
        report affords a one day grace period b-c one of the query
        parameters goes down to the level of date but not dateime
        """

        self.rangeset = {
            SOURCE.MFS: DateRange(
                start=InteroperableDate(python=INAUGURATION_DATE),
                end=InteroperableDate(python=(Date.today() - TimeDelta(days=1))),
            ),
            SOURCE.GRAILDB: DateRange(
                start=InteroperableDate(python=Date.today() - TimeDelta(days=5)),
                end=InteroperableDate(python=Date.today()),
            ),
        }

        full_agenda = {
            "ERROR": [
                DETECTOR.PROCESSING_STUCK,
                DETECTOR.SYSTEMIC_ANOMALY,
                DETECTOR.UNEXCUSED_ABSENCE,
                DETECTOR.FORGOTTEN_ISSUE,
                DETECTOR.CINAHL_MISDIRECT,
                DETECTOR.EXCESSIVE_DISPATCH_DELAY,
                DETECTOR.EXCESSIVE_POSTING_DELAY,
                DETECTOR.FORBIDDEN_STATUS,
                DETECTOR.ISSUE_RESET,
            ],
            "WARNING": [
                DETECTOR.PROBLEM_STATUS,
                DETECTOR.DELAYED_DISPATCH,
                DETECTOR.PROCESSING_INCOMPLETE,
                DETECTOR.ANY_POSTING_DELAY,
                DETECTOR.MISSING_ABSTRACT,
            ],
        }

        self.detection_agenda = (
            full_agenda
            if not skip_slow_checks
            else {
                level: [alarm for alarm in alarms if alarm not in SLOW_CHECKS]
                for level, alarms in full_agenda.items()
            }
        )


class Runner:

    def __init__(self, controls: Controller):
        self.detector_factory = DetectorFactory(
            datasets=DatasetCompiler(
                credset=controls.credset,
                rangeset=controls.rangeset,
                skip_slow_checks=controls.skip_slow_checks,
            ).datasets,
            adhoc_manager=AdhocRequestManager(credset=controls.credset),
        )
        self.detection_agenda = controls.detection_agenda

    def run(self, verbose: bool):
        print("\n***** BEGIN REPORT *****")
        for level, detectors in self.detection_agenda.items():
            print(f"\n***** Running <{level}> Detectors *****")
            for detector in detectors:
                print(f"\n*--- Scanning for instances of <{detector.name}> ---*\n")
                for ln in (
                    self.detector_factory.compile_detector(detector=detector)
                    .compile_report(verbose=verbose)
                    .report
                ):
                    print(ln)
        print("\n***** END REPORT *****")


if __name__ == "__main__":

    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-slow-checks", action="store_true", help="Skip slow checks"
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="If specified, print out all errors and warnings",
    )
    args = parser.parse_args()

    Runner(
        controls=Controller(
            account=ACCOUNT.LIVE, skip_slow_checks=args.skip_slow_checks
        )
    ).run(verbose=args.verbose)
