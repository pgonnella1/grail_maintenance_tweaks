#!/usr/bin/env python
# encoding: utf-8

from abc import ABC
from collections import Counter
from dataclasses import dataclass
from datetime import timedelta as TimeDelta
from typing import Any, Dict, List, Set

from pandas import DataFrame

from config.constants import (
    AN_CATEGORY_MAP,
    AN_STATUS,
    AN_STATUS_CATEGORY,
    BENIGN_AN_STATUSES,
    INGEST_LOADING_BUFFER,
)
from src.datapoints import (
    ANDatapoint,
    ANScanDatapoint,
    CreationRecord,
    IssueDatapoint,
    ParallelIssueDatapoint,
    PurgeTarget,
    WrinitDatapoint,
)
from src.standards import (
    InteroperableDate,
    InteroperableDateTime,
    IssueIdentifier,
)


class Dataset(ABC):
    pass


@dataclass(frozen=True)
class EgaiIssues(Dataset):
    issues: Set[IssueIdentifier]

    @property
    def keys(self) -> Set[str]:
        return {issue.key for issue in self.issues}


@dataclass
class WrinitMicrodata(Dataset):
    index: Dict[str, WrinitDatapoint]

    @property
    def keys(self) -> Set[str]:
        return set(self.index.keys())


@dataclass
class ParallelIssues(Dataset):
    index: Dict[str, ParallelIssueDatapoint]

    @property
    def keys(self) -> Set[str]:
        return set(self.index.keys())


@dataclass
class IssueMicrodata(Dataset):
    index: Dict[str, IssueDatapoint]

    def __post_init__(self):
        self.ingest_time = InteroperableDateTime(
            python=max(
                self.index.values(), key=lambda issue: issue.creation_datetime.python
            ).creation_datetime.python
            - INGEST_LOADING_BUFFER
        )
        self.last_dispatch = InteroperableDate(
            python=self.ingest_time.date - TimeDelta(days=1)
        )

    @property
    def keys(self) -> Set[str]:
        return set(self.index.keys())


@dataclass
class CreationRegistry(Dataset):
    index: Dict[str, CreationRecord]

    @property
    def keys(self) -> Set[str]:
        return set(self.index.keys())


@dataclass
class DistributionDatum:
    count: int
    pct: float


class ANDistribution:

    @staticmethod
    def articulate_distribution(
        count_distribution: Dict[Any, int], denominator: int
    ) -> Dict[Any, DistributionDatum]:
        return {
            e: DistributionDatum(count=count, pct=count / denominator)
            for e, count in count_distribution.items()
        }

    @classmethod
    def compile_category_distribution(
        cls, status_distribution: Dict[AN_STATUS, int]
    ) -> Dict[AN_STATUS_CATEGORY, int]:
        category_distribution = {}
        for status, count in status_distribution.items():
            category = AN_CATEGORY_MAP[status]
            if category not in category_distribution:
                category_distribution[category] = 0
            category_distribution[category] += count
        return category_distribution

    def __init__(self, basis: Dict[AN_STATUS, int]):
        self.total_records = sum([count for count in basis.values()])
        self.status_distribution = self.articulate_distribution(
            count_distribution=basis, denominator=self.total_records
        )
        self.category_distribution = self.articulate_distribution(
            count_distribution=self.compile_category_distribution(
                status_distribution=basis
            ),
            denominator=self.total_records,
        )


@dataclass
class ANMicrodata(Dataset):
    index: Dict[str, ANScanDatapoint]

    def __post_init__(self):
        self.error_pct = (
            0
            if len(self.index) == 0
            else len(
                [
                    an
                    for an in self.index.values()
                    if an.status not in BENIGN_AN_STATUSES
                ]
            )
            / len(self.index)
        )

        self.distribution = dict(Counter([an.status for an in self.index.values()]))

    def tabulate_statuses(self):

        df = DataFrame([entry.serialize() for entry in self.index.values()])
        print(
            DataFrame(
                {
                    "count": df["status"].value_counts(),
                    "freq_pct": df["status"].value_counts(normalize=True) * 100,
                }
            )
        )


@dataclass
class ANProblems(Dataset):
    index: Dict[str, ANDatapoint]


@dataclass
class PurgeAgenda(Dataset):
    targets: List[PurgeTarget]
