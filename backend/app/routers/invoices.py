from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.routers.dependencies import (
    ModelBuilder,
    ReaderBuilder,
    get_model_builder,
    get_pdf_bytes,
    get_reader_builder,
)
from app.schemas.invoice import CheckRequest, CheckResponse, ExtractRequest, PdfCheckResponse
from app.services.extraction import extract_and_check
from app.services.readers import read_pdf_text
from app.services.rules import check_invoice

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.post("/extract")
async def extract(
    body: ExtractRequest,
    build_model: ModelBuilder = Depends(get_model_builder),
    settings: Settings = Depends(get_settings),
) -> CheckResponse:
    """Read the fields from invoice text with the model, then run the rules."""
    return await extract_and_check(build_model(), body.text, settings)


@router.post("/extract-pdf")
async def extract_pdf(
    data: bytes = Depends(get_pdf_bytes),
    build_model: ModelBuilder = Depends(get_model_builder),
    build_reader: ReaderBuilder = Depends(get_reader_builder),
    settings: Settings = Depends(get_settings),
) -> PdfCheckResponse:
    """Read the text of a PDF invoice, then do what /extract does with text."""
    # Both are built first: a missing key fails before the slow reading.
    model, reader = build_model(), build_reader()
    text = await read_pdf_text(reader, data, settings.ocr_timeout_seconds)
    result = await extract_and_check(model, text, settings)
    return PdfCheckResponse(**dict(result), text=text)


@router.post("/check")
async def check(body: CheckRequest, settings: Settings = Depends(get_settings)) -> CheckResponse:
    """Run the rules on values you send, for example after correcting one. No model, no key."""
    return check_invoice(body.extracted, body.text, settings.amount_tolerance)
