#!/usr/bin/env python
# encoding: utf-8

import json
import os
from dataclasses import dataclass
from typing import Dict

import boto3
from config.constants import ACCOUNT, AWS_REGION


class Creds:
    pass


@dataclass
class PGDBCreds(Creds):
    host: str
    port: int
    dbname: str
    user: str
    pw: str


@dataclass
class OracleCreds(Creds):
    user: str
    pw: str
    dsn: str


class SecretsAgent:
    parameter_locs = {
        "pgdb-pw": (
            "platform/shared/grail-vector-db/auroradb-credentials/"
            "applicationuserpassword-1"
        ),
    }

    profile_names: Dict[ACCOUNT, str] = {
        ACCOUNT.DEVQA: "eis-lz-ehost-devqa",
        ACCOUNT.LIVE: "eis-lz-ehost-live",
    }

    def __init__(self, account: ACCOUNT):
        session = boto3.session.Session(profile_name=self.profile_names[account])
        self.secrets_agent = session.client(
            service_name="secretsmanager", region_name=AWS_REGION
        )
        self.ssm_agent = session.client(service_name="ssm", region_name=AWS_REGION)

    def get_secret(self, loc: str) -> str:
        return self.secrets_agent.get_secret_value(SecretId=loc)["SecretString"]

    def get_pgdb_creds(self) -> PGDBCreds:
        basis = json.loads(self.get_secret(loc=self.parameter_locs["pgdb-pw"]))
        return PGDBCreds(
            host=basis["host"],
            port=int(basis["port"]),
            dbname=basis["dbname"],
            user=basis["username"],
            pw=basis["password"],
        )

    @staticmethod
    def get_required_envar(envar: str) -> str:
        value = os.getenv(envar)
        if value is None:
            raise ValueError(
                f"Enviornment variable <{envar}> must be defined to proceed"
            )
        return value

    def get_oracle_creds(self) -> OracleCreds:
        return OracleCreds(
            user=self.get_required_envar("MFS_USERNAME"),
            pw=self.get_required_envar("MFS_PASSWORD"),
            dsn=self.get_required_envar("MFS_DSN"),
        )
