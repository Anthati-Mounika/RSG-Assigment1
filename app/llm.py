"""Action list: an LLM turns FINDINGS into advice. It never produces numbers.

Safety design (see DECISIONS.md):
1. The LLM only receives the compact findings built from crawler output, never raw HTML.
2. Scores/metrics are computed before the LLM is called and are never read back from it.
3. Its answer must be JSON in a fixed shape; anything else is rejected.
4. Any action quoting a number that is not in the findings is dropped (hallucination guard).
5. If the LLM is missing, slow, or fails any check, deterministic rules write the list instead.
"""
import json
import os
import re

import requests

from . import config

KNOWN_EFFORTS = {"low", "medium", "high"}
_NUMBER = re.compile(r"(?<![A-Za-z])\d+(?:\.\d+)?")
SAFE_NUMBERS = {"301"}          # HTTP redirect code mentioned as advice, not as a measurement


class LLMError(Exception):
    pass


# ---------------------------------------------------------------------------------
# Building the compact findings
# ---------------------------------------------------------------------------------
def build_findings(metrics, overall) -> dict:
    return {
        "overall_score": overall["score"],
        "metrics": [{
            "id": m.id, "name": m.name, "status": m.status, "score": m.score, "weight": m.weight,
            "summary": m.summary, "rule": m.good_vs_bad, "measured_by": m.how_measured,
            "examples": m.top_issues[:5],
        } for m in metrics],
    }


def _allowed_numbers(findings: dict) -> set:
    return set(_NUMBER.findall(json.dumps(findings))) | SAFE_NUMBERS


# ---------------------------------------------------------------------------------
# Rule-based fallback (also the reference behaviour)
# ---------------------------------------------------------------------------------
def rule_based_actions(metrics) -> list:
    effort = {"title_meta": "low", "broken_links": "low", "headings": "low",
              "structured_data": "medium", "ai_crawler_access": "low"}
    open_items = [m for m in metrics if m.status in ("fail", "warn")]
    # Biggest score loss first: weight x points lost.
    open_items.sort(key=lambda m: m.weight * (100 - (m.score or 0)), reverse=True)
    actions = []
    for m in open_items[:config.MAX_ACTIONS]:
        example = f" For example: {m.top_issues[0]}." if m.top_issues else ""
        actions.append({
            "priority": len(actions) + 1, "metric": m.id, "effort": effort.get(m.id, "medium"),
            "action": f"{m.fix_hint}{example}",
            "why": f"{m.name} is rated '{m.status}'. {m.summary}",
        })
    if not actions:
        actions.append({
            "priority": 1, "metric": "title_meta", "effort": "low",
            "action": "No urgent fixes found. Re-run this audit after each big content release or site change.",
            "why": "All measured metrics are passing.",
        })
    return actions


# ---------------------------------------------------------------------------------
# Prompt + validation
# ---------------------------------------------------------------------------------
def build_prompt(findings: dict) -> str:
    ids = [m["id"] for m in findings["metrics"]]
    return (
        "You are an SEO assistant for a marketing team. Below are FINDINGS produced by a website crawler.\n"
        "Write a short, prioritised list of at most "
        f"{config.MAX_ACTIONS} actions a marketer can finish THIS WEEK.\n\n"
        "Rules:\n"
        "- Use ONLY the findings. Do not invent pages, tools or facts.\n"
        "- Do not calculate or change any score. If you mention a number it must appear in the findings.\n"
        "- Most valuable action first. Plain language, no jargon without a short explanation.\n"
        "- Skip metrics whose status is 'pass'.\n"
        f"- 'metric' must be one of: {', '.join(ids)}.\n"
        "- 'effort' must be low, medium or high.\n\n"
        "Return ONLY JSON, no markdown, in exactly this shape:\n"
        '{"actions":[{"priority":1,"metric":"<id>","action":"<what to do>","why":"<business reason>","effort":"low"}]}\n\n'
        "FINDINGS:\n" + json.dumps(findings, ensure_ascii=False)
    )


