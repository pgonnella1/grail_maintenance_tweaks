#!/usr/bin/env python
# encoding: utf-8

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date as Date
from datetime import datetime as DateTime
from typing import Dict, List, Optional, Set

from config.constants import (
    AN_STATUS,
    EGAI_LOOKBACK,
    ISSUE_STATUS,
    LANG,
    NON_PROBLEMATIC_AN_STATUSES,
    PARALLEL_LOOKBACK,
    PROC,
    PROCNUM_MAP,
    VID,
)
from src.connections import ReadConnection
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
    DateRange,
    InteroperableDate,
    InteroperableDateTime,
    IssueIdentifier,
)


@dataclass
class Scout(ABC):
    range: DateRange

    @abstractmethod
    def fetch(self, conn: ReadConnection):
        pass


class GrailIssues(Scout):

    def fetch(self, conn: ReadConnection) -> List[IssueDatapoint]:

        query = f"""SELECT
                        mid,
                        DATE(dtformat) as dtformat,
                        status,
                        creation_datetime
            FROM issue
            WHERE
                DATE(creation_datetime) >= '{self.range.start.postgres}'
                AND
                DATE(creation_datetime) <= '{self.range.end.postgres}'
            """

        return [
            IssueDatapoint(
                _identifier=IssueIdentifier(
                    mid=result[0], dtformat=result[1].isoformat()
                ),
                status=ISSUE_STATUS[result[2]],
                creation_datetime=InteroperableDateTime(
                    python=result[3].replace(microsecond=0).replace(tzinfo=None)
                ),
            )
            for result in conn.fetch_results(query=query)
        ]


class FullCatalogFetcher:

    def fetch(self, conn: ReadConnection) -> List[CreationRecord]:

        query = """SELECT
                        mid,
                        DATE(dtformat) as dtformat,
                        status,
                        creation_datetime
            FROM issue
            """

        return [
            CreationRecord(
                _identifier=IssueIdentifier(
                    mid=result[0], dtformat=result[1].isoformat()
                ),
                status=ISSUE_STATUS[result[2]],
                creation_date=result[3].date(),
            )
            for result in conn.fetch_results(query=query)
        ]


class StuckFetcher:

    def index_results(self, rows: List) -> Dict[IssueIdentifier, List[int]]:
        index: Dict[IssueIdentifier, List[int]] = {}
        for row in rows:
            issue = IssueIdentifier(row[0], row[1])
            if issue not in index:
                index[issue] = []
            index[issue].append(row[2])

        return index

    def fetch(self, conn: ReadConnection) -> List[PurgeTarget]:

        query = """SELECT
                        mid,
                        DATE(dtformat) as dtformat,
                        an
            FROM an main
            WHERE EXISTS (
                SELECT 1
                FROM an sub
                WHERE
                  sub.MID = main.MID
                  AND
                  sub.DTFORMAT = main.DTFORMAT
                  AND
                  sub.status = 'FETCH_MFS_DATA'
            )
            """

        return [
            PurgeTarget(_identifier=k, ans=v)
            for k, v in self.index_results(rows=conn.fetch_results(query=query)).items()
        ]


@dataclass
class ANs(Scout):
    range: DateRange
    scan_scope: InteroperableDate

    def fetch(self, conn: ReadConnection) -> List[ANScanDatapoint]:

        query = f"""SELECT
                    an.an,
                    an.status,
                    an.mid,
                    an.dtformat,
                    an.abstract IS NULL AS abstract_missing,
                    COALESCE(an.ett_artlangcode = '{LANG.EN.name}', false)
                        AS artlang_is_en
                FROM an
                JOIN issue ON
                    an.mid = issue.mid
                    AND
                    an.dtformat = issue.dtformat
                WHERE
                    DATE(issue.creation_datetime) = '{self.scan_scope.postgres}'
                """

        return [
            ANScanDatapoint(
                an=int(result[0]),
                status=AN_STATUS[result[1]],
                creation_date=self.scan_scope,
                issue=IssueIdentifier(mid=result[2], dtformat=result[3].isoformat()),
                abstract_missing=result[4],
                artlang_is_en=result[5],
            )
            for result in conn.fetch_results(query=query)
        ]


