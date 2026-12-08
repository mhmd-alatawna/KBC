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
