"""The invoices shipped in backend/samples, so the quick start is one short command."""

from pathlib import Path

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.routers.dependencies import ModelBuilder, get_model_builder
from app.schemas.invoice import CheckResponse, SamplesResponse
from app.services.extraction import extract_and_check

router = APIRouter(prefix="/samples", tags=["samples"])

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"


def _sample_names() -> list[str]:
    return sorted(path.stem for path in SAMPLES_DIR.glob("*.txt"))


def get_sample_text(name: str) -> str:
    # Only a shipped name is ever turned into a file path.
    if name not in _sample_names():
        raise AppError(
            "SAMPLE_NOT_FOUND",
            "No sample has that name. GET /api/v1/samples lists them.",
            status_code=404,
        )
    return (SAMPLES_DIR / f"{name}.txt").read_text(encoding="utf-8")


@router.get("")
async def list_samples() -> SamplesResponse:
    return SamplesResponse(samples=_sample_names())


@router.post("/{name}/extract")
async def extract_sample(
    text: str = Depends(get_sample_text),
    build_model: ModelBuilder = Depends(get_model_builder),
    settings: Settings = Depends(get_settings),
) -> CheckResponse:
    return await extract_and_check(build_model(), text, settings)