class ANProblemFetcher(Scout):

    def __init__(self, asof_date: InteroperableDate):
        problem_statuses = [
            status for status in AN_STATUS if status not in NON_PROBLEMATIC_AN_STATUSES
        ]
        problem_status_listing = ",".join(
            f"'{status.name}'" for status in problem_statuses
        )
        self.where_syn = f"an.status IN ({problem_status_listing})"
        self.scan_start = InteroperableDate(python=asof_date.python - PARALLEL_LOOKBACK)

    def fetch(self, conn: ReadConnection) -> List[ANDatapoint]:

        query = f"""SELECT
                    an.an,
                    an.status,
                    DATE(issue.creation_datetime) as creation_date
                FROM an
                JOIN issue ON
                    an.mid = issue.mid
                    AND
                    an.dtformat = issue.dtformat
                WHERE
                    {self.where_syn}
                    AND
                    DATE(issue.creation_datetime) >= '{self.scan_start.postgres}'
                """

        return [
            ANDatapoint(
                an=int(result[0]),
                status=AN_STATUS[result[1]],
                creation_date=result[2],
            )
            for result in conn.fetch_results(query=query)
        ]


@dataclass
class ParallelRow:
    mid: str
    _dtformat: DateTime
    procnum: int
    dtdataend: Optional[Date]
    fileindx: Optional[str]

    @property
    def dtformat(self) -> str:
        return self._dtformat.date().isoformat()


class ProcInventory:
    def __init__(self) -> None:
        self.all: List[int] = []
        self.completed: List[int] = []
        self.ett_sent_date: Optional[Date] = None
        self.ett_posted_date: Optional[Date] = None

    @staticmethod
    def parse_fileindx(fname: Optional[str]) -> Optional[Date]:
        if fname is None:
            return None

        try:
            return DateTime.strptime(fname[2:10], "%Y%m%d").date()
        except Exception:
            pass

        try:
            return DateTime.strptime(fname[2:8], "%y%m%d").date()
        except Exception:
            return DateTime.strptime("20151231", "%Y%m%d").date()

    def register_proc(
        self, procnum: int, fileindx: Optional[str], dtdataend: Optional[Date]
    ):
        self.ett_sent_date = self.parse_fileindx(fname=fileindx)
        self.all.append(procnum)
        if dtdataend is not None:
            self.completed.append(procnum)
        if procnum == PROCNUM_MAP[PROC.ORDINARY_INDEXING]:
            self.ett_posted_date = dtdataend


