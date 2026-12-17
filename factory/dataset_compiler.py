#!/usr/bin/env python
# encoding: utf-8

from dataclasses import dataclass
from typing import Any, Callable, Dict, List

from config.constants import DATASET, SOURCE
from src.connections import (
    ConnSet,
    OracleConnection,
    PGConnection,
)
from src.datasets import (
    ANMicrodata,
    ANProblems,
    CreationRegistry,
    Dataset,
    EgaiIssues,
    IssueMicrodata,
    ParallelIssues,
    WrinitMicrodata,
)
from src.scouts import (
    ANProblemFetcher,
    ANs,
    EgaiIssueFetcher,
    FullCatalogFetcher,
    GrailIssues,
    MFSIssues,
    ParallelFetcher,
)
from src.secrets_agent import Creds
from src.standards import DateRange


@dataclass
class RangeSet:
    grail: DateRange
    mfs: DateRange


class DatasetCompiler:

    compilation_order: List[DATASET] = [
        DATASET.ISSUE_MICRODATA,
        DATASET.CREATION_REGISTRY,
        DATASET.PARALLEL_MICRODATA,
        DATASET.AN_MICRODATA,
        DATASET.AN_PROBLEMS,
        DATASET.WRINIT_MICRODATA,
        DATASET.EGAI_ISSUES,
    ]

    def __init__(
        self,
        rangeset: Dict[SOURCE, DateRange],
        credset: Dict[SOURCE, Creds],
        skip_slow_checks: bool = False,
    ):
        self.rangeset = RangeSet(
            grail=rangeset[SOURCE.GRAILDB], mfs=rangeset[SOURCE.MFS]
        )
        self.conns = ConnSet(
            grail=PGConnection(creds=credset[SOURCE.GRAILDB]),  # type: ignore[arg-type]
            mfs=OracleConnection(creds=credset[SOURCE.MFS]),  # type: ignore[arg-type]
        )

        compiler_map: Dict[DATASET, Callable] = {
            DATASET.AN_MICRODATA: self.compile_an_microdata,
            DATASET.AN_PROBLEMS: self.compile_an_problems,
            DATASET.CREATION_REGISTRY: self.compile_creation_registry,
            DATASET.ISSUE_MICRODATA: self.compile_issue_microdata,
            DATASET.WRINIT_MICRODATA: self.compile_wrinit_microdata,
            DATASET.PARALLEL_MICRODATA: self.compile_parallel_microdata,
            DATASET.EGAI_ISSUES: self.compile_egai_issues,
        }

        """
        Note, dictionary comprehension should not be used here due
        to dependencies between datasets. Concretely, it's possible
        for information from one dataset to inform the compilation
        of another (e.g., the ingest_datetime)
        """

        self.datasets: Dict[DATASET, Any] = {}
        for dataset in self.compilation_order:
            if dataset == DATASET.PARALLEL_MICRODATA and skip_slow_checks:
                print(f"Skipping compilation of slow dataset <{dataset.name}> ...")
                continue
            print(f"Compiling dataset <{dataset.name}> ...")
            self.datasets[dataset] = compiler_map[dataset]()

    @staticmethod
    def index_microdata(microdata):
        print(f"Indexing {len(microdata)} datapoints")
        return {datum.key: datum for datum in microdata}

    def compile_issue_microdata(self) -> Dataset:
        return IssueMicrodata(
            index=self.index_microdata(
                microdata=GrailIssues(range=self.rangeset.grail).fetch(
                    conn=self.conns.grail
                )
            )
        )

    def compile_creation_registry(self) -> Dataset:
        return CreationRegistry(
            index=self.index_microdata(
                microdata=FullCatalogFetcher().fetch(conn=self.conns.grail)
            )
        )

    def compile_wrinit_microdata(self) -> Dataset:
        return WrinitMicrodata(
            index=self.index_microdata(
                microdata=MFSIssues(
                    range=self.rangeset.mfs,
                    ingest_time=self.datasets[DATASET.ISSUE_MICRODATA].ingest_time,
                ).fetch(conn=self.conns.mfs)
            )
        )

    def compile_an_microdata(self) -> Dataset:
        return ANMicrodata(
            index=self.index_microdata(
                microdata=ANs(
                    range=self.rangeset.grail,
                    scan_scope=self.rangeset.grail.end,
                ).fetch(conn=self.conns.grail)
            )
        )

    def compile_an_problems(self) -> Dataset:
        return ANProblems(
            index=self.index_microdata(
                microdata=ANProblemFetcher(asof_date=self.rangeset.grail.end).fetch(
                    conn=self.conns.grail
                )
            )
        )

    def compile_egai_issues(self) -> Dataset:
        return EgaiIssues(issues=EgaiIssueFetcher.fetch(conn=self.conns.mfs))

    def compile_parallel_microdata(self) -> Dataset:
        return ParallelIssues(
            index=self.index_microdata(
                microdata=ParallelFetcher(
                    range=self.rangeset.grail,
                    targets=[
                        issue._identifier
                        for issue in self.datasets[
                            DATASET.ISSUE_MICRODATA
                        ].index.values()
                    ],
                ).fetch(conn=self.conns.mfs)
            )
        )
