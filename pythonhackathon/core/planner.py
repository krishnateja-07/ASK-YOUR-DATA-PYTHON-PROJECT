"""
Query Planner Module
Converts natural-language questions into structured JSON query plans.
Supports optional LLM providers (Anthropic Claude, Google Gemini, OpenAI) via Python
standard-library urllib (zero heavy SDK dependencies), and falls back cleanly to
the deterministic rule-based parser when no API key is configured.
"""

from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from core.fallback_parser import parse_question as fallback_parse

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """\
You are a strict data query planner for a CSV analytics engine.
Your ONLY job is to convert the user's question into a valid JSON query plan.

RULES:
1. Output ONLY valid JSON — no prose, no markdown fences.
2. Never invent column names; use ONLY the exact column names listed below.
3. Never compute or guess numeric answers.

JSON Schema:
{
  "operation": "count|sum|mean|min|max|median|std|filter|top_n|bottom_n|sort|unique|group_agg|search|describe|shape|missing|chart|summary|duplicates|correlation",
  "columns": ["<col>"],
  "group_by": "<col or null>",
  "filter_col": "<col or null>",
  "filter_op": "==|!=|>|>=|<|<=|contains|isin|null",
  "filter_val": "<string or number or boolean or null>",
  "n": <int or null>,
  "sort_col": "<col or null>",
  "ascending": <boolean or null>,
  "chart_type": "bar|line|pie|histogram|scatter|null",
  "x_col": "<col or null>",
  "y_col": "<col or null>",
  "agg_func": "sum|mean|count|min|max|null",
  "confidence": <float 0.0-1.0>,
  "explanation": "<one concise sentence>"
}
"""


def build_plan(
    question: str,
    columns: List[str],
    dtypes: Dict[str, str],
    context: Optional[Dict[str, Any]] = None,
    sample_values: Optional[Dict[str, List[str]]] = None,
    api_key: Optional[str] = None,
    provider: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a validated JSON query plan using an optional LLM or the rule-based fallback."""
    chosen_provider, chosen_key = _resolve_credentials(provider, api_key)

    if chosen_provider and chosen_key:
        try:
            plan = _call_llm(
                provider=chosen_provider,
                api_key=chosen_key,
                question=question,
                columns=columns,
                dtypes=dtypes,
                context=context,
            )
            plan["planner_mode"] = f"ai:{chosen_provider}"
            return _sanitize_plan(plan, columns)
        except Exception as exc:
            logger.warning("LLM planner (%s) failed: %s; falling back to rule parser.", chosen_provider, exc)

    plan = fallback_parse(
        question,
        columns,
        context=context,
        dtypes=dtypes,
        sample_values=sample_values,
    )
    plan["planner_mode"] = "python-rule-engine"
    return _sanitize_plan(plan, columns)


def _resolve_credentials(
    provider: Optional[str],
    api_key: Optional[str],
) -> tuple[Optional[str], Optional[str]]:
    clean_key = (api_key or "").strip()
    clean_prov = (provider or "").strip().lower()

    if clean_key:
        if clean_prov in ("anthropic", "gemini", "openai"):
            return clean_prov, clean_key
        if clean_key.startswith("sk-ant-"):
            return "anthropic", clean_key
        if clean_key.startswith("AIza"):
            return "gemini", clean_key
        if clean_key.startswith("sk-"):
            return "openai", clean_key
        return "gemini", clean_key

    env_map = [
        ("anthropic", os.environ.get("ANTHROPIC_API_KEY", "").strip()),
        ("gemini", os.environ.get("GEMINI_API_KEY", "").strip()),
        ("openai", os.environ.get("OPENAI_API_KEY", "").strip()),
    ]
    if clean_prov in ("anthropic", "gemini", "openai"):
        for p, k in env_map:
            if p == clean_prov and k:
                return p, k
    for p, k in env_map:
        if k:
            return p, k
    return None, None


def _build_user_prompt(
    question: str,
    columns: List[str],
    dtypes: Dict[str, str],
    context: Optional[Dict[str, Any]],
) -> str:
    col_desc = "\n".join(f"  - {c} ({dtypes.get(c, 'text')})" for c in columns)
    ctx_str = f"\nPrevious plan context:\n{json.dumps(context)}\n" if context else ""
    return (
        f"Dataset columns:\n{col_desc}\n"
        f"{ctx_str}\n"
        f"Question: {question}\n\n"
        "Return ONLY the JSON query plan."
    )


def _post_json(url: str, headers: Dict[str, str], payload: Dict[str, Any]) -> Dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _extract_json_text(raw: str) -> Dict[str, Any]:
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def _call_llm(
    provider: str,
    api_key: str,
    question: str,
    columns: List[str],
    dtypes: Dict[str, str],
    context: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    user_prompt = _build_user_prompt(question, columns, dtypes, context)

    if provider == "anthropic":
        data = _post_json(
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
            {
                "model": "claude-3-5-sonnet-latest",
                "max_tokens": 512,
                "system": _SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": user_prompt}],
            },
        )
        text = data["content"][0]["text"]
        return _extract_json_text(text)

    if provider == "gemini":
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.5-flash:generateContent?key={api_key}"
        )
        data = _post_json(
            url,
            {},
            {
                "system_instruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
                "contents": [{"parts": [{"text": user_prompt}]}],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
            },
        )
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return _extract_json_text(text)

    if provider == "openai":
        data = _post_json(
            "https://api.openai.com/v1/chat/completions",
            {"Authorization": f"Bearer {api_key}"},
            {
                "model": "gpt-4o-mini",
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
            },
        )
        text = data["choices"][0]["message"]["content"]
        return _extract_json_text(text)

    raise ValueError(f"Unsupported provider: {provider}")


def _sanitize_plan(plan: Dict[str, Any], columns: List[str]) -> Dict[str, Any]:
    """Validate and whitelist all column names in the plan against the dataset."""
    col_set = set(columns)
    col_lower = {c.lower(): c for c in columns}

    def resolve(col: Optional[str]) -> Optional[str]:
        if col is None:
            return None
        if col in col_set:
            return col
        return col_lower.get(str(col).lower())

    plan["filter_col"] = resolve(plan.get("filter_col"))
    plan["sort_col"] = resolve(plan.get("sort_col"))
    plan["group_by"] = resolve(plan.get("group_by"))
    plan["x_col"] = resolve(plan.get("x_col"))
    plan["y_col"] = resolve(plan.get("y_col"))
    plan["columns"] = [r for c in (plan.get("columns") or []) if (r := resolve(c)) is not None]
    return plan