@dataclass
class ParallelFetcher(Scout):
    range: DateRange
    targets: List[IssueIdentifier]

    def __post_init__(self):
        self.adjusted_start = InteroperableDate(
            python=self.range.start.python - PARALLEL_LOOKBACK
        )

    def index_results(
        self, rows: List[ParallelRow]
    ) -> Dict[IssueIdentifier, "ProcInventory"]:

        index: Dict[IssueIdentifier, ProcInventory] = {}
        for row in rows:
            issue = IssueIdentifier(mid=row.mid, dtformat=row.dtformat)
            if issue not in index:
                index[issue] = ProcInventory()
            index[issue].register_proc(
                procnum=row.procnum, fileindx=row.fileindx, dtdataend=row.dtdataend
            )

        return index

    def compile_datapoint(
        self, issue: IssueIdentifier, inventory: ProcInventory
    ) -> ParallelIssueDatapoint:
        return ParallelIssueDatapoint(
            _identifier=issue,
            headings_posted=PROCNUM_MAP[PROC.ORDINARY_INDEXING] in inventory.completed,
            requires_cinahl=PROCNUM_MAP[PROC.CINAHL] in inventory.all,
            ett_sent_date=inventory.ett_sent_date,
            ett_posted_date=inventory.ett_posted_date,
        )

    def unpack_results(self, query_results):

        return [
            self.compile_datapoint(issue=issue, inventory=inventory)
            for issue, inventory in self.index_results(
                rows=[
                    ParallelRow(
                        mid=mid,
                        _dtformat=dtformat,
                        procnum=procnum,
                        fileindx=fileindx,
                        dtdataend=dtdataend,
                    )
                    for mid, dtformat, procnum, fileindx, dtdataend in query_results
                ]
            ).items()
        ]

    def fetch_singleton(
        self, target: IssueIdentifier, conn: ReadConnection
    ) -> Optional[ParallelIssueDatapoint]:
        query = f"""SELECT
                        main.MID,
                        main.DTFORMAT,
                        main.PROCNUM,
                        issue.FILEINDX,
                        main.DTDATAEND
        FROM MFS.ISSUEPROC main
        JOIN MFS.ISSUE issue
            ON
            main.MID  = issue.MID
            AND
            main.DTFORMAT = issue.DTFORMAT
        WHERE
            main.MID = '{target.mid}'
            AND
            main.DTFORMAT = TO_DATE('{target.dtformat}', 'YYYY-MM-DD')
        """

        results = self.unpack_results(query_results=conn.fetch_results(query=query))

        return results[0] if len(results) > 0 else None

    def cast_dragnet(self, conn: ReadConnection) -> List[ParallelIssueDatapoint]:
        """
        Note, multiple versions of this query were tested
        This one takes about 2 min to run. It captures most
        of what's need, and appears difficult to improve upon

        The key to improving performance, it would appear,
        is to ask DBOps to index on MID, DTFORMAT, and DTDATAEND
        """

        query = f"""SELECT
                        main.MID,
                        main.DTFORMAT,
                        main.PROCNUM,
                        issue.FILEINDX,
                        main.DTDATAEND
                FROM MFS.ISSUEPROC main
                JOIN MFS.ISSUE issue
                    ON
                    main.MID  = issue.MID
                    AND
                    main.DTFORMAT = issue.DTFORMAT
                WHERE EXISTS (
                    SELECT 1
                    FROM MFS.ISSUEPROC sub
                    WHERE
                      sub.MID = main.MID
                      AND
                      sub.DTFORMAT = main.DTFORMAT
                      AND
                      sub.DTDATAEND >= '{self.adjusted_start.oracle}'
                )
                """

        return self.unpack_results(query_results=conn.fetch_results(query=query))

    def fetch(self, conn: ReadConnection) -> List[ParallelIssueDatapoint]:
        parallel_data: Dict[IssueIdentifier, ParallelIssueDatapoint] = {
            issue._identifier: issue for issue in self.cast_dragnet(conn=conn)
        }

        for target in self.targets:
            if target not in parallel_data:
                print(f"{target} not in core query -- pulling separately")
                singleton = self.fetch_singleton(target=target, conn=conn)
                if singleton is not None:
                    parallel_data[target] = singleton
                else:
                    print(f"{target} not found in PROCNUM")

        print("End of parallel scan", flush=True)

        lookup = set(self.targets)
        flat = [v for k, v in parallel_data.items() if k in lookup]

        print("End of parallel filter", flush=True)

        return flat


