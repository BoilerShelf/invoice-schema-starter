from collections.abc import Callable

from fastapi import Depends, UploadFile
from langchain_core.language_models import BaseChatModel

from app.core.config import Settings, get_settings
from app.providers import build_chat_model
from app.services.pdf import MAX_PDF_BYTES, check_pdf
from app.services.readers import Reader, build_reader

ModelBuilder = Callable[[], BaseChatModel]
ReaderBuilder = Callable[[], Reader]


def get_model_builder(settings: Settings = Depends(get_settings)) -> ModelBuilder:
    """Gives the route a way to build the model, and lets tests swap it.

    The model is not built here: a route builds it after the request has been checked, so
    bad text gets 422 and an unknown sample gets 404 even when no key is set.
    """
    return lambda: build_chat_model(settings)


def get_reader_builder(settings: Settings = Depends(get_settings)) -> ReaderBuilder:
    return lambda: build_reader(settings)


async def get_pdf_bytes(file: UploadFile) -> bytes:
    """The uploaded file, checked before any key or reader is needed."""
    data = await file.read(MAX_PDF_BYTES + 1)  # one extra byte shows that it is too large
    check_pdf(data)
    return data
