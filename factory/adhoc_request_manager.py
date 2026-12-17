#!/usr/bin/env python
# encoding: utf-8

from typing import Dict, List

from config.constants import OVERLAP_SCENARIO, SOURCE
from src.connections import (
    ConnSet,
    OracleConnection,
    PGConnection,
)
from src.event_counter import EventCounter
from src.member_comparator import MemberComparator
from src.secrets_agent import Creds
from src.standards import IssueIdentifier


class AdhocRequestManager:

    def __init__(self, credset: Dict[SOURCE, Creds]):
        self.connections = ConnSet(
            grail=PGConnection(creds=credset[SOURCE.GRAILDB]),  # type: ignore[arg-type]
            mfs=OracleConnection(creds=credset[SOURCE.MFS]),  # type: ignore[arg-type]
        )

    def compare_an_members(
        self, issues: List[IssueIdentifier]
    ) -> Dict[IssueIdentifier, OVERLAP_SCENARIO]:
        return MemberComparator.compare_members(issues, self.connections)

    def get_event_counts(self, ans: List[int]) -> Dict[int, int]:
        return EventCounter.get_event_counts(ans=ans, conn=self.connections.grail)