def parse_actions(raw: str, findings: dict) -> list:
    """Validate the model output. Raises LLMError if nothing usable is left."""
    text = (raw or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise LLMError("model did not return valid JSON") from exc
    items = data.get("actions") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise LLMError("JSON has no 'actions' list")

    known = {m["id"] for m in findings["metrics"]}
    allowed = _allowed_numbers(findings)
    cleaned = []
    for item in items:
        if not isinstance(item, dict):
            continue
        action, why = item.get("action"), item.get("why")
        metric = item.get("metric")
        if not (isinstance(action, str) and action.strip() and isinstance(why, str) and why.strip()):
            continue
        if metric not in known:
            continue
        if any(n not in allowed for n in _NUMBER.findall(action + " " + why)):
            continue                                            # number not backed by the crawler
        effort = item.get("effort") if item.get("effort") in KNOWN_EFFORTS else "medium"
        order = item.get("priority") if isinstance(item.get("priority"), int) else 99
        cleaned.append((order, {"metric": metric, "action": action.strip(), "why": why.strip(),
                                "effort": effort}))
    if not cleaned:
        raise LLMError("no valid actions after validation")
    cleaned.sort(key=lambda pair: pair[0])
    out = []
    for index, (_, entry) in enumerate(cleaned[:config.MAX_ACTIONS], start=1):
        out.append({"priority": index, **entry})
    return out


# ---------------------------------------------------------------------------------
# Providers
# ---------------------------------------------------------------------------------
class LLMClient:
    name = "none"
    model = ""

    def complete(self, prompt: str) -> str:            # pragma: no cover - interface
        raise NotImplementedError


class GeminiClient(LLMClient):
    name = "gemini"

    def __init__(self, api_key, model=None):
        self.api_key, self.model = api_key, model or "gemini-2.5-flash"

    def complete(self, prompt):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        body = {"contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
        # Key goes in a header, never in the URL, so it cannot leak through error messages or logs.
        resp = requests.post(url, headers={"x-goog-api-key": self.api_key}, json=body,
                             timeout=120)
        resp.raise_for_status()
        try:
            return resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMError("unexpected Gemini response shape") from exc


class GroqClient(LLMClient):
    name = "groq"

    def __init__(self, api_key, model=None):
        self.api_key, self.model = api_key, model or "llama-3.3-70b-versatile"

    def complete(self, prompt):
        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"}, timeout=config.LLM_TIMEOUT,
            json={"model": self.model, "temperature": 0.2, "response_format": {"type": "json_object"},
                  "messages": [{"role": "user", "content": prompt}]})
        resp.raise_for_status()
        try:
            return resp.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMError("unexpected Groq response shape") from exc


class OllamaClient(LLMClient):
    name = "ollama"

    def __init__(self, base_url=None, model=None):
        self.base_url = (base_url or "http://localhost:11434").rstrip("/")
        self.model = model or "llama3.2"

    def complete(self, prompt):
        resp = requests.post(f"{self.base_url}/api/chat", timeout=config.LLM_TIMEOUT * 4, json={
            "model": self.model, "stream": False, "format": "json",
            "messages": [{"role": "user", "content": prompt}]})
        resp.raise_for_status()
        try:
            return resp.json()["message"]["content"]
        except (KeyError, TypeError, ValueError) as exc:
            raise LLMError("unexpected Ollama response shape") from exc


def client_from_env(env=None):
    """Pick a provider from environment variables; None means 'use the rule-based list'."""
    env = os.environ if env is None else env
    provider = (env.get("LLM_PROVIDER") or "").strip().lower()
    model = (env.get("LLM_MODEL") or "").strip() or None
    if provider == "none":
        return None
    if not provider:
        provider = "gemini" if env.get("GEMINI_API_KEY") else "groq" if env.get("GROQ_API_KEY") else ""
    if provider == "gemini" and env.get("GEMINI_API_KEY"):
        return GeminiClient(env["GEMINI_API_KEY"], model)
    if provider == "groq" and env.get("GROQ_API_KEY"):
        return GroqClient(env["GROQ_API_KEY"], model)
    if provider == "ollama":
        return OllamaClient(env.get("OLLAMA_URL"), model)
    return None


def safe_reason(exc) -> str:
    """Short, key-free explanation of why the LLM step failed (shown to the user)."""
    response = getattr(exc, "response", None)
    if response is not None and getattr(response, "status_code", None):
        hints = {400: "bad request, check LLM_MODEL", 401: "API key rejected", 403: "API key not allowed",
                 404: "model name not found, set LLM_MODEL", 429: "rate limit reached, try again shortly"}
        code = response.status_code
        return f"HTTP {code}: {hints.get(code, 'provider error')}"
    if isinstance(exc, LLMError):
        return str(exc)
    if isinstance(exc, requests.exceptions.Timeout):
        return "timed out"
    if isinstance(exc, requests.exceptions.ConnectionError):
        return "could not connect to the LLM provider"
    return type(exc).__name__


def describe_client(client) -> dict:
    if client is None:
        return {"configured": False, "provider": None, "model": None}
    return {"configured": True, "provider": client.name, "model": client.model}


# ---------------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------------
def make_action_plan(metrics, overall, client=None, use_llm=True) -> dict:
    findings = build_findings(metrics, overall)
    fallback = {"source": "rules", "model": None, "actions": rule_based_actions(metrics), "note": None}
    if not use_llm:
        fallback["note"] = "LLM disabled for this request; actions written by built-in rules."
        return fallback
    if client is None:
        fallback["note"] = "No LLM configured (set GEMINI_API_KEY or GROQ_API_KEY); actions written by built-in rules."
        return fallback
    try:
        actions = parse_actions(client.complete(build_prompt(findings)), findings)
    except Exception as exc:       # the LLM is optional: ANY failure must fall back, never break the audit
        fallback["note"] = f"LLM call failed ({safe_reason(exc)}); actions written by built-in rules."
        return fallback
    return {"source": "llm", "model": f"{client.name}:{client.model}", "actions": actions, "note": None}
