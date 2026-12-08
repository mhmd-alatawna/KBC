# TestSuitesGenerators

A generator turns a user story into a system-level pytest suite. Generators know nothing about the
evaluators or the AppWorld engine: they only see the inputs below.

## The interface (`generator_interface.py`)

| Item | Meaning |
|---|---|
| `SuiteGenerator(api_key=None)` | The only constructor argument is the API key, which `main.py` passes from `--api-key`. Generators that call no online model ignore it, so any method fits. Each implementation keeps its other settings (model, limits) in its own file. |
| `generate(user_story, api_docs, source_code_dir=None, unit_tests_dir=None)` | `user_story`: the task's instruction. `api_docs`: `{app: {"description", "apis": {api: {"description", "parameters", "response_schemas"}}}}` for the 9 apps and Supervisor. The two paths point at the apps' source code and unit tests. Returns a `GeneratedSuite`. |
| `GeneratedSuite(code, notes)` | `code`: the whole pytest file. `notes`: free-form information copied into the results; evaluators add up `notes["cost_usd"]` when it is there. |
| `StopRun` | Raise it to end the whole run, for example when a budget is used up. Any other exception fails only the current task. |

How a suite reaches the system is set by the evaluator that runs it. For `PassRateEvaluator`, each
test opens its own world with `AppWorld(task_id=..., experiment_name=...)`, taking both values from
the environment variables `APPWORLD_TASK_ID` and `APPWORLD_EXPERIMENT` (see the format at the end of
`zero_shot_prompt.md`).

## Implemented generators

### `ZeroShotGenerator` (`zero_shot_generator.py` + `zero_shot_prompt.md`)

The baseline: one LLM request per task, through OpenAI's Responses API. It needs the API key
(`main.py --api-key`).

1. The instructions are `zero_shot_prompt.md` followed by the API docs rendered as text (about 58K
   tokens). They are the same for every task, so they are prompt-cached after the first one.
2. The request asks for a test suite for the user story behind the task.
3. The suite is the reply's Python code block. If there is no code block, the code doesn't parse,
   or a test has no `assert` or `pytest.raises`, the model gets one more turn to fix it.
4. The source-code and unit-test paths are accepted but not used yet.

Settings, as constants at the top of `zero_shot_generator.py`:

| Constant | Default | Meaning |
|---|---|---|
| `MODEL` | `gpt-6.1-terra` | the model |
| `REASONING_EFFORT` | `low` | none, low, medium, high, xhigh or max |
| `BUDGET_USD` | `1.00` | the generator ends the run (`StopRun`) once it has spent this much |
| `PRICES` | `(1.00, 0.05, 5.00)` | the model's USD per million tokens: input, cached input, output. Change it together with `MODEL`. |
| `MAX_OUTPUT_TOKENS` | `32000` | includes the model's reasoning tokens |

The prompt has three sections:

- **Your input:** the task and the API documentation.
- **Your task:** treat the task as one example of a user story and test its features in general.
  One test per scenario (main flow, alternative flows, edge and error cases); assert every outcome,
  including what should stay the same; take expected values from data; keep tests independent.
- **Writing tests for this system (AppWorld):** a fresh world per test, `world.apis` calls, failed
  calls raising exceptions, the supervisor's account, paging, the fixed clock and a format skeleton.

## Adding a generator

1. Add a file here, for example `my_generator.py`, with a class that subclasses `SuiteGenerator`
   (`from TestSuitesGenerators.generator_interface import GeneratedSuite, StopRun, SuiteGenerator`),
   keeps the constructor `(api_key=None)` (inherited, or passed on to `super().__init__`) and implements `generate`.
2. Run it: `python main.py --generator MyGenerator --evaluator PassRateEvaluator`.
