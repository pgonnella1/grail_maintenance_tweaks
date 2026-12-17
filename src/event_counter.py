#!/usr/bin/env python
# encoding: utf-8

from typing import Dict, List

from src.connections import PGConnection
from src.log_interpreter import LogInterpreter


class EventCounter:

    @staticmethod
    def get_event_counts(ans: List[int], conn: PGConnection) -> Dict[int, int]:
        if not ans:
            return {}

        in_clause = ", ".join(str(an) for an in ans)

        query = f"""
            SELECT an, log
            FROM an
            WHERE an IN ({in_clause})
        """

        results: Dict[int, int] = {}
        for row in conn.fetch_results(query=query):
            an = int(row[0])
            log_blob = row[1]

            if log_blob is None or log_blob == "":
                results[an] = 0
            else:
                results[an] = LogInterpreter(blob=log_blob).count_events(
                    event_key="grail-lambda"
                )

        """
        Ensure all requested ANs are in the results,
        even if not found in DB
        """
        for an in ans:
            if an not in results:
                results[an] = 0

        return results
