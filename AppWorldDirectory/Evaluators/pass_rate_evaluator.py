"""Pass-rate evaluator: runs a test-suite generator on AppWorld tasks and measures how many of its
tests pass on the unmodified system. Run it through main.py (see the README); the caller supplies
the paths, and the evaluator's own settings are constructor arguments.

A generator's own settings (e.g. the zero-shot generator's model, API key and budget) live in its
own file; the evaluator only calls the interface.

For each task, the task's instruction is the user story. The generator gets it together with the
API docs (JSON) and the paths of the apps' source code and unit tests. The suite it returns is
saved as <tests_dir>/test_<task_id>.py and run with pytest on the task's world.
Metric: the percentage of generated tests that pass; on the unmodified system all should.

Inputs are extracted once into inputs_dir (api_docs.json, source_code/, unit_tests/); delete
api_docs.json there to rebuild them. Results go to <results_dir>/<run_id>.json.
"""
import datetime
import importlib.util
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

from Evaluators.evaluator_interface import Evaluator
from TestSuitesGenerators.generator_interface import StopRun, SuiteGenerator

DOC_APPS = ["supervisor", "amazon", "file_system", "gmail", "phone", "simple_note",
            "splitwise", "spotify", "todoist", "venmo"]
CODE_APPS = DOC_APPS + ["admin", "lib"]   # admin is the bank; lib is the shared app framework


# ----------------------------------------------------------------------------- inputs
def prepare_inputs(appworld: Path, inputs: Path) -> dict:
    """Extract the API docs, the apps' source code and their unit tests once; return the docs."""
    docs_file = inputs / "api_docs.json"
    if not docs_file.exists():
        apps_src = appworld / "src" / "appworld" / "apps"
        docs = {}
        for app in DOC_APPS:
            raw = json.loads((appworld / "data" / "api_docs" / "standard" / f"{app}.json").read_text(encoding="utf-8"))
            info = tomllib.loads((apps_src / app / "info.toml").read_text(encoding="utf-8"))
            docs[app] = {"description": info.get("description", ""),
                         "apis": {name: {k: api[k] for k in ("description", "parameters", "response_schemas")}
                                  for name, api in raw.items()}}
        skip = shutil.ignore_patterns("__pycache__", "*.pyc", "test_api_docs.py")
        for app in CODE_APPS:
            shutil.copytree(apps_src / app, inputs / "source_code" / app, ignore=skip, dirs_exist_ok=True)
        shutil.copytree(appworld / "tests" / "package" / "apps", inputs / "unit_tests", ignore=skip,
                        dirs_exist_ok=True)
        shutil.copy2(appworld / "tests" / "lib.py", inputs / "unit_tests" / "lib.py")  # helpers the tests import
        docs_file.write_text(json.dumps(docs, indent=1), encoding="utf-8")
    return json.loads(docs_file.read_text(encoding="utf-8"))


def pick_tasks(appworld: Path, count: int, seed: int) -> list[str]:
    """Train and dev tasks that change state (no questions), spread evenly over the difficulty
    levels, at most one per scenario. The same seed gives the same tasks."""
    by_level = {}
    for split in ("train", "dev"):
        for task_id in (appworld / "data" / "datasets" / f"{split}.txt").read_text(encoding="utf-8").split():
            truth = appworld / "data" / "tasks" / task_id / "ground_truth"
            if json.loads((truth / "answer.json").read_text(encoding="utf-8")) is None:
                level = json.loads((truth / "metadata.json").read_text(encoding="utf-8"))["difficulty"]
                by_level.setdefault(level, {}).setdefault(task_id.rsplit("_", 1)[0], []).append(task_id)
    rng, chosen = random.Random(seed), []
    for index, level in enumerate(sorted(by_level)):
        quota = count // len(by_level) + (index < count % len(by_level))
        scenarios = sorted(by_level[level])
        rng.shuffle(scenarios)
        chosen += [rng.choice(sorted(by_level[level][s])) for s in scenarios[:quota]]
    return chosen


# ----------------------------------------------------------------------------- running a suite
def run_suite(suite: Path, task_id: str, appworld: Path, timeout_s: int) -> dict:
    """Run one suite with pytest in its own process; return its status and per-test outcomes."""
    experiment = f"kbc_eval_{task_id}"
    env = {**os.environ, "APPWORLD_ROOT": str(appworld), "APPWORLD_TASK_ID": task_id,
           "APPWORLD_EXPERIMENT": experiment}
    with tempfile.TemporaryDirectory() as work:
        junit = Path(work, "junit.xml")
        # rootdir = the suite's own folder, and no config file elsewhere: pytest 9 otherwise collects from the
        # folder both share (e.g. /) and fails on files it can't read, such as locked Windows files in /mnt/c.
        command = [sys.executable, "-m", "pytest", str(suite), "-q", "--rootdir", str(suite.parent),
                   "-p", "no:cacheprovider", "--junitxml", str(junit)]
        try:
            process = subprocess.run(command, cwd=work, env=env, capture_output=True, text=True,
                                     encoding="utf-8", errors="replace", timeout=timeout_s)
            status = "ok" if process.returncode in (0, 1) and junit.exists() else "not_runnable"
            output = process.stdout + process.stderr
        except subprocess.TimeoutExpired:
            status, output = "timeout", ""
        tests = []
        if status == "ok":
            for case in ET.parse(junit).getroot().iter("testcase"):
                problem = next((c for c in case if c.tag in ("failure", "error", "skipped")), None)
                tests.append({"test": case.get("name"), "passed": problem is None,
                              "message": "" if problem is None else (problem.get("message") or "")[:300]})
    shutil.rmtree(appworld / "experiments" / "outputs" / experiment, ignore_errors=True)
    result = {"status": status, "passed": sum(t["passed"] for t in tests), "total": len(tests), "tests": tests}
    if status == "not_runnable":
        result["error"] = "\n".join(output.strip().splitlines()[-10:])
    return result


