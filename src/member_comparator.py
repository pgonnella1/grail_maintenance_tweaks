#!/usr/bin/env python
# encoding: utf-8

from typing import Dict, List, Set

from config.constants import OVERLAP_SCENARIO
from src.connections import (
    ConnSet,
    OracleConnection,
    PGConnection,
)
from src.standards import IssueIdentifier


class MemberComparator:

    @staticmethod
    def compare_members(
        issues: List[IssueIdentifier], connections: ConnSet
    ) -> Dict[IssueIdentifier, OVERLAP_SCENARIO]:
        if not issues:
            return {}

        mfs_members = MemberComparator.get_mfs_members(issues, connections.mfs)
        grail_members = MemberComparator.get_grail_members(issues, connections.grail)

        results = {}
        for issue in issues:
            mfs_set = mfs_members.get(issue, set())
            grail_set = grail_members.get(issue, set())

            if mfs_set == grail_set:
                results[issue] = OVERLAP_SCENARIO.PERFECT_MATCH
            elif len(grail_set) == 0 and len(mfs_set) > 0:
                results[issue] = OVERLAP_SCENARIO.GRAIL_ABSENT
            elif grail_set.issubset(mfs_set) and grail_set != mfs_set:
                results[issue] = OVERLAP_SCENARIO.EXTRA_MFS
            elif mfs_set.issubset(grail_set) and mfs_set != grail_set:
                results[issue] = OVERLAP_SCENARIO.EXTRA_GRAIL
            else:
                results[issue] = OVERLAP_SCENARIO.DIVERGENT

        return results

    @staticmethod
    def get_mfs_members(
        issues: List[IssueIdentifier], conn: OracleConnection
    ) -> Dict[IssueIdentifier, Set[int]]:
        if not issues:
            return {}

        in_clause = ", ".join(
            f"('{issue.mid}', TO_DATE('{issue.dtformat}', 'YYYY-MM-DD'))"
            for issue in issues
        )

        query = f"""
            SELECT mid, dtformat, an
            FROM MFS.ARTICLE
            WHERE (mid, dtformat) IN ({in_clause})
            AND updatetype != 'D'
        """

        results: Dict[IssueIdentifier, Set[int]] = {}
        for row in conn.fetch_results(query=query):
            mid = row[0]
            dtformat = row[1].date().isoformat()
            an = int(row[2])

            issue_id = IssueIdentifier(mid=mid, dtformat=dtformat)
            if issue_id not in results:
                results[issue_id] = set()
            results[issue_id].add(an)

        return results

    @staticmethod
    def get_grail_members(
        issues: List[IssueIdentifier], conn: PGConnection
    ) -> Dict[IssueIdentifier, Set[int]]:
        if not issues:
            return {}

        in_clause = ", ".join(
            f"('{issue.mid}', '{issue.dtformat}')" for issue in issues
        )

        query = f"""
            SELECT mid, dtformat, an
            FROM an
            WHERE (mid, dtformat) IN ({in_clause})
        """

        results: Dict[IssueIdentifier, Set[int]] = {}
        for row in conn.fetch_results(query=query):
            mid = row[0]
            dtformat = row[1].isoformat()
            an = int(row[2])

            issue_id = IssueIdentifier(mid=mid, dtformat=dtformat)
            if issue_id not in results:
                results[issue_id] = set()
            results[issue_id].add(an)

        return results
