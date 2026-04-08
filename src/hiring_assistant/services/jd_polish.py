"""
JD polish: refine a template or spec into a full posting via Gemini (structured JSON).
"""

from __future__ import annotations

import json
import logging
from typing import Any

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from hiring_assistant.config import settings

logger = logging.getLogger(__name__)

JD_POLISH_MODEL = "gemini-2.5-flash"


class JdPolishOutput(BaseModel):
    """Structured response from the polish model."""

    title: str = Field(..., min_length=1)
    description: str = Field(default="")
    requirements: list[str] = Field(default_factory=list)


def normalize_polish_payload(raw: Any) -> JdPolishOutput:
    """Validate dict / model instance into ``JdPolishOutput``."""
    if isinstance(raw, JdPolishOutput):
        return raw
    if isinstance(raw, dict):
        return JdPolishOutput.model_validate(raw)
    raise ValueError("Polish response is not a valid object")


async def polish_jd(
    *,
    title: str,
    seniority: str,
    remote_policy: str,
    must_have: list[str],
    nice_to_have: list[str],
    company_notes: str | None = None,
    draft_description: str | None = None,
    draft_requirements: list[str] | None = None,
) -> JdPolishOutput:
    """
    Call Gemini with JSON schema output. Raises ``ValueError`` on config issues
    or unparseable model output.
    """
    key = (settings.google_api_key or "").strip()
    # On Google Cloud, genai.Client can use the service account if api_key is None.

    user_lines = [
        "Refine the following into one compelling, inclusive job posting.",
        f"Base title: {title.strip()}",
        f"Seniority level: {seniority}",
        f"Work arrangement: {remote_policy}",
        f"Must-have skills / themes: {must_have or ['(none specified)']}",
        f"Nice-to-have skills / themes: {nice_to_have or ['(none specified)']}",
    ]
    if company_notes and company_notes.strip():
        user_lines.append(f"Company / product context: {company_notes.strip()}")
    user_lines.append("")
    user_lines.append("Current draft description (improve and replace if empty):")
    user_lines.append(draft_description.strip() if draft_description else "(none)")
    user_lines.append("")
    user_lines.append("Current draft requirements list (refine; keep must-haves first):")
    user_lines.append(
        json.dumps(draft_requirements or [], ensure_ascii=False)
        if draft_requirements is not None
        else "[]"
    )
    user_lines.append("")
    user_lines.append(
        "Return JSON only. Description must include: a short company-style hook, "
        "About the role, What you will do (bullets), Tech stack when relevant, "
        "must-haves vs nice-to-haves in prose, and what good looks like in the first 6 months. "
        "Requirements array: must-haves first; prefix nice-to-haves with 'Nice to have:'."
    )
    prompt = "\n".join(user_lines)

    # If key is empty, Client attempts to use Vertex AI settings + ADC.
    client = genai.Client(
        api_key=key or None,
        project=settings.gcp_project_id or None,
        location=settings.gcp_region or None,
    )
    config = types.GenerateContentConfig(
        temperature=0.6,
        response_mime_type="application/json",
        response_schema=JdPolishOutput,
    )

    try:
        resp = await client.aio.models.generate_content(
            model=JD_POLISH_MODEL,
            contents=prompt,
            config=config,
        )
    except Exception as e:
        logger.exception("JD polish API call failed")
        raise ValueError(f"Model request failed: {e}") from e

    parsed = getattr(resp, "parsed", None)
    if parsed is not None:
        try:
            return normalize_polish_payload(parsed)
        except Exception as e:
            logger.warning("Parsed polish payload failed validation: %s", e)

    text = getattr(resp, "text", None) or ""
    text = text.strip()
    if not text:
        raise ValueError("Model returned empty response.")

    try:
        data = json.loads(text)
        return normalize_polish_payload(data)
    except (json.JSONDecodeError, ValueError) as e:
        logger.warning("Could not parse polish JSON: %s", text[:500])
        raise ValueError("Model returned invalid JSON.") from e
