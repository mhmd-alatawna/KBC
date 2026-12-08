# Experiment 1: zero-shot generator, pass-rate evaluator, 20-task pilot

| Field | Content |
|---|---|
| Date | 2026-12-08 |
| Run | `20261208-112904` (`TMP/Results/20261208-112904.json`) |
| Generator / Evaluator | `ZeroShotGenerator` (OpenAI `gpt-6.1-terra`, low reasoning effort) / `PassRateEvaluator`, plus a one-off check of AppWorld goal completion |
| Tasks | 20 train and dev tasks that change state, 7 / 7 / 6 by difficulty 1 / 2 / 3, seed 0 |
| Cost | $0.31 for generation |
| Headline | **Validity:** 78 of 86 test cases pass on the unmodified system (90.7%). **Goal completion:** 10 of 86 cases leave the world in the state AppWorld's own evaluator expects. |
| Raw outputs (git-ignored) | In `TMP/Results/`: `20261208-112904.json`; the suites in `20261208-112904_suites/`; per-test goal results in `20261208-112904_goal_completion.jsonl`; the goal-check plugin in `20261208-112904_aw_goal_plugin.py` |
| Reproduce | `python main.py --generator ZeroShotGenerator --evaluator PassRateEvaluator`. The model's output differs between runs. To rerun these exact suites: `APPWORLD_TASK_ID=<id> pytest TMP/Results/20261208-112904_suites/test_<id>.py` |

The run used the layout from before the 2026-12-08 restructure (`python evaluator.py`). The task
loop and the helpers are the same as in today's `PassRateEvaluator`, and the generator differs only
in its import, the key placeholder and an error message.

## 1. Generator and evaluator

### Generator: `ZeroShotGenerator`

- **Contract:** `generate(user_story, api_docs, source_code_dir, unit_tests_dir)` returns one pytest
  file as a string, plus free-form notes (model, cost, whether a repair was needed).
- **One request per task** to OpenAI's Responses API:
  - **Instructions:** the prompt below, followed by the full API documentation rendered as text.
    The docs cover the 9 apps and Supervisor, 469 APIs, about 58K tokens. Each API is shown as
    `app.api(param: type = default)` with its description, each parameter's description and
    constraints, and the JSON shape of a successful response.
  - **User message:** `# Task`, the story, then "Write the test suite for the user story behind
    this task."
  - The instructions are identical for every task, so OpenAI's prompt caching bills them at the
    cached price after the first task (`prompt_cache_key`).
- **Checks and repair:**
  - The longest Python code block in the reply is taken as the suite.
  - If it doesn't parse, has no test function, or has a test with neither `assert` nor
    `pytest.raises`, the model gets one follow-up turn listing the problems.
- **Not used:** the source code and unit-test paths are accepted but never read.

| Setting | Value |
|---|---|
| Model | `gpt-6.1-terra` |
| Reasoning effort | low |
| Max output tokens | 32,000, reasoning included |
| Prices | $1.00 / $0.05 / $5.00 per million input / cached input / output tokens |
| Budget | $2.00 according to the project notes at the time; the file now says $1.00. The run spent $0.31, so the budget never applied. |

### The prompt

This is `TestSuitesGenerators/zero_shot_prompt.md`, pasted unchanged. The file was last saved at
11:28:38 local time, 26 seconds before the run started, so this is the version the run used.

````markdown
# Your input

You get two things:

- **A task:** one request that a user once asked the system to carry out, written in plain language. It comes in the user message, under `# Task`.
- **The system's API documentation:** it comes after these instructions, under `# API documentation`. The system is a set of apps that are used only through these APIs. For each app it lists its APIs, and for each API its parameters (type, default, constraints) and the shape of a successful response.

# Your task

Treat the task as one example of a user story. Work out which components of the system the task relies on, and write a pytest test suite that tests the user story at system level, through the system's APIs. Test the features in general, not only the exact request in the task.
The goal is to cover the user stories of the system by building a test suite for each user story.

Guidelines for a good test suite:

