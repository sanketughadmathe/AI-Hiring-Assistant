"""
Email and phone validation for candidate creation (API + agent tools).
"""

from __future__ import annotations

import re
from typing import Optional

from email_validator import EmailNotValidError, validate_email


def normalize_phone_optional(value: Optional[str]) -> Optional[str]:
    """Return None if empty; otherwise strip and keep a normalized display string."""
    if value is None:
        return None
    s = value.strip()
    if not s:
        return None
    return s


def validate_phone_normalized(phone: Optional[str]) -> None:
    """
    If phone is None, OK.
    If set: allow leading +; strip other punctuation; require 10-15 digits.
    """
    if phone is None:
        return
    cleaned = phone.strip()
    if not cleaned:
        return
    if not cleaned:
        return
    if cleaned.startswith("+"):
        digits = re.sub(r"\D", "", cleaned[1:])
        if len(digits) < 10 or len(digits) > 15:
            raise ValueError(
                "Invalid phone number: use 10-15 digits (optional leading + for country code)."
            )
    else:
        digits = re.sub(r"\D", "", cleaned)
        if len(digits) < 10 or len(digits) > 15:
            raise ValueError(
                "Invalid phone number: use 10-15 digits (optional leading + for country code)."
            )


def validate_candidate_email(email: str, allowed_domains: set[str]) -> str:
    """
    Validate RFC-like email and domain allowlist (lowercase comparison).
    Returns normalized email. Raises ValueError with a recruiter-safe message.
    """
    if not email or not email.strip():
        raise ValueError("Email is required.")
    try:
        parsed = validate_email(email.strip(), check_deliverability=False)
        normalized = parsed.normalized
    except EmailNotValidError as e:
        raise ValueError(f"Invalid email address: {email.strip()}") from e

    _local, _sep, domain = normalized.partition("@")
    if not domain:
        raise ValueError("Invalid email address: missing domain.")
    domain_lower = domain.lower()
    allowed_lower = {d.lower() for d in allowed_domains if d}
    if not allowed_lower:
        allowed_lower = {"gmail.com", "icloud.com"}
    if domain_lower not in allowed_lower:
        listed = ", ".join(sorted(allowed_lower))
        raise ValueError(
            f"Email must use an allowed domain. Allowed: {listed}. Got: @{domain_lower}"
        )
    return normalized


def normalize_phone_for_storage(phone: Optional[str]) -> Optional[str]:
    """Normalize optional phone to digits with optional leading + for DB storage."""
    if phone is None:
        return None
    s = phone.strip()
    if not s:
        return None
    if s.startswith("+"):
        digits = re.sub(r"\D", "", s[1:])
        return f"+{digits}" if digits else None
    digits = re.sub(r"\D", "", s)
    return digits or None
