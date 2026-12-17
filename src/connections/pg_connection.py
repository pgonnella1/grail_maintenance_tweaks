#!/usr/bin/env python
# encoding: utf-8

import psycopg2
from src.connections.base_connections import ReadConnection
from src.secrets_agent import PGDBCreds
from src.standards import SQLPacket
from psycopg2.errors import InFailedSqlTransaction


class PGConnection(ReadConnection):

    def __init__(self, creds: PGDBCreds) -> None:
        self.creds = creds
        self.conn: psycopg2.extensions.connection

    def open_connection(self):
        self.conn = psycopg2.connect(
            host=self.creds.host,
            port=self.creds.port,
            user=self.creds.user,
            password=self.creds.pw,
            dbname=self.creds.dbname,
        )

    @property
    def open(self) -> bool:
        return self.conn.closed == 0

    def close_connection(self):
        self.conn.close()

    def assert_open(self):
        if self.conn.closed > 0:
            raise ValueError("Expected an open connection")

    def fetch_results(self, query: str):
        self.open_connection()
        self.assert_open()
        cur = self.conn.cursor()

        try:
            cur.execute(query)
        except InFailedSqlTransaction as e:
            print(
                "It appears a prior transaciton may have put server may be in a bad"
                " state"
            )
            print(
                "Consider rolling back the previous transaction using"
                " <cur.execute('ROLLBACK')>"
            )
            raise (e)
        except Exception as e:
            print("The below read query failed for unknown reason")
            print(query)
            raise (e)

        results = cur.fetchall()
        cur.close()

        self.close_connection()

        return results

    def rollback(self):
        self.assert_open()
        cur = self.conn.cursor()
        cur.execute("ROLLBACK")
        cur.close()

    def commit(self):
        self.conn.commit()

    def execute_write_query(self, query: SQLPacket):
        self.assert_open()
        cur = self.conn.cursor()

        try:
            cur.executemany(query.template, query.data)
        except InFailedSqlTransaction as e:
            print(
                "It appears a prior transaciton may have put server may be in a bad"
                " state"
            )
            print(
                "Consider rolling back the previous transaction using"
                " <cur.execute('ROLLBACK')>"
            )
            raise (e)
        except Exception as e:
            print("The below write query failed for unknown reason")
            print(query)
            self.rollback()
            raise (e)

        self.commit()
