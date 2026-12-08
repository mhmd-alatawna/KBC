"""The interface every test-suite generator implements, whatever its method (LLM-based or not).

A generator gets a user story, the system's API docs and, optionally, the paths of the system's
source code and unit tests, and returns one pytest file that tests the story at system level.
Each implementation keeps its own settings (models, limits) to itself; an API key comes from the caller.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class GeneratedSuite:
    code: str                                   # the pytest file
    notes: dict = field(default_factory=dict)   # free-form info for the results file, e.g. "cost_usd"


class StopRun(Exception):
    """Raised by a generator that can't go on (e.g. it used up its budget); the evaluator stops."""


class SuiteGenerator(ABC):
    def __init__(self, api_key: str | None = None):
        self.api_key = api_key   # from main.py --api-key; generators that call no online model ignore it

    @abstractmethod
    def generate(self, user_story: str, api_docs: dict, source_code_dir: Path | None = None,
                 unit_tests_dir: Path | None = None) -> GeneratedSuite:
        """Return a system-level pytest suite for the user story."""
