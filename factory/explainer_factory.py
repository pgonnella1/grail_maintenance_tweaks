#!/usr/bin/env python
# encoding: utf-8

from typing import Any, Dict

from config.constants import EXPLANATION, SOURCE
from src.connections import OracleConnection, PGConnection
from src.explainers import (
    Explainer,
    LLMSAPostStart,
    Multiplexer,
    ProblemQueue,
    TerminalFailure,
)
from src.standards import InteroperableDate


class ExplainerFactory:

    explainer_map: Dict[EXPLANATION, type[Explainer]] = {
        EXPLANATION.LLMSA_POST_START: LLMSAPostStart,
        EXPLANATION.TERMINAL_FAILURE: TerminalFailure,
        EXPLANATION.PROBLEM_QUEUE: ProblemQueue,
    }

    def __init__(self, credset: Dict[SOURCE, Any], focus_date: InteroperableDate):
        self.conns = Multiplexer(
            mfs=OracleConnection(creds=credset[SOURCE.MFS]),
            grail=PGConnection(creds=credset[SOURCE.GRAILDB]),
        )
        self.focus_date = focus_date

    def compile_explainer(self, explanation: EXPLANATION) -> Explainer:
        return self.explainer_map[explanation](
            conns=self.conns, focus_date=self.focus_date
        )
