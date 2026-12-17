#!/usr/bin/env python
# encoding: utf-8

from dataclasses import dataclass

from src.connections.base_connections import ReadConnection
from src.connections.oracle_connection import OracleConnection
from src.connections.pg_connection import PGConnection

__all__ = ["ReadConnection", "OracleConnection", "PGConnection", "ConnSet"]


@dataclass
class ConnSet:
    grail: PGConnection
    mfs: OracleConnection
