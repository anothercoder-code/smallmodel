#!/usr/bin/env python3
"""Conservative single-tool-call repair utility.

Input: raw assistant text (possibly malformed).
Output: normalized single <tool_call>{json}</tool_call> or explicit failure.

Examples (required by spec):
1) Missing closing tag:
   <think>need search</think>
   <tool_call>{"name":"search_web","arguments":{"query":"openclaw ollama"}}

2) Multiple calls:
   <tool_call>{"name":"a","arguments":{"x":1}}</tool_call>
   <tool_call>{"name":"b","arguments":{"y":2}}</tool_call>

3) Prose pollution:
   I should call a tool. <tool_call>{"name":"fetch_doc","arguments":{"id":"123"}}</tool_call>

4) Minor JSON break:
   <tool_call>{"name":"fetch_doc","arguments":{"id":"123",}}</tool_call>
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from typing import List, Optional


TOOL_OPEN = "<tool_call>"
TOOL_CLOSE = "</tool_call>"


@dataclass
class RepairResult:
    ok: bool
    normalized: Optional[str] = None
    reason: Optional[str] = None


def _normalize_tag_tokens(text: str) -> str:
    text = text.replace("<tool_call", "<tool_call")
    text = re.sub(r"(?<!<)tool_call>", "<tool_call>", text)
    text = re.sub(r"</tool_call(?!>)", "</tool_call>", text)
    return text


def _extract_candidate_json(text: str) -> Optional[str]:
    text = _normalize_tag_tokens(text)

    # Preferred: first explicit tag block.
    m = re.search(r"<tool_call>\s*(.*?)\s*</tool_call>", text, flags=re.DOTALL)
    if m:
        return m.group(1).strip()

    # Opening tag exists, closing missing.
    m = re.search(r"<tool_call>\s*(.*)$", text, flags=re.DOTALL)
    if m:
        return m.group(1).strip()

    # No tags: try first JSON object that looks like a tool payload.
    start = text.find("{")
    if start == -1:
        return None
    snippet = text[start:]
    return _first_balanced_json_prefix(snippet)


def _first_balanced_json_prefix(text: str) -> Optional[str]:
    depth = 0
    in_str = False
    esc = False
    start = None
    for i, ch in enumerate(text):
        if start is None:
            if ch == "{":
                start = i
                depth = 1
            continue

        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue

        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1].strip()

    if start is not None:
        # Unclosed object; return tentative string for conservative finishing.
        return text[start:].strip()
    return None


def _repair_json(json_text: str) -> Optional[dict]:
    s = json_text.strip()
    if not s:
        return None

    # Keep first balanced top-level JSON if extra trailing text exists.
    balanced = _first_balanced_json_prefix(s)
    if balanced:
        s = balanced

    # Remove trailing commas before object/array close.
    s = re.sub(r",\s*([}\]])", r"\1", s)

    # Try raw parse.
    parsed = _loads_or_none(s)
    if parsed is None:
        # If braces/brackets are clearly unbalanced, close conservatively.
        if s.count("{") >= s.count("}"):
            s = s + ("}" * (s.count("{") - s.count("}")))
        if s.count("[") >= s.count("]"):
            s = s + ("]" * (s.count("[") - s.count("]")))
        s = re.sub(r",\s*([}\]])", r"\1", s)
        parsed = _loads_or_none(s)

    if not isinstance(parsed, dict):
        return None
    if "name" not in parsed or "arguments" not in parsed:
        return None
    if not isinstance(parsed.get("name"), str) or not parsed["name"].strip():
        return None
    if not isinstance(parsed.get("arguments"), dict):
        return None
    return parsed


def _loads_or_none(s: str):
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        return None


def repair_tool_call(raw_text: str, allowed_tools: Optional[List[str]] = None) -> RepairResult:
    candidate_json = _extract_candidate_json(raw_text)
    if candidate_json is None:
        return RepairResult(ok=False, reason="no_tool_call_candidate")

    payload = _repair_json(candidate_json)
    if payload is None:
        return RepairResult(ok=False, reason="json_unrepairable_or_ambiguous")

    if allowed_tools and payload["name"] not in allowed_tools:
        return RepairResult(ok=False, reason="tool_not_in_allowed_list")

    normalized_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return RepairResult(ok=True, normalized=f"{TOOL_OPEN}{normalized_json}{TOOL_CLOSE}")


def _run_self_tests() -> int:
    cases = [
        (
            "missing closing tag",
            '<think>need search</think>\n<tool_call>{"name":"search_web","arguments":{"query":"openclaw ollama"}}',
            True,
            '<tool_call>{"name":"search_web","arguments":{"query":"openclaw ollama"}}</tool_call>',
        ),
        (
            "multiple calls",
            '<tool_call>{"name":"a","arguments":{"x":1}}</tool_call>\n<tool_call>{"name":"b","arguments":{"y":2}}</tool_call>',
            True,
            '<tool_call>{"name":"a","arguments":{"x":1}}</tool_call>',
        ),
        (
            "prose pollution",
            'I should probably call a tool now.\n<tool_call>{"name":"fetch_doc","arguments":{"id":"123"}}</tool_call>\nThen maybe another one.',
            True,
            '<tool_call>{"name":"fetch_doc","arguments":{"id":"123"}}</tool_call>',
        ),
        (
            "trailing comma",
            '<tool_call>{"name":"fetch_doc","arguments":{"id":"123",}}</tool_call>',
            True,
            '<tool_call>{"name":"fetch_doc","arguments":{"id":"123"}}</tool_call>',
        ),
        (
            "ambiguous failure",
            '<tool_call>{"name":"","arguments":oops}</tool_call>',
            False,
            None,
        ),
    ]

    failed = 0
    for name, raw, should_ok, expected in cases:
        result = repair_tool_call(raw)
        ok = result.ok == should_ok and (expected is None or result.normalized == expected)
        if not ok:
            failed += 1
            print(f"[FAIL] {name}: got={result}")
        else:
            print(f"[PASS] {name}")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Repair malformed XML-like tool call text conservatively.")
    src = parser.add_mutually_exclusive_group(required=False)
    src.add_argument("--input-text", help="Raw assistant output text.")
    src.add_argument("--input-file", help="Path to a file containing raw assistant output text.")
    parser.add_argument("--tools", help="Comma-separated allowed tool names.")
    parser.add_argument("--self-test", action="store_true", help="Run built-in tests and exit.")
    args = parser.parse_args()

    if args.self_test:
        return _run_self_tests()

    if not args.input_text and not args.input_file:
        parser.error("provide --input-text or --input-file, or use --self-test")

    if args.input_file:
        raw = open(args.input_file, "r", encoding="utf-8").read()
    else:
        raw = args.input_text

    allowed_tools = [t.strip() for t in args.tools.split(",")] if args.tools else None
    result = repair_tool_call(raw, allowed_tools=allowed_tools)

    if result.ok:
        print(result.normalized)
        return 0

    print(f"REPAIR_FAILED:{result.reason}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