@dataclass
class MFSIssues(Scout):
    range: DateRange
    ingest_time: InteroperableDateTime

    @staticmethod
    def transform_date(indate=str) -> InteroperableDate:
        day, month, year = indate.split("-")
        return InteroperableDate(python=Date(int(year), int(month), int(day)))

    @staticmethod
    def fetch_late_postings(
        conn: ReadConnection, ingest_time: InteroperableDateTime
    ) -> Set[IssueIdentifier]:
        query = f""" SELECT MID, DTFORMAT
            FROM MFS.ISSUE
            WHERE DTISSWRIT >=
                TO_TIMESTAMP('{ingest_time.oracle}', 'YYYY-MM-DD HH24:MI:SS')
        """

        return {
            IssueIdentifier(mid=result[0], dtformat=result[1].date().isoformat())
            for result in conn.fetch_results(query=query)
        }

    @classmethod
    def compile_data_point(
        cls,
        mid: str,
        dtformat: InteroperableDate,
        dtmagstart: DateTime,
        late_postings: Set[IssueIdentifier],
    ) -> WrinitDatapoint:
        identifier = IssueIdentifier(mid=mid, dtformat=dtformat.postgres)
        return WrinitDatapoint(
            _identifier=identifier,
            dtmagstart=dtmagstart.date(),
            posted_late=(identifier in late_postings),
        )

    def fetch_limited(self, conn: ReadConnection) -> List[WrinitDatapoint]:

        query = f"""
        SELECT
            Mid,
            DTFORMAT,
            PROCNUM,
            VID,
            WRINIT,
            journalName,
            history_va,
            CountOfAN
        FROM
            (
            SELECT
                grail_issues.Mid,
                TO_CHAR(grail_issues.DTFORMAT, 'DD-MM-YYYY') AS DTFORMAT,
                grail_issues.PROCNUM,
                grail_issues.VID,
                mgabx.WRINIT,
                mt.magname AS journalName,
                CASE
                    WHEN EXISTS (
                    SELECT
                        1
                    FROM
                        issueproc
                    WHERE
                        mid = grail_issues.Mid
                        AND dtformat = grail_issues.DTFORMAT
                        AND procnum = 31
                        AND dtdataend IS NULL) THEN 1
                    ELSE 0
                END AS history_va,
                COUNT(art.AN) AS CountOfAN,
                SUM(COUNT(art.AN)) OVER (
            ORDER BY
                grail_issues.DTMAGSTART,
                grail_issues.Mid
                ROWS UNBOUNDED PRECEDING
            ) AS running_total_AN
            FROM
                (
                SELECT
                    MID,
                    DTFORMAT,
                    VID,
                    PROCNUM,
                    DTMAGSTART
                FROM
                    (
                    -- grail procnum 30 issues with completed procnum 20
                    SELECT
                        *
                    FROM
                        (
                        SELECT
                            iproc2.MID,
                            iproc2.DTFORMAT,
                            iproc2.VID,
                            iproc2.PROCNUM,
                            iproc2.DTMAGSTART,
                            iproc2.DTDATAEND
                        FROM
                            MFS.ISSUEPROC iproc
                        INNER JOIN MFS.ISSUE
                        ON
                            iproc.MID = MFS.ISSUE.MID
                            AND iproc.DTFORMAT = MFS.ISSUE.DTFORMAT
                        INNER JOIN MFS.ISSUEPROC iproc2
                        ON
                            iproc2.MID = MFS.ISSUE.MID
                            AND iproc2.DTFORMAT = MFS.ISSUE.DTFORMAT
                        WHERE
                            iproc.MID != 'HQSD'
                            AND iproc.PROCNUM = 20
                            AND iproc.DTDATAEND IS NOT NULL
                            AND iproc2.MID != 'HQSD'
                            AND iproc2.PROCNUM = 30
                            AND iproc2.VID = 'GRAIL'
                            AND iproc2.DTDATAEND IS NULL
            )
                UNION ALL
            (
                    -- grail issues with no procnum 20 assigned
                    SELECT
                        *
                    FROM
                        (
                    WITH proc20_issues AS (
                        SELECT
                            iproc.MID,
                            iproc.DTFORMAT
                        FROM
                            MFS.ISSUEPROC iproc
                        WHERE
                            iproc.MID != 'HQSD'
                            AND iproc.PROCNUM = 20
                    )
                        SELECT
                            iproc.MID,
                            iproc.DTFORMAT,
                            iproc.VID,
                            iproc.PROCNUM,
                            iproc.DTMAGSTART,
                            iproc.DTDATAEND
                        FROM
                            MFS.ISSUEPROC iproc
                        LEFT OUTER JOIN proc20_issues ON
                            proc20_issues.MID = iproc.MID
                            AND proc20_issues.DTFORMAT = iproc.DTFORMAT
                        WHERE
                            iproc.MID != 'HQSD'
                            AND iproc.DTDATAEND IS NULL
                            AND iproc.VID = 'GRAIL'
                            AND iproc.PROCNUM = 30
                            AND proc20_issues.MID IS NULL
                            AND proc20_issues.DTFORMAT IS NULL)
                )
            )
                WHERE
                    DTMAGSTART BETWEEN
                        '{self.range.start.oracle}'
                        AND
                        '{self.range.end.oracle}'
        ) grail_issues
            INNER JOIN MFS.MAGTITLE mt ON
                mt.MID = grail_issues.MID
            INNER JOIN MFS.ISSUE iss ON
                grail_issues.DTFORMAT = iss.DTFORMAT
                AND grail_issues.MID = iss.MID
            INNER JOIN MFS.ARTICLE art ON
                iss.DTFORMAT = art.DTFORMAT
                AND iss.MID = art.MID
                AND art.UPDATETYPE != 'D'
            INNER JOIN MFS.MAGABX mgabx ON
                art.MID = mgabx.MID
            GROUP BY
                grail_issues.Mid,
                grail_issues.DTFORMAT,
                grail_issues.PROCNUM,
                grail_issues.VID,
                mgabx.WRINIT,
                grail_issues.DTMAGSTART,
                mt.magname,
                CASE
                    WHEN EXISTS (
                    SELECT
                        1
                    FROM
                        issueproc
                    WHERE
                        mid = grail_issues.Mid
                        AND dtformat = grail_issues.DTFORMAT
                        AND procnum = 31
                        AND dtdataend IS NULL) THEN 1
                    ELSE 0
                END
            ORDER BY
                grail_issues.DTMAGSTART,
                grail_issues.Mid)
        WHERE
            running_total_AN < 30000
        """

        late_postings = self.fetch_late_postings(
            conn=conn, ingest_time=self.ingest_time
        )

        return [
            self.compile_data_point(
                mid=result[0],
                dtformat=self.transform_date(indate=result[1]),
                dtmagstart=result[2],
                late_postings=late_postings,
            )
            for result in conn.fetch_results(query=query)
        ]

    def fetch_unlimited(self, conn: ReadConnection) -> List[WrinitDatapoint]:

        query = f"""SELECT
            grail_issues.Mid,
            TO_CHAR(grail_issues.DTFORMAT, 'DD-MM-YYYY') AS DTFORMAT,
            grail_issues.DTMAGSTART,
            grail_issues.PROCNUM,
            grail_issues.VID,
            mgabx.WRINIT,
            mt.magname AS journalName,
            CASE
                WHEN EXISTS (
                    SELECT 1
                    FROM issueproc
                    WHERE mid = grail_issues.Mid
                    AND dtformat = grail_issues.DTFORMAT
                    AND procnum = 31
                    AND dtdataend IS NULL) THEN 1
                ELSE 0
            END AS history_va,
            COUNT(art.AN) AS CountOfAN
        FROM
        (
            SELECT MID, DTFORMAT, VID, PROCNUM, DTMAGSTART
            FROM (
                -- grail procnum 30 issues with completed procnum 20
                SELECT * FROM (
                    SELECT
                        iproc2.MID,
                        iproc2.DTFORMAT,
                        iproc2.VID,
                        iproc2.PROCNUM,
                        iproc2.DTMAGSTART,
                        iproc2.DTDATAEND
                    FROM MFS.ISSUEPROC iproc
                    INNER JOIN MFS.ISSUE
                        ON iproc.MID = MFS.ISSUE.MID
                        AND iproc.DTFORMAT = MFS.ISSUE.DTFORMAT
                    INNER JOIN MFS.ISSUEPROC iproc2
                        ON iproc2.MID = MFS.ISSUE.MID
                        AND iproc2.DTFORMAT = MFS.ISSUE.DTFORMAT
                    WHERE
                        iproc.MID != 'HQSD'
                        AND iproc.PROCNUM = 20
                        AND iproc.DTDATAEND IS NOT NULL
                        AND iproc2.MID != 'HQSD'
                        AND iproc2.PROCNUM = 30
                        AND iproc2.VID = 'GRAIL'
                        AND iproc2.DTDATAEND is NULL
            )
            UNION ALL
            (
                -- grail issues with no procnum 20 assigned
                SELECT * FROM (
                    WITH proc20_issues AS (
                        SELECT iproc.MID, iproc.DTFORMAT
                        FROM MFS.ISSUEPROC iproc
                        WHERE iproc.MID != 'HQSD'
                        AND iproc.PROCNUM = 20
                    )
                    SELECT
                        iproc.MID,
                        iproc.DTFORMAT,
                        iproc.VID,
                        iproc.PROCNUM,
                        iproc.DTMAGSTART,
                        iproc.DTDATAEND
                    FROM MFS.ISSUEPROC iproc
                    LEFT OUTER JOIN proc20_issues ON
                        proc20_issues.MID = iproc.MID
                        AND proc20_issues.DTFORMAT = iproc.DTFORMAT
                    WHERE iproc.MID != 'HQSD'
                    AND iproc.DTDATAEND IS NULL
                    AND iproc.VID = 'GRAIL'
                    AND iproc.PROCNUM = 30
                    AND proc20_issues.MID IS NULL
                    AND proc20_issues.DTFORMAT IS NULL)
                )
            )
                WHERE
                    DTMAGSTART BETWEEN
                        '{self.range.start.oracle}'
                        AND
                        '{self.range.end.oracle}'
        ) grail_issues
        INNER JOIN MFS.MAGTITLE mt ON mt.MID = grail_issues.MID
        INNER JOIN MFS.ISSUE iss
            ON grail_issues.DTFORMAT = iss.DTFORMAT
            AND grail_issues.MID = iss.MID
        INNER JOIN MFS.ARTICLE art
            ON iss.DTFORMAT = art.DTFORMAT
            AND iss.MID = art.MID
            AND art.UPDATETYPE != 'D'
        INNER JOIN MFS.MAGABX mgabx ON art.MID = mgabx.MID
        GROUP BY
            grail_issues.Mid,
            grail_issues.DTFORMAT,
            grail_issues.PROCNUM,
            grail_issues.VID,
            mgabx.WRINIT,
            grail_issues.DTMAGSTART,
            mt.magname,
            CASE
                WHEN EXISTS (
                    SELECT 1
                    FROM issueproc
                    WHERE mid = grail_issues.Mid
                    AND dtformat = grail_issues.DTFORMAT
                    AND procnum = 31
                    AND dtdataend IS NULL) THEN 1
                ELSE 0
            END
        ORDER BY
            grail_issues.DTMAGSTART,
            grail_issues.Mid
            """

        late_postings = self.fetch_late_postings(
            conn=conn, ingest_time=self.ingest_time
        )

        return [
            self.compile_data_point(
                mid=result[0],
                dtformat=self.transform_date(indate=result[1]),
                dtmagstart=result[2],
                late_postings=late_postings,
            )
            for result in conn.fetch_results(query=query)
        ]

    def fetch(self, conn: ReadConnection) -> List[WrinitDatapoint]:
        return self.fetch_unlimited(conn=conn)


class EgaiIssueFetcher:

    @staticmethod
    def fetch(conn: ReadConnection) -> Set[IssueIdentifier]:
        lookback_start = InteroperableDate(python=Date.today() - EGAI_LOOKBACK)

        query = f"""SELECT MID, DTFORMAT
            FROM MFS.ISSUEPROC
            WHERE VID = '{VID.EGAI.name}'
            AND PROCNUM = 20
            AND DTDATAEND IS NOT NULL
            AND DTDATAEND >= '{lookback_start.oracle}'
            """

        return {
            IssueIdentifier(mid=result[0], dtformat=result[1].date().isoformat())
            for result in conn.fetch_results(query=query)
        }
