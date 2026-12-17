#!/usr/bin/env python
# encoding: utf-8

from abc import ABC, abstractmethod
from dataclasses import dataclass

from src.secrets_agent import Creds


@dataclass
class Connection(ABC):
    creds: Creds

    @abstractmethod
    def open_connection(self):
        pass

    @abstractmethod
    def close_connection(self):
        pass

    @property
    @abstractmethod
    def open(self) -> bool:
        pass


class ReadConnection(Connection):

    @abstractmethod
    def fetch_results(self, query: str):
        pass
