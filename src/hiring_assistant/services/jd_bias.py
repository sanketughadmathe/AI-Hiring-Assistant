"""
JD bias analysis via Gemini structured JSON (gender, age, cultural, disability, exclusionary).
"""

from __future__ import annotations

import datetime as dt
import json
import logging
from typing import Any, List

from google import genai
from google.genai import types
from pydantic import BaseModel, Field, field_validator

from hiring_assistant.config import settings

logger = logging.getLogger(__name__)

JD_BIAS_MODEL = "gemini-2.5-flash"

_BIAS_SYSTEM = """You are a job description bias analyzer. Your job is to review job descriptions and identify language that may introduce bias in hiring — including gender-coded words, age bias, cultural exclusion, disability exclusion, or unnecessarily restrictive requirements.

You must respond ONLY with a valid JSON object. No explanation, no preamble, no markdown."""

_ALLOWED_CATEGORIES = frozenset(
    {"gender", "age", "cultural", "disability", "exclusionary"}
)


class BiasFlagItem(BaseModel):
    phrase: str = ""
    category: str = "exclusionary"
    reason: str = ""
    suggestion: str = ""

    @field_validator("category", mode="before")
    @classmethod
    def normalize_category(cls, v: Any) -> str:
        s = str(v or "").strip().lower()
        if s in _ALLOWED_CATEGORIES:
            return s
        return "exclusionary"


class JdBiasResult(BaseModel):
    bias_detected: bool = False
    bias_score: int = Field(default=0, ge=0, le=100)
    flags: List[BiasFlagItem] = Field(default_factory=list)
    summary: str = ""

    @field_validator("bias_score", mode="before")
    @classmethod
    def coerce_score(cls, v: Any) -> int:
        try:
            n = int(round(float(v)))
        except (TypeError, ValueError):
            return 0
        return max(0, min(100, n))


def build_jd_text(title: str, description: str, requirements: List[str]) -> str:
    parts = [f"Title: {title.strip()}"]
    body = (description or "").strip()
    if body:
        parts.append("")
        parts.append("Description:")
        parts.append(body)
    reqs = [str(r).strip() for r in (requirements or []) if str(r).strip()]
    if reqs:
        parts.append("")
        parts.append("Requirements:")
        parts.extend(f"- {r}" for r in reqs)
    return "\n".join(parts).strip()


def neutral_bias_result(summary: str = "Bias check unavailable.") -> JdBiasResult:
    return JdBiasResult(
        bias_detected=False,
        bias_score=0,
        flags=[],
        summary=summary,
    )


def _normalize_bias_payload(raw: Any) -> JdBiasResult:
    if isinstance(raw, JdBiasResult):
        return raw
    if isinstance(raw, dict):
        return JdBiasResult.model_validate(raw)
    raise ValueError("Bias response is not a valid object")


async def analyze_jd_bias(jd_text: str) -> JdBiasResult:
    """
    Call Gemini with structured JSON. Raises on hard failures; callers can catch and use neutral_bias_result.
    """
    key = (settings.google_api_key or "").strip()
    # On Google Cloud, genai.Client can use the service account if api_key is None.

    text = (jd_text or "").strip()
    if not text:
        return neutral_bias_result("No job text to analyze.")

    user_prompt = f"""Analyze the following job description for biased language.

Return a JSON object with this exact structure:
{{
  "bias_detected": true or false,
  "bias_score": a number from 0 to 100 where 0 is completely neutral and 100 is highly biased,
  "flags": [
    {{
      "phrase": "the exact phrase from the JD",
      "category": one of ["gender", "age", "cultural", "disability", "exclusionary"],
      "reason": "one sentence explaining why this is biased",
      "suggestion": "a neutral replacement phrase"
    }}
  ],
  "summary": "one sentence overall assessment"
}}

If no bias is detected, return an empty flags array.

Job description:
{text}
"""

    # If key is empty, Client attempts to use Vertex AI settings + ADC.
    client = genai.Client(
        api_key=key or None,
        project=settings.gcp_project_id or None,
        location=settings.gcp_region or None,
    )
    config = types.GenerateContentConfig(
        temperature=0.2,
        response_mime_type="application/json",
        response_schema=JdBiasResult,
    )

    full_prompt = f"{_BIAS_SYSTEM}\n\n{user_prompt}"
    try:
        resp = await client.aio.models.generate_content(
            model=JD_BIAS_MODEL,
            contents=full_prompt,
            config=config,
        )
    except Exception as e:
        logger.exception("JD bias API call failed")
        raise ValueError(f"Model request failed: {e}") from e

    parsed = getattr(resp, "parsed", None)
    if parsed is not None:
        try:
            return _normalize_bias_payload(parsed)
        except Exception as e:
            logger.warning("Parsed bias payload failed validation: %s", e)

    raw_text = getattr(resp, "text", None) or ""
    raw_text = raw_text.strip()
    if not raw_text:
        raise ValueError("Model returned empty response.")

    try:
        data = json.loads(raw_text)
        return _normalize_bias_payload(data)
    except (json.JSONDecodeError, ValueError) as e:
        logger.warning("Could not parse bias JSON: %s", raw_text[:500])
        raise ValueError("Model returned invalid JSON.") from e


async def analyze_jd_bias_safe(jd_text: str) -> tuple[JdBiasResult, dt.datetime | None]:
    """
    Never raises: returns (result, checked_at). checked_at is None only if we skipped remote call (no key / empty text).
    """
    now = dt.datetime.now(dt.UTC)
    key = (settings.google_api_key or "").strip()
    # Safe methods continue to attempt analysis; genai will fail later if no ADC/key found.

    text = (jd_text or "").strip()
    if not text:
        return neutral_bias_result("No job text to analyze."), now

    try:
        out = await analyze_jd_bias(text)
        return out, now
    except Exception as e:
        logger.warning("JD bias analysis failed, using neutral defaults: %s", e)
        return neutral_bias_result("Bias analysis could not be completed."), now
