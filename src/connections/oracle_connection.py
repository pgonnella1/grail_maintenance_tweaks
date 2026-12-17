#!/usr/bin/env python
# encoding: utf-8

import oracledb
from src.connections.base_connections import ReadConnection
from src.secrets_agent import OracleCreds


class OracleConnection(ReadConnection):

    def __init__(self, creds: OracleCreds) -> None:
        self.creds = creds
        self.conn: oracledb.Connection

    def open_connection(self):
        self.conn = oracledb.connect(
            user=self.creds.user, password=self.creds.pw, dsn=self.creds.dsn
        )

    def close_connection(self):
        self.conn.close()

    @property
    def open(self) -> bool:
        if not hasattr(self, "conn"):
            return False
        return self.conn.is_healthy()

    def fetch_results(self, query: str):
        self.open_connection()
        cursor = self.conn.cursor()
        results = [result for result in cursor.execute(query)]
        self.close_connection()
        return results
