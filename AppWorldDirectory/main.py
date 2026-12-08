"""Evaluate a test-suite generator with an evaluator, both chosen by their exact class names.

Run from AppWorldDirectory with the AppWorld venv active:
    python main.py --list
    python main.py --generator ZeroShotGenerator --evaluator PassRateEvaluator --api-key <key>
    python main.py --generator ZeroShotGenerator --evaluator PassRateEvaluator --api-key <key> --tasks afc0fce_3,df61dc5_3

Generators are looked up in TestSuitesGenerators/, evaluators in Evaluators/. Everything a run
produces goes to TMP/ (Inputs, GeneratedTests, Results).
"""
import argparse
import importlib
import inspect
import pkgutil
import sys
from pathlib import Path

from Evaluators.evaluator_interface import Evaluator
from TestSuitesGenerators.generator_interface import SuiteGenerator

HERE = Path(__file__).resolve().parent
TMP = HERE / "TMP"


def find_classes(folder: str, base: type) -> dict[str, type]:
    """The concrete subclasses of `base` defined in the modules of `folder`, by class name."""
    classes = {}
    for module in pkgutil.iter_modules([str(HERE / folder)]):
        for value in vars(importlib.import_module(f"{folder}.{module.name}")).values():
            if inspect.isclass(value) and issubclass(value, base) and not inspect.isabstract(value):
                classes[value.__name__] = value
    return classes


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--generator", help="class name of a generator in TestSuitesGenerators/")
    parser.add_argument("--evaluator", help="class name of an evaluator in Evaluators/")
    parser.add_argument("--tasks", help="comma-separated task IDs (default: the evaluator's own sample)")
    parser.add_argument("--api-key", help="API key, passed to the generator (for generators that call an online model)")
    parser.add_argument("--list", action="store_true", help="list the available generators and evaluators")
    args = parser.parse_args()

    generators = find_classes("TestSuitesGenerators", SuiteGenerator)
    evaluators = find_classes("Evaluators", Evaluator)
    available = f"generators: {', '.join(sorted(generators))}; evaluators: {', '.join(sorted(evaluators))}"
    if args.list:
        print(available.replace("; ", "\n"))
        return
    if args.generator not in generators or args.evaluator not in evaluators:
        parser.error(f"give an existing --generator and --evaluator ({available})")

    sys.stdout.reconfigure(errors="replace")  # a console that can't show a character won't crash the run
    evaluator = evaluators[args.evaluator](appworld_root=HERE / "appworld", inputs_dir=TMP / "Inputs",
                                           tests_dir=TMP / "GeneratedTests", results_dir=TMP / "Results")
    evaluator.evaluate(generators[args.generator](api_key=args.api_key), args.tasks.split(",") if args.tasks else None)


if __name__ == "__main__":
    main()
