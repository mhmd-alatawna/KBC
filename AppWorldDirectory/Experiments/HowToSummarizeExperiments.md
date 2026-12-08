# How to summarize an experiment

Every run worth keeping gets one Markdown document in this folder. Someone who reads it should
understand what was run, what came out and what it means without opening the code, because the code
will change. The document follows the five sections below, in this order.

## Before you write

- **File name:** `<YYYY-MM-DD>_<short-name>.md`, for example `2026-12-08_zero-shot-pilot-20-tasks.md`.
  The date is the day of the run. The name uses only letters, digits, `-` and `_`.
- **Keep the raw outputs.** They live in `TMP/Results/`, which git ignores:
  - `<run_id>.json`, written by the evaluator;
  - `<run_id>_suites/`, a copy of `TMP/GeneratedTests/`. The next run overwrites that folder, so
    make the copy before running anything else;
  - any extra measurement, as `<run_id>_<what>.<ext>`.
- **AppWorld's data stays out of this folder.** AppWorld allows public redistribution of its
  protected data (task instructions, API docs, the apps' data such as names and emails, and its
  evaluation code) only in encrypted form. Experiment documents are committed, so:
  - refer to tasks by ID and describe each in a few generic words of your own;
  - don't paste task instructions, world data or AppWorld's evaluation checks;
  - quote generated code only when the excerpt contains no world data.

  Our own prompt and code can be pasted in full.
- **Check every number** against the raw outputs before you write it down.

## The header

A short table before section 1:

| Field | Content |
|---|---|
| Date | The day of the run |
| Run | Run ID(s) and the results file |
| Generator / Evaluator | Class names, with the model and its main settings |
| Tasks | How many, which split, how they were chosen |
| Cost | The total spent |
| Headline | The one or two numbers that matter most |
| Raw outputs | Where the files in `TMP/Results/` are |
| Reproduce | The command that runs it again |

## 1. Generator and evaluator

Describe the implementation at the level of ideas, so the description stays true after the code
changes.

- **Generator:**
  - what it receives and what it returns;
  - the model, its settings (reasoning effort, output limit, budget) and how it is called;
  - any checks or repair loops;
  - which inputs it ignores.

  **Paste the full prompt** in a code block. If the prompt file changed after the run, paste the
  version the run used and say how you know it is that version.
- **Evaluator:**
  - how it picks tasks;
  - how it runs a suite;
  - exactly how each number is computed: what counts as a passing test, and whether skips and errors
    count as failures.
- **Anything measured outside the evaluator** (a one-off script, a manual check): what it does and
  where its code is. Put short code in an appendix.
- **The environment:** where it ran, the Python version, the AppWorld commit, and any deviation from
  the standard setup.

## 2. Tasks, inputs and expected output

- **The subset:**
  - the selection rule (splits, difficulty quotas, seed);
  - a table with one row per task: ID, difficulty, the apps involved, a few-word topic, and the size
    of AppWorld's reference solution (`num_api_calls` in the task's metadata).
- **The inputs actually given to the generator**, and the ones it could use but didn't. Also what
  it did *not* get that matters, for example the date, the data in the world, or the request limit.
- **The expected output:** the file format, the rules a suite must follow, and what a good suite
  looks like for this experiment.

## 3. The generator's output

Describe what was generated as a whole, before the results judge it. Cover what applies:

| Aspect | Questions to answer |
|---|---|
| Volume and shape | Tests per suite (functions and parametrized cases), lines, helpers. Spread across suites. |
| Did it run | Parse failures, repair turns, suites that couldn't run. |
| The prompt's rules | Allowed imports, one world per test, closing, paging, logins, test names. Count the suites that broke each rule. |
| The project's suite format | Hooks, then tests, then helpers; the helper rule; no branching (see the project's conventions). |
| Scenario coverage | Main flow, alternative flows, edge cases and error cases: how many of each? |
| Assertion depth | Are only responses checked, or is state read back? Is what should stay unchanged checked? |
| Data strategy | Does the test act on the data already in the world, or on data it creates? Does it create missing preconditions or skip? |
| Where expected values come from | Derived independently, or by the same logic that performed the action? Tests that check only their own helpers. |
| API correctness | Wrong parameters, logins, assumed behaviours. |
| Efficiency | API calls per test against AppWorld's limit, run time, LLM cost per task. |
| Code quality | Dead code, odd constructs, readability. |

Give one or two short excerpts that show a trend; keep world data out of them.

## 4. Results

- **The headline numbers** in a table, then the breakdown (by difficulty, by app, by test type) and
  a per-task table.
- **What the numbers mean**, in plain words, and what they don't measure.
- **Failure analysis:** one row per failing test, or per group of tests with the same cause.
  - The columns: task, tests, cause, category, real bug or wrong test.
  - Use stable categories, so experiments can be compared: wrong API use · undocumented rule or
    behaviour · AppWorld limit · wrong data assumption · missing precondition (skip) · harness
    problem · real bug.
  - Count the tests in each category.
- **Success analysis:** why the passing tests pass, and whether a pass is meaningful. A test can
  pass because it checks little.
- If more than one metric was measured, **show them side by side** and explain where they disagree.

## 5. Conclusions and future experiments

- **Conclusions:** a few numbered statements, each backed by a number in section 4.
- **Limits:** sample size, a single run, one model, heuristics used in the counts.
- **Next experiments:** a table with what changes, what is measured, and the expected effect.

## Template

```markdown
# Experiment <n>: <generator>, <evaluator>, <short description>

| Field | Content |
|---|---|
| Date | |
| Run | |
| Generator / Evaluator | |
| Tasks | |
| Cost | |
| Headline | |
| Raw outputs | |
| Reproduce | |

## 1. Generator and evaluator
### Generator
### The prompt
### Evaluator
### Other measurements
### Environment

## 2. Tasks, inputs and expected output
### Tasks
### Inputs
### Expected output

## 3. The generator's output

## 4. Results
### Headline
### Failure analysis
### Success analysis

## 5. Conclusions and future experiments
### Conclusions
### Limits
### Next experiments

## Appendix (optional)
```
