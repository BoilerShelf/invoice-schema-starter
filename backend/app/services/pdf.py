"""Checks an uploaded file before anything reads it."""

import io

from pypdf import PdfReader

from app.core.exceptions import AppError

# Small on purpose: this kit is for one short invoice.
MAX_PDF_BYTES = 4 * 1024 * 1024
MAX_PDF_PAGES = 2


def check_pdf(data: bytes) -> None:
    """Raise a 422 for a file that is too large, is not a PDF, or has too many pages."""
    if len(data) > MAX_PDF_BYTES:
        raise AppError("PDF_TOO_LARGE", "The PDF is larger than 4 MB.", status_code=422)
    if not data.startswith(b"%PDF-"):
        raise _invalid()
    try:
        pages = len(PdfReader(io.BytesIO(data)).pages)
    except Exception:  # a damaged or locked file raises many different types
        raise _invalid() from None
    if pages == 0:
        raise _invalid()
    if pages > MAX_PDF_PAGES:
        raise AppError(
            "PDF_TOO_MANY_PAGES",
            f"The PDF has more than {MAX_PDF_PAGES} pages.",
            status_code=422,
        )


def _invalid() -> AppError:
    return AppError("INVALID_PDF", "The file is not a PDF that can be opened.", status_code=422)
