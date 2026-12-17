#!/usr/bin/env python
# encoding: utf-8

from config.constants import ACCOUNT
from src.connections import PGConnection
from src.datasets import PurgeAgenda
from src.purge_director import PurgeDirector
from src.scouts import StuckFetcher
from src.secrets_agent import SecretsAgent


class Controller:
    def __init__(self, account: ACCOUNT):
        self.pg_creds = SecretsAgent(account=account).get_pgdb_creds()


class Runner:

    def __init__(self, controls: Controller):
        self.conn = PGConnection(creds=controls.pg_creds)

    def run(self):
        agenda = PurgeAgenda(targets=StuckFetcher().fetch(conn=self.conn))
        print(f"Detected {len(agenda.targets)} issues impacted by stuck ans")

        for i, target in enumerate(agenda.targets, 1):
            print(f"\n*--- Purging Issue {i} of {len(agenda.targets)} ---*")
            PurgeDirector.purge(conn=self.conn, target=target)


if __name__ == "__main__":
    Runner(controls=Controller(account=ACCOUNT.LIVE)).run()
