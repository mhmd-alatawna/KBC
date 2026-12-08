"""The interface every evaluator implements, whatever it measures.

An evaluator runs a test-suite generator (any SuiteGenerator) on AppWorld tasks and judges the suites
it returns. The caller supplies the paths; each implementation keeps its own settings to itself.
"""
from abc import ABC, abstractmethod
from pathlib import Path

from TestSuitesGenerators.generator_interface import SuiteGenerator


class Evaluator(ABC):
    def __init__(self, appworld_root: Path, inputs_dir: Path, tests_dir: Path, results_dir: Path):
        self.appworld_root = appworld_root   # the AppWorld clone
        self.inputs_dir = inputs_dir         # inputs given to generators (API docs, source code, unit tests)
        self.tests_dir = tests_dir           # where generated suites are saved
        self.results_dir = results_dir       # where results are saved

    @abstractmethod
    def evaluate(self, generator: SuiteGenerator, task_ids: list[str] | None = None) -> dict:
        """Run the generator on the tasks (None: the evaluator's own choice), save the results and
        return their summary."""
