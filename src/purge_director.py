#!/usr/bin/env python
# encoding: utf-8

from typing import List

from src.connections import PGConnection
from src.datasets import PurgeTarget
from src.standards import IssueIdentifier, SQLPacket


class PurgeDirector:

    @staticmethod
    def purge_issue(conn: PGConnection, issue: IssueIdentifier):
        template = """DELETE FROM issue
                WHERE
                mid = %s
                AND
                dtformat = %s
                """

        import pdb

        pdb.set_trace()
        SQLPacket(template=template, data=[(issue.mid, issue.dtformat)])

        conn.open_connection()
        conn.execute_write_query(
            query=SQLPacket(template=template, data=[(issue.mid, issue.dtformat)])
        )
        conn.close_connection()

    @staticmethod
    def purge_ans(conn: PGConnection, ans: List[int]):
        template = """DELETE FROM an
                WHERE an = %s
                """

        conn.open_connection()
        conn.execute_write_query(
            query=SQLPacket(template=template, data=[(an,) for an in ans])
        )
        conn.close_connection()

    @staticmethod
    def purge_deids(conn: PGConnection, ans: List[int]):
        template = """DELETE FROM deid
                WHERE an = %s
                """

        conn.open_connection()
        conn.execute_write_query(
            query=SQLPacket(template=template, data=[(an,) for an in ans])
        )
        conn.close_connection()

    @classmethod
    def purge(cls, conn: PGConnection, target: PurgeTarget):
        print(f"Purging {str(target.identifier)} from GrailDB ...")

        """
        print(f"\t- Purging deids for {len(target.ans)} ans")
        cls.purge_deids(conn=conn, ans=target.ans)
        print("\t- deids purged")
        """

        """
        print(f"\t- Purging an records for {len(target.ans)} ans")
        cls.purge_ans(conn=conn, ans=target.ans)
        print("\t- ANs purged")
        """

        print("\t- Purging issue from issue table")
        cls.purge_issue(conn=conn, issue=target.identifier)
        print("\t- Issue purged")

        print("Purge complete!")
