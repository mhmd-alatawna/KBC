# AppWorldDirectory

Our adaptation of the [AppWorld](https://github.com/StonyBrookNLP/appworld) benchmark for evaluating
**system-level test-suite generation**. The system under test is all the AppWorld apps together. Each
AppWorld task is treated as a user story, and a generator writes a pytest suite for it. An evaluator
runs a generator on tasks and judges the suites it returns.

## Structure

| Path | What it holds |
|---|---|
| `appworld/` | AppWorld's clone, put there by `setup.sh`. It is empty in our repo: AppWorld's unpacked code must stay private, so it is never committed. |
| [`TestSuitesGenerators/`](TestSuitesGenerators/README.md) | The generator interface and the generators: the zero-shot LLM baseline and its prompt. |
| [`Evaluators/`](Evaluators/README.md) | The evaluator interface and the evaluators: the pass-rate evaluator. |
| [`Experiments/`](Experiments/HowToSummarizeExperiments.md) | One write-up per experiment, `<YYYY-MM-DD>_<short-name>.md`, following `HowToSummarizeExperiments.md`. A run's raw outputs stay in `TMP/Results` and are not in git. |
| `TMP/` | What runs produce, kept empty in git. `Inputs/`: the generators' inputs, extracted from AppWorld on the first run. `GeneratedTests/`: one suite per task, `test_<task_id>.py`. `Results/`: one JSON file per run, plus the copies of runs' suites that experiment write-ups refer to. |
| `setup.sh` | Checks the project's structure and sets up AppWorld, step by step. |
| `main.py` | Runs an evaluation: a generator and an evaluator, chosen by class name. |
| `constraints.txt` | Dependency versions AppWorld needs (see Known issues). |

## Setup

You need Linux or WSL2 (Ubuntu 24.04) with Python 3.11+, git and git-lfs. The script offers to
install missing tools with apt. In a Linux shell (not PowerShell):

```bash
bash setup.sh
```

Each step says what it does and asks before running. Finished steps are detected and skipped, so
the script is safe to re-run. The steps:

1. Check the project structure.
2. Check the system tools.
3. Clone AppWorld into `appworld/`, at the commit this project was built on.
4. Fetch AppWorld's encrypted bundles (`git lfs pull`).
5. Create the virtual environment (`~/.venvs/appworld`, or set `APPWORLD_VENV`) and install AppWorld with the pins in `constraints.txt`.
6. Unpack AppWorld's code (`appworld install --repo`).
7. Download the benchmark data (about 174 MB).
8. Smoke test: open one task and call one API.
9. Verify everything: AppWorld's unit tests and every task. This is slow; one Todoist unit test is a known failure.

## Running AppWorld

```bash
source ~/.venvs/appworld/bin/activate
cd appworld
appworld play          # the playground, at http://localhost:8000/playground
appworld serve apis    # the apps' APIs as an HTTP server
```

AppWorld's own documentation is in `appworld/README.md`.

## Running an evaluation

With the virtual environment active, from this folder:

```bash
python main.py --list                                                     # available classes
python main.py --generator ZeroShotGenerator --evaluator PassRateEvaluator --api-key <your-key>
python main.py --generator ZeroShotGenerator --evaluator PassRateEvaluator --api-key <your-key> --tasks afc0fce_3,df61dc5_3
```

`--generator` and `--evaluator` take exact class names. `--api-key` is passed to the generator:
`ZeroShotGenerator` needs it, and generators that call no online model ignore it. Without `--tasks`, the evaluator picks its
own sample of tasks. Suites are saved in `TMP/GeneratedTests` (a later run overwrites a task's
suite), and results in `TMP/Results/<run_id>.json`.

To run a saved suite again by hand:

```bash
APPWORLD_ROOT=$PWD/appworld APPWORLD_TASK_ID=302c169_3 pytest TMP/GeneratedTests/test_302c169_3.py -v
```

## Adding a generator or an evaluator

Add a file with a subclass of the interface to `TestSuitesGenerators/` or `Evaluators/`, then pass
its class name to `main.py`. Nothing else changes. Their READMEs give the details.

## Known issues

- `constraints.txt` pins `pydantic`, `fastapi`, `sqlmodel` and `opentelemetry-api`. Newer releases break AppWorld; `opentelemetry-api` 1.46 makes every API call fail.
- Only one AppWorld world can be open per process, so each suite runs in its own pytest process.
