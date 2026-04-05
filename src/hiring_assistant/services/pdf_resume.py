"""
Extract plain text from resume PDFs (local upload). Best-effort; scanned PDFs may be empty.
"""

from __future__ import annotations

import logging
from io import BytesIO

from pypdf import PdfReader

logger = logging.getLogger(__name__)


def extract_text_from_pdf_bytes(data: bytes) -> str:
    """
    Concatenate extracted text from all pages. Raises ValueError if unreadable or empty.
    """
    if not data or not data.strip():
        raise ValueError("Empty file.")

    try:
        reader = PdfReader(BytesIO(data), strict=False)
    except Exception as e:
        logger.warning("PdfReader failed: %s", e)
        raise ValueError("Could not read PDF (corrupt or not a PDF).") from e

    if getattr(reader, "is_encrypted", False):
        try:
            ok = reader.decrypt("")  # type: ignore[union-attr]
        except Exception:
            ok = 0
        if not ok:
            raise ValueError("Password-protected PDFs are not supported.")

    parts: list[str] = []
    for i, page in enumerate(reader.pages):
        try:
            t = page.extract_text() or ""
        except Exception as e:
            logger.warning("extract_text page %s: %s", i, e)
            t = ""
        t = t.strip()
        if t:
            parts.append(t)

    out = "\n\n".join(parts).strip()
    if not out:
        raise ValueError(
            "No text extracted from PDF. It may be image-only; paste text or use an OCR’d PDF."
        )
    return out