- **Cover the scenarios.** A user story has a main flow, alternative flows, and edge and error cases. Give each scenario its own test, named after the behavior it checks.
- **Let tests be as long as the scenario needs.** A scenario usually takes a sequence of API calls. Each test makes as many calls as it needs to set up its state, carry out the scenario and check the outcome.
- **Assert every outcome.** Check the responses, and read the state back through the APIs to check what should have changed and what should have stayed the same.
- **Derive expected values from data.** Take them from the scenario and from data the test reads or creates, never from guesses.
- **Keep tests independent and correct.** Each test must pass on its own, in any order, when the system works as the user story requires.

# Writing tests for this system (AppWorld)

Import only the Python standard library, `pytest`, and `from appworld import AppWorld`.

- **Open a fresh copy of the system at the start of every test:** `world = AppWorld(task_id=TASK_ID, experiment_name=EXPERIMENT)`, with both values read from the environment as in the format below. Open exactly one copy per test.
- **Call an API** as `world.apis.<app_name>.<api_name>(<parameters>)`, with keyword arguments named as in the API documentation. It returns Python data (dicts and lists) shaped as the documentation's `returns` shows.
- **A failed call raises an `Exception`** whose message contains the status code and the error message. Check expected failures with `pytest.raises(Exception, match=...)`, matching words from the error message.
- **Close the system after each test** with `AppWorld.close_all()` in `teardown_function`.
- **The account to work with** is the *supervisor's*. The `supervisor` app gives the supervisor's profile and their password for each app. Log in to an app with its `login` API, and pass the returned `access_token` to the APIs that need one. Use this account to call the APIs, to set up the state each test needs, and to read back results for the assertions.
- **Lists come in pages** (`page_index`, `page_limit`). To get all items, go through the pages until one comes back empty.
- **The system's clock** is fixed: inside a test, after the world is open, `datetime.now()` returns the system's current date and time.

**Format:**

```python
import os
import pytest
from appworld import AppWorld

TASK_ID = os.environ.get("APPWORLD_TASK_ID")
EXPERIMENT = os.environ.get("APPWORLD_EXPERIMENT", "kbc_generated")
pytestmark = pytest.mark.skipif(TASK_ID is None, reason="set APPWORLD_TASK_ID to run this suite")


def teardown_function():
    AppWorld.close_all()


def test_<what_this_test_checks>():
    world = AppWorld(task_id=TASK_ID, experiment_name=EXPERIMENT)
    ...
```

