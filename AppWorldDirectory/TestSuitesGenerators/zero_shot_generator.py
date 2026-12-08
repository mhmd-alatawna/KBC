"""Zero-shot test-suite generator.

One prompt (zero_shot_prompt.md + the API docs) and the user story go to an OpenAI model in a
single request (Responses API). If the reply has no parsable code, or a test without assertions, the model gets
one follow-up turn to fix it. The source-code and unit-test paths are accepted but not used yet.

The settings below belong to this generator only; change them here.
"""
import ast
import json
import os
import re
import time
from pathlib import Path

import requests

from TestSuitesGenerators.generator_interface import GeneratedSuite, StopRun, SuiteGenerator

# ----------------------------------------------------------------------------- settings
MODEL = "gpt-6.1-terra"
REASONING_EFFORT = "low"                         # none | low | medium (model default) | high | xhigh | max
BUDGET_USD = 1.00                                # the generator stops once it has spent this much
PRICES = (1.00, 0.05, 5.00)                      # MODEL's USD per million tokens: input, cached input,
                                                 # output (prompts up to 272K tokens)
MAX_OUTPUT_TOKENS = 32000                        # includes the model's reasoning tokens
API_URL = "https://api.openai.com/v1/responses"
PROMPT = Path(__file__).with_name("zero_shot_prompt.md")


class ZeroShotGenerator(SuiteGenerator):
    def __init__(self, api_key: str | None = None):
        super().__init__(api_key)
        if not self.api_key:
            raise RuntimeError("ZeroShotGenerator needs an API key: python main.py ... --api-key <key>")
        self.instructions = PROMPT.read_text(encoding="utf-8")
        self.spent_usd = 0.0

    def generate(self, user_story, api_docs, source_code_dir=None, unit_tests_dir=None) -> GeneratedSuite:
        system = self.instructions + "\n\n# API documentation\n\n" + render_api_docs(api_docs)
        messages = [{"role": "user",
                     "content": f"# Task\n\n{user_story}\n\nWrite the test suite for the user story behind this task."}]
        reply, cost = self._ask(system, messages)
        code = extract_code(reply)
        problems = find_problems(code)
        repaired = bool(problems)
        if problems:
            messages += [{"role": "assistant", "content": reply},
                         {"role": "user", "content": "The test file has these problems:\n"
                          + "\n".join(f"- {p}" for p in problems)
                          + "\nReply with the corrected, complete file in one ```python code block."}]
            reply, more = self._ask(system, messages)
            code, cost = extract_code(reply) or code, cost + more
            problems = find_problems(code)
        return GeneratedSuite(code=code or "", notes={"model": MODEL, "cost_usd": round(cost, 5),
                                                      "repaired": repaired, "problems": problems})

    def _ask(self, system: str, messages: list[dict]) -> tuple[str, float]:
        if self.spent_usd >= BUDGET_USD:
            raise StopRun(f"Spent ${self.spent_usd:.4f} of the ${BUDGET_USD:.2f} budget.")
        body = {"model": MODEL, "instructions": system, "input": messages,
                "max_output_tokens": MAX_OUTPUT_TOKENS, "reasoning": {"effort": REASONING_EFFORT},
                "prompt_cache_key": "kbc-zero-shot"}  # the instructions are the same for every task: cached
        headers = {"Authorization": f"Bearer {self.api_key}"}
        for attempt in range(4):
            response = requests.post(API_URL, headers=headers, json=body, timeout=600)
            if response.status_code in (401, 403) or (response.status_code == 429 and "insufficient_quota" in response.text):
                raise StopRun(f"OpenAI API error {response.status_code}: {response.text[:300]}")  # no task can succeed
            if response.status_code not in (429, 500, 502, 503) or attempt == 3:
                break
            time.sleep(10 * 2 ** attempt)
        if response.status_code != 200:
            raise RuntimeError(f"OpenAI API error {response.status_code}: {response.text[:300]}")
        data = response.json()
        usage = data.get("usage") or {}
        cached = (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
        price_in, price_cached, price_out = PRICES
        cost = ((usage.get("input_tokens", 0) - cached) * price_in + cached * price_cached
                + usage.get("output_tokens", 0) * price_out) / 1e6
        self.spent_usd += cost
        text = "".join(part.get("text", "") for item in data.get("output", []) if item.get("type") == "message"
                       for part in item.get("content", []) if part.get("type") == "output_text")
        return text, cost


def render_api_docs(api_docs: dict) -> str:
    """Compact text: per app its description, per API its signature, parameters and response."""
    lines = []
    for app, app_docs in api_docs.items():
        lines += [f"## App: {app}", app_docs["description"], ""]
        for name, api in app_docs["apis"].items():
            params = ", ".join(p["name"] + ": " + p["type"] + ("" if p["required"] else f" = {json.dumps(p['default'])}")
                               for p in api["parameters"])
            lines += [f"{app}.{name}({params})", f"  {api['description']}"]
            for p in api["parameters"]:
                constraints = f" Constraints: {'; '.join(p['constraints'])}" if p["constraints"] else ""
                lines.append(f"  - {p['name']}: {p['description']}{constraints}")
            lines += ["  returns: " + json.dumps(api["response_schemas"].get("success"), separators=(",", ":")), ""]
    return "\n".join(lines)


def extract_code(reply: str) -> str | None:
    blocks = re.findall(r"```(?:python)?[ \t]*\n(.*?)```", reply, re.DOTALL)
    return max(blocks, key=len).strip() + "\n" if blocks else None


def find_problems(code: str | None) -> list[str]:
    if not code:
        return ["The reply has no ```python code block."]
    try:
        tree = ast.parse(code)
    except SyntaxError as error:
        return [f"The file does not parse: {error.msg} (line {error.lineno})."]
    tests = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test")]
    if not tests:
        return ["The file has no test functions."]
    return [f"{t.name} has no assert and no pytest.raises." for t in tests
            if not any(isinstance(n, ast.Assert) or (isinstance(n, ast.Attribute) and n.attr == "raises")
                       for n in ast.walk(t))]
