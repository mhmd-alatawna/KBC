# Evaluators

An evaluator runs a generator on AppWorld tasks and judges the suites it returns. It receives the
generator as an object that implements `SuiteGenerator`, so it never depends on a specific generator.

## The interface (`evaluator_interface.py`)

| Item | Meaning |
|---|---|
| `Evaluator(appworld_root, inputs_dir, tests_dir, results_dir)` | The caller supplies the paths: the AppWorld clone, and where to keep the generators' inputs, the generated suites and the results (`main.py` passes `appworld/` and the folders in `TMP/`). An implementation may add its own keyword arguments with defaults. |
| `evaluate(generator, task_ids=None) -> dict` | Runs the generator on the tasks (`None`: the evaluator's own choice), saves the results and returns their summary. |

## Implemented evaluators

### `PassRateEvaluator` (`pass_rate_evaluator.py`)

Measures whether the generated tests are valid: on the unmodified system, all of them should pass.

1. On first use, it extracts the generators' inputs into `inputs_dir`:
   - `api_docs.json`: the 9 apps and Supervisor, 469 APIs;
   - `source_code/`: the apps, Supervisor, `admin` (the bank) and `lib` (the shared app framework);
   - `unit_tests/`: the apps' unit tests and the helpers they import.

   Delete `api_docs.json` to rebuild them.
2. For each task, the task's instruction is the user story. The generator gets it together with
   the API docs and the paths of the source code and unit tests.
3. The suite is saved as `<tests_dir>/test_<task_id>.py` (a later run overwrites it) and run with
   pytest in its own process, with `APPWORLD_ROOT`, `APPWORLD_TASK_ID` and `APPWORLD_EXPERIMENT` set.
   AppWorld's output folder for the suite is removed afterwards.
4. The results are saved after every task in `<results_dir>/<run_id>.json`, so a crash loses nothing.

Settings, as constructor arguments:

| Argument | Default | Meaning |
|---|---|---|
| `count` | `20` | how many tasks to sample when no tasks are given |
| `seed` | `0` | the sample's seed: the same seed gives the same tasks |
| `timeout` | `900` | seconds allowed per suite |

**The sample:** train and dev tasks that change state (no question tasks), spread evenly over the
difficulty levels 1 / 2 / 3 (7 / 7 / 6 for 20 tasks), at most one task per scenario.

**The results file:** `run_id`, `generator`, `evaluator`, `summary` and `tasks`. Each task has its
`task_id`, `difficulty`, `story`, `status` (`ok`, `not_runnable`, `timeout` or `generation_failed`),
`passed` and `total`, each test's outcome with its failure message, and the generator's `notes`.

**The summary:** `tests_passed`, `tests_total`, `pass_rate`, `suites_run`, `suites_fully_passing`,
`pass_rate_by_difficulty` and `cost_usd`.

**Reading it:** a failing test is either a wrong test or a real bug in AppWorld; the failure
messages tell them apart. The metric measures whether the tests are valid, not how strong they are.

## Adding an evaluator

1. Add a file here, for example `my_evaluator.py`, with a class that subclasses `Evaluator`
   (`from Evaluators.evaluator_interface import Evaluator`). Its constructor takes the four paths,
   plus any settings of its own as keyword arguments with defaults, and it implements `evaluate`.
   The helpers in `pass_rate_evaluator.py` (`prepare_inputs`, `pick_tasks`, `run_suite`) can be imported.
2. Run it: `python main.py --generator ZeroShotGenerator --evaluator MyEvaluator`.