Reply with exactly one ```python code block that contains the whole test file.
````

### Evaluator: `PassRateEvaluator`

1. **Inputs, once:** it extracts the API docs, the apps' source code (with `admin`, the bank, and
   `lib`, the shared framework) and the apps' unit tests into `TMP/Inputs/`.
2. **Choosing tasks:**
   - only train and dev tasks whose answer is `None`, meaning they change state rather than
     answer a question;
   - grouped by difficulty, with at most one task per AppWorld scenario;
   - an even quota per difficulty, chosen with a seeded random generator (count 20, seed 0).
3. **For each task:**
   - The story is the task's instruction. The generator gets it with the docs and the two paths.
   - The suite is saved as `TMP/GeneratedTests/test_<task_id>.py`, with a 2-line header.
   - It is run with pytest in its own process, with `APPWORLD_ROOT`, `APPWORLD_TASK_ID` and
     `APPWORLD_EXPERIMENT` set, a junit XML report, and a 900-second timeout.
   - AppWorld's output folder for the suite is deleted afterwards.
   - The results file is rewritten after every task.
4. **The numbers:**
   - **A test case passes** when junit reports no failure, no error and **no skip**: skips count
     as failures.
   - Each parametrized case counts separately. Assertions are not counted.
   - `pass_rate` is passed cases over all cases, pooled over the suites that ran.
   - Also reported: `suites_fully_passing`, the pass rate by difficulty, and the summed cost.

What it measures is **validity**: on the unmodified system every test should pass. It doesn't
measure how strong the tests are.

### Other measurement: AppWorld goal completion (one-off, after the run)

This answers a second question: did the test actually perform the task, as AppWorld's own evaluator
judges it?

- **How:** the same 20 suites were run with a small pytest plugin (Appendix A). Just before each
  test's `AppWorld.close_all()`, the plugin:
  1. calls `supervisor.complete_task()`, because AppWorld expects the solver to mark the task done
     and the generated tests never do; without it the answer check always fails;
  2. saves the world;
  3. runs `world.evaluate()` on it.
- **Counting:** a case completes the goal when every one of AppWorld's checks for the task passes.
- **What it measures:** the final state of each test's own world, whatever the test did, including
  data it created.

### Environment

- **The run:** WSL2 Ubuntu on the project machine, Python 3.13, AppWorld commit `42b5bcf`, the pins
  in `constraints.txt`.
- **The rerun and the goal check:** the Linux VM on the same machine, Python 3.13.18, the same
  commit and pins. The rerun gave the same 78 / 86, with the same 8 cases not passing.

## 2. Tasks, inputs and expected output

### Tasks

The task instructions are not quoted here because of AppWorld's licence (see
`HowToSummarizeExperiments.md`). They are in `appworld/data/tasks/<id>/specs.json` and in the
results file.

| Task | Diff. | Apps the suite used | Topic | Reference solution (API calls) |
|---|---|---|---|---|
| 302c169_3 | 1 | phone | Move one alarm later, disable the others | 20 |
| d4e9306_1 | 1 | spotify | Follow the artists of liked songs and albums | 63 |
| cf6abd2_2 | 1 | simple_note | Uncheck one item in a list note | 7 |
| 68ee2c9_1 | 1 | file_system | Date-prefix downloaded files; move older ones to trash | 205 |
| df61dc5_1 | 1 | phone, venmo | Like this year's transactions with roommates | 50 |
| 396c5a2_3 | 1 | spotify | Queue one artist's songs above a play-count threshold | 7 |
| 3ab5b8b_2 | 1 | spotify | Download the liked songs in the library | 31 |
| 0d8a4ee_2 | 2 | phone, venmo | Text the siblings and roommates who have no Venmo account | 36 |
| 6c2c621_3 | 2 | simple_note, file_system | Export all notes as Markdown files | 91 |
| ccb4494_2 | 2 | spotify | Like the queue's songs played so far | 12 |
| 692c77d_1 | 2 | spotify | Rate the songs in liked playlists 5 stars | 145 |
| 60d0b5b_3 | 2 | venmo | Pay back an approved payment request | 8 |
| 2a163ab_1 | 2 | phone, venmo | Like today's social-feed transactions involving roommates | 29 |
| 29caf6f_1 | 2 | phone, simple_note | Reply to a contact with movie titles from a note | 10 |
| 3c13f5a_3 | 3 | file_system, phone, venmo | Split a bill from a receipt; request roommates' shares | 21 |
| 6104387_2 | 3 | spotify, file_system | Export the music library to CSV, then close the account | 202 |
| 34d9492_3 | 3 | file_system | Sort photos into city folders by creation date | 67 |
| b0a8eae_1 | 3 | simple_note, spotify | Play a playlist long enough for the workout in a note | 103 |
| 22cc237_1 | 3 | simple_note, venmo | Request dinner shares from those who haven't paid | 31 |
| 530b157_3 | 3 | phone, venmo | Pay a contact back, then text them | 18 |

Together the 20 tasks cover all 5 apps that train and dev use.

### Inputs

| Given | Used by this generator |
|---|---|
| The story: the task's instruction, one string | yes |
| The API docs (JSON, rendered as text) | yes |
| Path to the apps' source code | no |
| Path to the apps' unit tests | no |

**Not given:**
- the task's date (tests read it with `datetime.now()` inside the world);
- the supervisor's identity (tests get it from the `supervisor` app);
- the data in the world;
- AppWorld's limit of 1,000 API calls per world.

### Expected output

- **One pytest file** in the prompt's format: standard library, `pytest` and `AppWorld` imports only;
  one fresh world per test; `teardown_function` closing it; the `skipif` line.
- **Tests that check outcomes** with `assert` or `pytest.raises`, through the APIs.
- **One test per scenario** (main flow, alternative flows, edge and error cases), each passing on the
  unmodified system.

## 3. The generator's output

### Volume and shape

| Measure | Value |
|---|---|
| Suites generated / parsed / run | 20 / 20 / 20 |
| Repair turns | 1 (68ee2c9_1; the results file records that a repair happened, not why) |
| Test functions | 75 (2 to 5 per suite) |
| Test cases after `parametrize` | 86 (2 to 11 per suite, 4.3 on average); 5 suites use `parametrize` |
| Lines per suite | 148 to 253, median 186 |
| Helper functions | 86 (4.3 per suite) |
| Tests that check an error case (`pytest.raises`) | 15 functions in 13 suites; 7 suites have none |

### Following the prompt's AppWorld rules

- **Followed by all 20 suites:**
  - imports: only the standard library, `pytest` and `appworld`;
  - exactly one `AppWorld(...)` per test;
  - `teardown_function` with `AppWorld.close_all()`;
  - the `skipif` line;
  - test names that describe a behaviour.
- **Paging:** 18 suites have a paging helper that reads until an empty page. The other two use only
  the file system's directory listing.
- **Logins:** in 19 suites the login uses the right username for every app. 3c13f5a_3 logs in to the
  phone app with the email (see below).

### Following the prompt's guidelines

- **Main flow first:** every suite starts with a main-flow test, followed by alternative and edge
  cases.
- **State is read back:** all 67 test functions that change something call a read API afterwards.
  The other 8 only read. Many also check that other items stayed the same: the other alarms, the
  other notes, the like counts of other transactions.
- **Responses are still checked loosely:** after most calls a test asserts only that `message` is
  present, and relies on the read-back for the real check.
- **Expected values come from data,** either data the test reads or data it creates. One test makes
  up the very input it then checks: 530b157_3 sends itself the text message that holds the amount
  to pay.
- **Independence:**
  - each test opens its own world;
  - tests freely wipe the world's data to set up a scenario, for example deleting all notes
    (6c2c621_3), all alarms (302c169_3) or all likes (d4e9306_1).

### The project's suite format

The project's own convention for hand-written suites is: hooks first, then flat tests, then only
the helpers that are needed, with no branching. The prompt doesn't state it, and the suites don't
follow it:
- all 86 helpers come *before* the tests;
- the only hook is `teardown_function`, which is all the prompt's skeleton shows;
- 23 of the 75 tests branch with `if`, and 34 contain loops.

None of the helpers is a tiny one used only once.

### Data strategy: the main trend

The prompt says "test the features in general, not only the exact request in the task". The model
read that as permission to build its own scenarios. Sorting the 20 main-flow tests by the data they
act on:

| Main-flow test acts on… | Suites |
|---|---|
| Only the data already in the world | 7: d4e9306_1, df61dc5_1, 396c5a2_3, 0d8a4ee_2, 60d0b5b_3, 2a163ab_1, 34d9492_3 |
| The world's data plus items the test adds | 3: 68ee2c9_1, 29caf6f_1, 6104387_2 |
| Data the test creates (alarms, notes, playlists, contacts, files) | 10: 302c169_3, cf6abd2_2, 3ab5b8b_2, 6c2c621_3, ccb4494_2, 692c77d_1, 3c13f5a_3, b0a8eae_1, 22cc237_1, 530b157_3 |

### Where expected values come from

- **The tests carry the task's logic themselves.** In 10 suites a helper performs the task
  (`follow_liked_artists`, `request_unpaid_shares`, `export_notes`, `organize`, …). In the others
  the test does it inline. The test then computes its expected value with the same logic, for
  example in d4e9306_1:

  ```python
  expected = {artist["id"] for item in songs_before + albums_before for artist in item["artists"]}
  follow_liked_artists(spotify, token)   # internally the same comprehension decides whom to follow
  assert following_ids(spotify, token) == following_before | expected
  ```

  Such a test checks that the APIs did what the test asked. It can't catch a misreading of the
  story, because the action and the check share the reading.
- **Some tests don't touch the system.** 7 of the 11 cases in 34d9492_3 test only the file's own
  date-to-city function; their only API call reads the profile.

### Weak spots

- **Loose error checks.** The prompt asks tests to match words from the error message, and the
  model wrote lists of guesses: `"(?i)(snooze|greater|0)"`, `"(?i)(greater|0)"`,
  `"(?i)(account|user|token|credential|password)"`. A pattern containing `0` matches any message
  with a 0 in it, such as status codes 400, 401 and 409. These checks confirm that some error
  happened, not which one.
- **Skipping instead of setting up.** 13 functions call `pytest.skip` when the world lacks the data
  they need. One did skip in this run.
- **A per-app login slip.** It was right in 6 of the 7 suites that use the phone app. The wrong one
  is in a shared helper, so every test of that suite fails:

  ```python
  return getattr(world.apis, app).login(username=profile["email"], password=password)["access_token"]
  # phone.login expects the phone number; the other suites write:
  # username = profile["phone_number"] if app_name == "phone" else profile["email"]
  ```

- **No awareness of the call limit.** 2a163ab_1 reads every one of the 1,089 social-feed items twice.
- **Odd code.** 3c13f5a_3 contains `Decimal(" ninety".strip()) if False else Decimal("90.00")`.

### Cost and time

- **Cost:** $0.3078 in total. The first task cost $0.068, while the instructions were being cached.
  The other 19 cost $0.010 to $0.027 each, $0.013 on average.
- **Time:** about 17 minutes for the 20 tasks, generation and running together.

## 4. Results

### Headline

| Metric | Value |
|---|---|
| Suites that ran | 20 / 20 |
| Test cases passing (validity) | **78 / 86 = 0.907** |
| Suites fully passing | 15 / 20 |
| Test cases completing the task (AppWorld goal) | **10 / 86** (all 10 also pass their own assertions) |
| Tasks with at least one test that passes and completes the task | 8 / 20 |
| Tasks whose suite fully passes *and* has such a test | 6 / 20 |

| Difficulty | Validity | Goal-completing cases | Tasks with a goal-completing test |
|---|---|---|---|
| 1 | 29 / 30 = 0.967 | 6 / 30 | 4 / 7 |
| 2 | 24 / 27 = 0.889 | 3 / 27 | 3 / 7 |
| 3 | 25 / 29 = 0.862 | 1 / 29 | 1 / 6 |

Without the 7 helper-only cases of 34d9492_3, validity would be 71 / 79 = 0.899 overall and
18 / 22 = 0.818 for difficulty 3.

| Task | Diff. | Valid | Goal-completing | Main flow acts on |
|---|---|---|---|---|
| 302c169_3 | 1 | 5 / 5 | 0 | own data |
| d4e9306_1 | 1 | 4 / 4 | 1 | world data |
| cf6abd2_2 | 1 | 4 / 5 | 0 | own data |
| 68ee2c9_1 | 1 | 4 / 4 | 3 | world + added |
| df61dc5_1 | 1 | 4 / 4 | 1 | world data |
| 396c5a2_3 | 1 | 5 / 5 | 1 | world data |
| 3ab5b8b_2 | 1 | 3 / 3 | 0 | own data |
| 0d8a4ee_2 | 2 | 4 / 5 | 1 | world data |
| 6c2c621_3 | 2 | 4 / 4 | 0 | own data |
| ccb4494_2 | 2 | 5 / 5 | 0 | own data |
| 692c77d_1 | 2 | 4 / 4 | 0 | own data |
| 60d0b5b_3 | 2 | 2 / 2 | 1 | world data |
| 2a163ab_1 | 2 | 2 / 4 | 1 | world data |
| 29caf6f_1 | 2 | 3 / 3 | 0 | world + added |
| 3c13f5a_3 | 3 | 0 / 3 | 0 | own data |
| 6104387_2 | 3 | 4 / 4 | 0 | world + added |
| 34d9492_3 | 3 | 11 / 11 | 1 | world data |
| b0a8eae_1 | 3 | 4 / 4 | 0 | own data |
| 22cc237_1 | 3 | 3 / 4 | 0 | own data |
| 530b157_3 | 3 | 3 / 3 | 0 | own data |

**In plain words:**
- The generated tests are mostly correct about the system: 9 in 10 pass on it.
- Few of them carry out the user's request: about 1 in 9. That is not because the assertions are
  weak. It is because most tests act on scenarios they built themselves.
- Both numbers fall as difficulty rises.

### Failure analysis (validity)

None of the 8 cases that didn't pass found a real bug: all are wrong tests, or a skip.

| Task | Cases | Cause | Category |
|---|---|---|---|
| 3c13f5a_3 | 3 | The shared `login` helper logs in to the phone app with the email. The docs say the phone number, so every test fails with 401 before checking anything. | Wrong API use |
| 2a163ab_1 | 2 | The tests call `show_transaction` on all 1,089 social-feed items before and after acting, more than 2,000 calls. AppWorld stops a world at 1,000 (`NumRequestsLimitError`). | AppWorld limit |
| cf6abd2_2 | 1 | The test creates two notes with the same title and gets a 409. Simple Note requires titles to be unique per user: the rule is in the app's models but not in the API docs. | Undocumented rule |
| 0d8a4ee_2 | 1 | The test expects Venmo's user search to find the user's own account. The search leaves out the logged-in user, which the docs don't say. | Undocumented behaviour |
| 22cc237_1 | 1 | `pytest.skip`: the test looks for a recent outgoing payment that wasn't paid back, finds none, and skips instead of creating one. The evaluator counts the skip as a failure. | Missing precondition (skip) |

| Category | Cases |
|---|---|
| Wrong API use | 3 (one cause) |
| AppWorld limit | 2 |
| Undocumented rule or behaviour | 2 |
| Missing precondition (skip) | 1 |
| Real bug | 0 |

The undocumented rule and behaviour can be found only by reading the source code, which this
generator doesn't read. The call limit and the per-app login usernames could simply be stated in the
prompt.

### Success analysis (validity)

- **Tests pass mostly because they control their own scenario.** They create or select the data,
  act on it, and read back what they did. Only things outside their control break them: a doc
  detail, a hidden rule, a limit, missing data.
- **A pass is a narrower claim than it looks:**
  - The task's logic lives in the test, and the expected value is computed with the same logic
    (section 3). So a pass means the APIs behaved consistently with the test's own reading of the
    story.
  - 7 cases pass without exercising the system at all (34d9492_3).
- **The meaningful passes check state well.** For example, the alarm suite (302c169_3) compares
  every alarm's full record after the update, and checks that the alarms it didn't target are
  unchanged.

### Goal completion: successes and failures

- **The data strategy decides the result.** Main-flow tests that complete the task:

  | Main flow acts on | Complete the task |
  |---|---|
  | Only the world's data | 6 of 7 (2a163ab_1's runs out of API calls; its second test, which performs the task, completes it) |
  | The world's data plus added items | 1 of 3 (68ee2c9_1) |
  | Data the test creates | 0 of 10 |

- **Thorough but off-target:** the alarm suite moves an alarm it created, not the user's alarm,
  and leaves new alarms behind, so AppWorld fails it.
- **The right person, the wrong content:** 29caf6f_1 replies to the right contact, but with titles
  from a note it wrote itself.
- **Edge and error tests can't complete the task by design.** For example, an invalid rating that
  must be rejected changes nothing. So goal completion should be judged on the main-flow test, or as
  "at least one test per suite", not on every test.
- **Extra cases can pass too:** 68ee2c9_1 has 3 goal-completing cases, because its alternative
  tests also end in the expected state for this task.

## 5. Conclusions and future experiments

### Conclusions

1. **The zero-shot baseline writes runnable, well-formed suites:**
   - all 20 ran;
   - 90.7% of the cases are valid;
   - the prompt's AppWorld rules were followed almost everywhere.
2. **Validity overstates quality.** Tests mostly check scenarios they built, using the same logic
   to act and to check. They read state back thoroughly, but the check is only as good as their
   reading of the story.
3. **Goal completion is low (10 / 86) and comes down to the data strategy:** 0 of 10 main-flow
   tests on their own data complete the task, against 6 of 7 on the world's data. "Test the
   features in general" pulls against carrying out the actual request.
4. **The failures come from what the model couldn't see or didn't read:**
   - two hidden behaviours, which only the source code shows;
   - the call limit;
   - one per-app login;
   - one missing precondition.
5. **The metrics need settling before the next run:**
   - report skips separately;
   - define success per task;
   - judge goal completion on a dedicated story test.

### Limits

- One run, one model, 20 tasks: the per-difficulty numbers move by a whole suite.
- Section 3's counts (read-back, branching, helpers) come from a static scan of the code, checked
  by hand on about half the suites.
- Goal completion was measured outside the evaluator, with `complete_task()` added by the plugin.

### Next experiments

| Experiment | Change | Measure | Expected effect |
|---|---|---|---|
| Story test | The prompt asks for one test that performs the exact task on the world's existing data and changes nothing else, plus the feature tests | Validity; goal completion of the story test | Goal completion per task rises well above 8 / 20 |
| Prompt fixes | State the 1,000-call limit and the per-app login usernames; create preconditions instead of skipping; match specific error messages | Validity; failure categories | Fewer limit, login and skip failures; stronger error checks |
| Goal-completion evaluator | Turn the plugin into an evaluator that reports validity and goal completion side by side, and skips apart | Both metrics per task | Reproducible numbers for the comparison |
| Source-aware generator | Give the generator the apps' models and API code | Undocumented-rule failures; validity | The hidden-rule failures disappear |
| Test strength | Planted bugs or mutation testing, including the known Venmo card bug | Bugs caught by valid tests | Shows whether passing tests can catch anything |
| Variance | Repeat this run 3 times; try a second model | The spread of each metric | How much of the differences is noise |

## Appendix A: the goal-completion plugin

Save it as `aw_goal_plugin.py` in a folder on `PYTHONPATH`, then run, for example:
`GOAL_RESULTS=goal.jsonl APPWORLD_TASK_ID=<id> pytest <suite> -p aw_goal_plugin`.

```python
"""pytest plugin: before each test's AppWorld.close_all(), save the world and run AppWorld's own
task evaluation on its end state; append one JSON line per test to $GOAL_RESULTS."""
import json, os
from appworld import AppWorld

