#!/usr/bin/env python
# encoding: utf-8

import os
from dataclasses import asdict, dataclass

import oracledb


@dataclass
class OracleCreds:
    user: str
    password: str
    dsn: str


class MiniSecretsAgent:

    @staticmethod
    def get_required_envar(envar: str) -> str:
        value = os.getenv(envar)
        if value is None:
            raise ValueError(
                f"Enviornment variable <{envar}> must be defined to proceed"
            )
        return value

    @classmethod
    def get_oracle_creds(cls) -> OracleCreds:
        creds = OracleCreds(
            user=cls.get_required_envar("MFS_USERNAME"),
            password=cls.get_required_envar("MFS_PASSWORD"),
            dsn=cls.get_required_envar("MFS_DSN"),
        )
        print(f"User: {creds.user}")
        print(f"Pw: {len(creds.password)} characters")
        print(f"DSN: {creds.dsn}")
        return creds


def test_connection(creds: OracleCreds) -> bool:
    try:
        tconn = oracledb.connect(**asdict(creds))
        tconn.close()
        return True
    except Exception:
        return False


if __name__ == "__main__":
    print(test_connection(creds=MiniSecretsAgent.get_oracle_creds()))