# ----------------------------------------------------------------------------- summary
def summarize(results: list[dict]) -> dict:
    ran = [r for r in results if r["status"] == "ok"]
    passed, total = sum(r["passed"] for r in ran), sum(r["total"] for r in ran)
    by_level = {}
    for r in ran:
        level = by_level.setdefault(str(r["difficulty"]), [0, 0])
        level[0], level[1] = level[0] + r["passed"], level[1] + r["total"]
    return {"tests_passed": passed, "tests_total": total,
            "pass_rate": round(passed / total, 3) if total else None,
            "suites_run": f"{len(ran)}/{len(results)}",
            "suites_fully_passing": sum(r["passed"] == r["total"] for r in ran),
            "pass_rate_by_difficulty": {k: round(p / t, 3) if t else None for k, (p, t) in sorted(by_level.items())},
            "cost_usd": round(sum(r.get("notes", {}).get("cost_usd", 0) for r in results), 4)}


# ----------------------------------------------------------------------------- evaluator
class PassRateEvaluator(Evaluator):
    def __init__(self, appworld_root: Path, inputs_dir: Path, tests_dir: Path, results_dir: Path,
                 count: int = 20, seed: int = 0, timeout: int = 900):
        super().__init__(appworld_root, inputs_dir, tests_dir, results_dir)
        self.count = count        # sample size when no tasks are given
        self.seed = seed          # seed of the sample
        self.timeout = timeout    # seconds per suite

    def evaluate(self, generator: SuiteGenerator, task_ids: list[str] | None = None) -> dict:
        missing = [m for m in ("appworld", "pytest") if importlib.util.find_spec(m) is None]
        if missing:  # check before spending anything on generation
            sys.exit(f"{sys.executable} can't import {', '.join(missing)}. Run with the AppWorld "
                     "interpreter (WSL: ~/.venvs/appworld/bin/python).")
        appworld = self.appworld_root.resolve()
        api_docs = prepare_inputs(appworld, self.inputs_dir)
        task_ids = task_ids or pick_tasks(appworld, self.count, self.seed)
        generator_name, evaluator_name = type(generator).__name__, type(self).__name__
        run_id = f"{datetime.datetime.now():%Y%m%d-%H%M%S}"
        suites_dir, results_file = self.tests_dir, self.results_dir / f"{run_id}.json"
        suites_dir.mkdir(parents=True, exist_ok=True)
        results_file.parent.mkdir(parents=True, exist_ok=True)
        print(f"Run {run_id}: {len(task_ids)} tasks, generator {generator_name}, evaluator {evaluator_name}")

        results = []
        for number, task_id in enumerate(task_ids, 1):
            task = appworld / "data" / "tasks" / task_id
            story = json.loads((task / "specs.json").read_text(encoding="utf-8"))["instruction"]
            difficulty = json.loads((task / "ground_truth" / "metadata.json").read_text(encoding="utf-8"))["difficulty"]
            result = {"task_id": task_id, "difficulty": difficulty, "story": story}
            try:
                suite = generator.generate(story, api_docs, self.inputs_dir / "source_code",
                                           self.inputs_dir / "unit_tests")
            except StopRun as error:
                print(f"Stopped: {error}")
                break
            except Exception as error:  # one failed generation shouldn't stop the run
                suite, result["error"] = None, repr(error)
            if suite is None or not suite.code.strip():
                result.update(status="generation_failed", passed=0, total=0)
            else:
                result["notes"] = suite.notes
                path = suites_dir / f"test_{task_id}.py"
                header = f"# Generated for AppWorld task {task_id} (run {run_id}).\n# Story: {story}\n\n"
                path.write_text(header + suite.code, encoding="utf-8")
                result.update(run_suite(path, task_id, appworld, self.timeout))
            results.append(result)
            print(f"[{number}/{len(task_ids)}] {task_id} (difficulty {difficulty}): {result['status']}, "
                  f"{result['passed']}/{result['total']} passed")
            if result.get("error"):
                print("    " + result["error"].replace("\n", "\n    "))
            results_file.write_text(json.dumps(  # saved after every task, so a crash loses nothing
                {"run_id": run_id, "generator": generator_name, "evaluator": evaluator_name,
                 "summary": summarize(results), "tasks": results}, indent=1), encoding="utf-8")

        summary = summarize(results)
        print(json.dumps(summary, indent=1))
        print(f"Results: {results_file}")
        return summary
