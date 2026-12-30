"""POST /api/v1/invoices/extract-pdf and the two readers. No test loads Docling or needs a key."""

import asyncio
import io

import pytest
from langchain_core.messages import AIMessage
from pypdf import PdfWriter

from app.core.exceptions import AppError
from app.routers.dependencies import get_model_builder, get_reader_builder
from app.services import readers
from app.services.pdf import MAX_PDF_BYTES
from tests.builders import changed, copy_of, sample_text
from tests.fakes import FakeModel

URL = "/api/v1/invoices/extract-pdf"


def pdf(pages: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def upload(client, data: bytes):
    return client.post(URL, files={"file": ("invoice.pdf", data, "application/pdf")})


class FakeReader:
    def __init__(self, reply: str | Exception = "", delay: float = 0) -> None:
        self.reply, self.delay, self.calls = reply, delay, 0

    async def read(self, data: bytes) -> str:
        self.calls += 1
        await asyncio.sleep(self.delay)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def use(app, reader: FakeReader, extracted=None) -> None:
    app.dependency_overrides[get_reader_builder] = lambda: lambda: reader
    if extracted is not None:
        app.dependency_overrides[get_model_builder] = lambda: lambda: FakeModel(reply=extracted)


def code(reply) -> tuple[int, str]:
    return reply.status_code, reply.json()["error"]["code"]


def test_the_pdf_text_is_checked_and_returned(app, client):
    text = sample_text("total-wrong")
    use(app, FakeReader(text), changed(copy_of("total-wrong"), total="378.00"))
    result = upload(client, pdf()).json()
    assert result["text"] == text
    assert [(i["rule"], i["field"]) for i in result["issues"]] == [("not_in_text", "total")]


def test_two_pages_are_accepted(app, client):
    use(app, FakeReader(sample_text("clean")), copy_of("clean"))
    assert upload(client, pdf(2)).json()["status"] == "passed"


@pytest.mark.parametrize(
    "data, expected",
    [
        (b"not a pdf", "INVALID_PDF"),
        (b"%PDF-1.7 damaged", "INVALID_PDF"),
        (b"%PDF-" + b"0" * MAX_PDF_BYTES, "PDF_TOO_LARGE"),
        (pdf(3), "PDF_TOO_MANY_PAGES"),
    ],
    ids=["not-a-pdf", "damaged", "too-large", "three-pages"],
)
def test_a_bad_file_is_a_422_even_without_a_key(client, data, expected):
    assert code(upload(client, data)) == (422, expected)


def test_no_file_is_a_validation_error(client):
    assert code(client.post(URL)) == (422, "VALIDATION_ERROR")


def test_without_a_key_nothing_is_read(app, client):
    reader = FakeReader("text")
    use(app, reader)
    assert code(upload(client, pdf())) == (400, "PROVIDER_KEY_MISSING")
    assert reader.calls == 0


@pytest.mark.parametrize(
    "reply, expected",
    [
        ("  \n", (422, "PDF_NO_TEXT")),
        ("x" * 20_001, (422, "PDF_TEXT_TOO_LONG")),
        (RuntimeError("secret invoice text"), (502, "OCR_FAILED")),
        (TimeoutError(), (504, "OCR_TIMEOUT")),
    ],
    ids=["empty", "too-long", "failed", "timeout"],
)
def test_each_reading_problem_has_its_code(app, client, caplog, reply, expected):
    use(app, FakeReader(reply), copy_of("clean"))
    response = upload(client, pdf())
    assert code(response) == expected
    assert "secret invoice text" not in response.text + caplog.text


def test_a_slow_reader_gives_a_504(app, client, settings):
    settings.ocr_timeout_seconds = 0.05
    use(app, FakeReader("text", delay=1), copy_of("clean"))
    assert code(upload(client, pdf())) == (504, "OCR_TIMEOUT")


def error_code(settings) -> str:
    with pytest.raises(AppError) as error:
        readers.build_reader(settings)
    return error.value.code


def test_an_unknown_reader_is_refused(settings):
    settings.ocr_provider = "tesseract"
    assert error_code(settings) == "OCR_PROVIDER_UNKNOWN"


def test_docling_not_installed_is_reported(settings, monkeypatch):
    monkeypatch.setattr(readers, "find_spec", lambda name: None)
    assert error_code(settings) == "OCR_PACKAGE_MISSING"


def test_the_gemini_reader_needs_a_google_key(settings):
    settings.ocr_provider = "gemini"
    # MODEL_API_KEY belongs to the model provider, which is not Google here.
    settings.model_api_key = type(settings.google_api_key)("a-groq-key")
    settings.model_provider = "groq"
    assert error_code(settings) == "OCR_KEY_MISSING"


@pytest.mark.parametrize("finish, expected", [("STOP", None), ("MAX_TOKENS", "OCR_FAILED")])
def test_the_gemini_reader_sends_the_pdf_and_gets_text(finish, expected):
    class Model:
        async def ainvoke(self, messages):
            self.seen = messages
            return AIMessage("Total: 1.00", response_metadata={"finish_reason": finish})

    model = Model()
    reading = readers.read_pdf_text(readers.GeminiReader(model), pdf(), timeout_seconds=5)
    if expected:
        with pytest.raises(AppError) as error:
            asyncio.run(reading)
        assert error.value.code == expected
    else:
        assert asyncio.run(reading) == "Total: 1.00"
        assert model.seen[1].content[0]["mime_type"] == "application/pdf"
