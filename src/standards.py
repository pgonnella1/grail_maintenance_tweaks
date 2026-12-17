#!/usr/bin/env python
# encoding: utf-8

from dataclasses import dataclass
from datetime import date as Date
from datetime import datetime as DateTime
from datetime import timedelta as TimeDelta
from typing import List, Tuple


@dataclass
class IssueIdentifier:
    mid: str
    dtformat: str

    def __hash__(self):
        return hash((self.mid, self.dtformat))

    def __str__(self) -> str:
        return f"{self.mid} ({self.dtformat})"

    @property
    def key(self) -> str:
        return f"{self.mid}|{self.dtformat}"


@dataclass
class InteroperableDate:
    python: Date

    @property
    def postgres(self) -> str:
        return self.python.isoformat()

    @property
    def oracle(self) -> str:
        return self.python.strftime("%d-%b-%Y")

    def __sub__(self, other) -> TimeDelta:
        if isinstance(other, InteroperableDate):
            return self.python - other.python

        raise NotImplementedError("Invalid subtrahend type")


@dataclass
class InteroperableDateTime:
    python: DateTime

    @property
    def date(self) -> Date:
        return self.python.date()

    @property
    def oracle(self) -> str:
        return self.python.strftime("%Y-%m-%d %H:%M:%S")


@dataclass
class DateRange:
    start: InteroperableDate
    end: InteroperableDate


@dataclass
class SQLPacket:
    template: str
    data: List[Tuple]