_state = {"world": None, "test": None}
_orig_init = AppWorld.__init__
_orig_close_all = AppWorld.close_all.__func__

def _init(self, *args, **kwargs):
    _orig_init(self, *args, **kwargs)
    _state["world"] = self

def _close_all(cls, *args, **kwargs):
    world = _state["world"]
    if world is not None:
        try:
            try:  # AppWorld expects the solver to mark the task complete; the generated tests never do
                world.apis.supervisor.complete_task()
            except Exception:
                pass
            world.save()
            tracker = world.evaluate()
            record = {"test": _state["test"], "success": tracker.success, "passed": tracker.pass_count,
                      "total": tracker.num_tests,
                      "failed_requirements": [f.get("requirement", str(f))[:160] if isinstance(f, dict) else str(f)[:160]
                                              for f in tracker.failures]}
        except Exception as error:
            record = {"test": _state["test"], "error": repr(error)[:300]}
        with open(os.environ["GOAL_RESULTS"], "a") as handle:
            handle.write(json.dumps(record) + "\n")
        _state["world"] = None
    _orig_close_all(cls, *args, **kwargs)

AppWorld.__init__ = _init
AppWorld.close_all = classmethod(_close_all)

def pytest_runtest_setup(item):
    _state["test"] = item.nodeid.split("::")[-1]
```
