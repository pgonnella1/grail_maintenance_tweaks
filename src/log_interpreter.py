#!/usr/bin/env python
# encoding: utf-8

from dataclasses import dataclass
from datetime import datetime as DateTime
from typing import Dict, List, Optional

from config.constants import LOG_CONTINUATION_KEYWORDS


@dataclass
class LogEntry:
    datetime: DateTime
    event_key: str
    detail: str

    @staticmethod
    def deserialize(line: str) -> Dict:
        pieces = line.split(" - ")
        return {
            "datetime": DateTime.fromisoformat(pieces[0].strip()),
            "event_key": pieces[1].strip(),
            "detail": pieces[2].strip(),
        }


class LogInterpreter:

    @staticmethod
    def consolidate_entries(blob: str) -> List[str]:
        entries: List[str] = []
        for line in blob.split("\n"):
            if line == "":
                continue
            if line.split(":", 1)[0].strip() in LOG_CONTINUATION_KEYWORDS:
                entries[-1] += f"\n{line}"
            else:
                entries.append(line)
        return entries

    def __init__(self, blob: str):
        self.log = [
            LogEntry(**LogEntry.deserialize(line=entry))
            for entry in self.consolidate_entries(blob=blob)
        ]

    def last_event_datetime(self, event_key: str) -> Optional[DateTime]:
        last_event_datetime = None
        for entry in self.log:
            if entry.event_key == event_key:
                if (last_event_datetime is None) or (
                    entry.datetime > last_event_datetime
                ):
                    last_event_datetime = entry.datetime
        return last_event_datetime

    def count_events(self, event_key: str) -> int:
        return sum(
            1 for entry in self.log if entry.event_key.lower() == event_key.lower()
        )
