"""The model call. The error tests use the real libraries against a server on this machine."""

import logging

import httpx
import openai
import pytest
from langchain_core.exceptions import OutputParserException

from app.core.config import Settings
from app.core.exceptions import AppError
from app.providers import build_chat_model
from app.services.extraction import extract_fields
from tests.builders import copy_of, sample_text
from tests.fakes import FakeModel

KEY = "sk-test-not-real"
REPLIES = {
    "broken json": {"content": '{"supplier_name": 12'},
    "wrong shape": {"content": '{"supplier_name": "x"}'},
    "empty": {"content": ""},
    "cut off": {"content": '{"supplier', "finish_reason": "length"},
    "filtered": {"content": "", "finish_reason": "content_filter"},
    "refusal": {"refusal": "no"},
    "wrong key": {"status": 401},
    "server error": {"status": 500},
}


async def fail(model, timeout: float = 10) -> AppError:
    with pytest.raises(AppError) as error:
        await extract_fields(model, sample_text("clean"), timeout)
    return error.value


def real_model(provider: str = "openai"):
    return build_chat_model(Settings(_env_file=None, model_provider=provider, model_api_key=KEY))


def answer_with(server, name: str) -> None:
    for field, value in REPLIES[name].items():
        setattr(server, field, value)


async def test_the_text_goes_in_the_human_message_and_the_rules_in_the_system_message():
    model = FakeModel(reply=copy_of("clean"))
    assert await extract_fields(model, "the invoice", 10) == copy_of("clean")
    system, human = model.seen
    assert system.type == "system" and "Never calculate or correct a value" in system.text
    assert human.type == "human" and human.text == "the invoice"


async def test_a_real_reply_is_read(fake_openai):
    fake_openai.content = copy_of("clean").model_dump_json()
    assert await extract_fields(real_model(), sample_text("clean"), 10) == copy_of("clean")


@pytest.mark.parametrize(
    "reply, code",
    [
        ("broken json", "MODEL_OUTPUT_INVALID"),
        ("wrong shape", "MODEL_OUTPUT_INVALID"),
        ("empty", "MODEL_OUTPUT_INVALID"),
        ("cut off", "MODEL_OUTPUT_INVALID"),
        ("filtered", "MODEL_OUTPUT_INVALID"),
        ("refusal", "MODEL_REFUSED"),
        ("wrong key", "PROVIDER_ERROR"),
        ("server error", "PROVIDER_ERROR"),
    ],
)
async def test_each_openai_failure_has_its_code(fake_openai, reply, code):
    answer_with(fake_openai, reply)
    error = await fail(real_model())
    assert (error.code, error.status_code) == (code, 502)
    assert "provider secret detail" not in error.message


# LlamaIndex cannot tell a refusal apart: it arrives as a reply that does not fit.
@pytest.mark.parametrize(
    "reply, code",
    [
        ("broken json", "MODEL_OUTPUT_INVALID"),
        ("cut off", "MODEL_OUTPUT_INVALID"),
        ("refusal", "MODEL_OUTPUT_INVALID"),
        ("wrong key", "PROVIDER_ERROR"),
    ],
)
async def test_each_llamaindex_failure_has_its_code(fake_openai, reply, code):
    pytest.importorskip("llama_index.llms.openai")
    answer_with(fake_openai, reply)
    assert (await fail(real_model("llamaindex:openai"))).code == code


async def test_a_slow_model_gives_a_504(fake_openai):
    fake_openai.delay = 1
    error = await fail(real_model(), timeout=0.2)
    assert (error.code, error.status_code) == ("MODEL_TIMEOUT", 504)


@pytest.mark.parametrize(
    "raised, code",
    [
        (openai.APITimeoutError(request=httpx.Request("POST", "http://x")), "MODEL_TIMEOUT"),
        (OutputParserException("bad"), "MODEL_OUTPUT_INVALID"),
        (ValueError("Unknown model"), "PROVIDER_ERROR"),
    ],
)
async def test_other_errors_have_their_code(raised, code):
    assert (await fail(FakeModel(reply=raised))).code == code


async def test_a_model_that_returns_nothing_is_invalid_output():
    assert (await fail(FakeModel(reply=None))).code == "MODEL_OUTPUT_INVALID"


@pytest.mark.parametrize("reply", ["wrong shape", "wrong key"])
async def test_the_log_has_no_invoice_key_or_provider_text(fake_openai, caplog, reply):
    caplog.set_level(logging.INFO)
    answer_with(fake_openai, reply)
    await fail(real_model())
    assert "Model call failed" in caplog.text
    for secret in ("Northwind", "000417", KEY, "provider secret detail"):
        assert secret not in caplog.text


async def test_the_status_of_a_wrapped_error_is_logged(caplog):
    cause = Exception("provider text")
    cause.code = 401  # as google-genai does
    wrapped = RuntimeError("provider text")
    wrapped.__cause__ = cause
    await fail(FakeModel(reply=wrapped))
    assert "status=401" in caplog.text and "provider text" not in caplog.text
