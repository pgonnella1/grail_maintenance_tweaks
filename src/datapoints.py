#!/usr/bin/env python
# encoding: utf-8

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date as Date
from typing import Dict, List, Optional

from config.constants import AN_STATUS, ISSUE_STATUS
from src.standards import (
    InteroperableDate,
    InteroperableDateTime,
    IssueIdentifier,
)


class MaintenanceDatapoint(ABC):

    @property
    @abstractmethod
    def key(self) -> str:
        pass


class IssueBasedDatapoint(MaintenanceDatapoint):

    @property
    @abstractmethod
    def identifier(self) -> IssueIdentifier:
        pass

    @property
    def mid(self) -> str:
        return self.identifier.mid

    @property
    def dtformat(self) -> str:
        return self.identifier.dtformat

    @property
    def key(self) -> str:
        return self.identifier.key

    def __hash__(self):
        return hash(self.identifier)

    def __str__(self) -> str:
        return str(self.identifier)


@dataclass
class WrinitDatapoint(IssueBasedDatapoint):
    _identifier: IssueIdentifier
    dtmagstart: Date
    posted_late: bool

    @property
    def identifier(self) -> IssueIdentifier:
        return self._identifier


@dataclass
class ParallelIssueDatapoint(IssueBasedDatapoint):
    _identifier: IssueIdentifier
    headings_posted: bool
    requires_cinahl: bool
    ett_sent_date: Optional[Date]
    ett_posted_date: Optional[Date]

    @property
    def identifier(self) -> IssueIdentifier:
        return self._identifier

    @property
    def ett_sent(self) -> bool:
        return self.ett_sent_date is not None

    @property
    def ett_posted(self) -> bool:
        return self.ett_posted_date is not None


@dataclass
class IssueDatapoint(IssueBasedDatapoint):
    _identifier: IssueIdentifier
    status: ISSUE_STATUS
    creation_datetime: InteroperableDateTime

    @property
    def identifier(self) -> IssueIdentifier:
        return self._identifier


@dataclass
class CreationRecord(IssueBasedDatapoint):
    _identifier: IssueIdentifier
    status: ISSUE_STATUS
    creation_date: Date

    @property
    def identifier(self) -> IssueIdentifier:
        return self._identifier


@dataclass
class PurgeTarget(IssueBasedDatapoint):
    _identifier: IssueIdentifier
    ans: List[int]

    @property
    def identifier(self) -> IssueIdentifier:
        return self._identifier


@dataclass
class ANDatapoint(MaintenanceDatapoint):
    an: int
    status: AN_STATUS
    creation_date: InteroperableDate

    @property
    def key(self) -> str:
        return str(self.an)

    @property
    def circulating(self):
        raise NotImplementedError("TBP")

    def serialize(self) -> Dict:
        return {"an": self.an, "status": self.status.name}


@dataclass
class ANScanDatapoint(ANDatapoint):
    issue: IssueIdentifier
    abstract_missing: bool
    artlang_is_en: bool
