import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage

from app.core.config import Settings
from app.core.exceptions import AppError
from app.providers import build_chat_model, get_provider, langchain_provider
from app.providers.base import KEY_VARIABLES
from app.providers.custom_provider import CustomProvider
from app.providers.langchain_provider import LangChainProvider
from app.providers.llamaindex_provider import LlamaIndexProvider
from app.schemas.invoice import ExtractedInvoice
from tests.builders import copy_of


def settings(**values) -> Settings:
    base = {"model_api_key": "", "openai_api_key": "", "model_factory": ""}
    return Settings(_env_file=None, **{**base, **values})


def test_openai_with_a_key_builds_a_chat_model_without_network():
    model = build_chat_model(settings(model_provider="openai", openai_api_key="sk-test"))
    assert isinstance(model, BaseChatModel)


def test_model_api_key_works_for_any_provider():
    model = build_chat_model(settings(model_provider="openai", model_api_key="sk-test"))
    assert isinstance(model, BaseChatModel)


def test_openai_without_a_key_names_the_variable(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(AppError) as error:
        build_chat_model(settings(model_provider="openai"))
    assert error.value.code == "PROVIDER_KEY_MISSING" and error.value.status_code == 400
    assert "OPENAI_API_KEY" in error.value.message


def test_other_provider_without_a_key_names_its_variable(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(AppError) as error:
        build_chat_model(settings(model_provider="anthropic"))
    assert error.value.code == "PROVIDER_KEY_MISSING"
    assert "ANTHROPIC_API_KEY" in error.value.message


def test_missing_provider_package_names_the_extra(monkeypatch):
    def not_installed(*args, **kwargs):
        raise ImportError("No module named langchain_anthropic")

    monkeypatch.setattr(langchain_provider, "init_chat_model", not_installed)
    with pytest.raises(AppError) as error:
        build_chat_model(settings(model_provider="anthropic", model_api_key="k"))
    assert error.value.code == "PROVIDER_PACKAGE_MISSING"
    assert "uv sync --extra anthropic" in error.value.message


def test_unknown_provider_is_a_clear_error():
    with pytest.raises(AppError) as error:
        build_chat_model(settings(model_provider="nope", model_api_key="k"))
    assert error.value.code == "PROVIDER_UNKNOWN"


def test_the_key_is_not_in_the_settings_repr():
    assert "sk-secret" not in repr(settings(openai_api_key="sk-secret", model_api_key="sk-secret"))


def test_factory_returns_a_langchain_model():
    model = build_chat_model(
        settings(model_provider="custom", model_factory="tests.factory_models:build_fake")
    )
    assert isinstance(model, BaseChatModel)


@pytest.mark.parametrize(
    "path",
    [
        "nonexistent_module:build",
        "tests.factory_models:missing",
        "tests.factory_models:build_not_a_model",
        "nocolon",
    ],
)
def test_bad_factory_is_a_clear_error(path):
    with pytest.raises(AppError) as error:
        build_chat_model(settings(model_provider="custom", model_factory=path))
    assert error.value.code == "MODEL_FACTORY_INVALID"


# The registry: MODEL_PROVIDER picks a provider family.
@pytest.mark.parametrize(
    "name, family",
    [
        ("openai", LangChainProvider),
        ("langchain:anthropic", LangChainProvider),
        ("llamaindex:openai", LlamaIndexProvider),
        ("custom", CustomProvider),
    ],
)
def test_model_provider_picks_the_family(name, family):
    assert isinstance(get_provider(name), family)


def test_langchain_prefix_is_the_same_as_a_bare_name():
    model = build_chat_model(settings(model_provider="langchain:openai", model_api_key="sk-test"))
    assert isinstance(model, BaseChatModel)


def test_custom_without_a_factory_is_a_clear_error():
    with pytest.raises(AppError) as error:
        build_chat_model(settings(model_provider="custom"))
    assert error.value.code == "MODEL_FACTORY_INVALID" and "MODEL_FACTORY" in error.value.message


# LlamaIndex as a provider needs the optional extra: uv sync --extra llamaindex
def test_llamaindex_openai_builds_without_network():
    from app.providers.llamaindex_provider import LlamaIndexChatModel

    pytest.importorskip("llama_index.llms.openai")
    model = build_chat_model(
        settings(model_provider="llamaindex:openai", model_name="gpt-4o", model_api_key="sk-test")
    )
    assert isinstance(model, LlamaIndexChatModel)


def test_llamaindex_openai_without_a_key_names_the_variable(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(AppError) as error:
        build_chat_model(settings(model_provider="llamaindex:openai"))
    assert error.value.code == "PROVIDER_KEY_MISSING" and "OPENAI_API_KEY" in error.value.message


def test_unknown_llamaindex_choice_lists_the_supported_ones():
    with pytest.raises(AppError) as error:
        build_chat_model(settings(model_provider="llamaindex:nope", model_api_key="k"))
    assert error.value.code == "PROVIDER_UNKNOWN" and "llamaindex:openai" in error.value.message


def test_llamaindex_package_missing_names_the_extra(monkeypatch):
    import importlib

    def missing(name, *args, **kwargs):
        raise ImportError(name)

    monkeypatch.setattr(importlib, "import_module", missing)
    with pytest.raises(AppError) as error:
        build_chat_model(settings(model_provider="llamaindex:openai", model_api_key="k"))
    assert error.value.code == "PROVIDER_PACKAGE_MISSING"
    assert "uv sync --extra llamaindex" in error.value.message


async def test_a_llamaindex_model_gives_structured_output(fake_openai):
    pytest.importorskip("llama_index.llms.openai")
    fake_openai.content = copy_of("clean").model_dump_json()
    model = build_chat_model(settings(model_provider="llamaindex:openai", model_api_key="sk-test"))
    text = "Total: {100} and {{more}}"
    reply = await model.with_structured_output(ExtractedInvoice).ainvoke([HumanMessage(text)])
    assert reply == copy_of("clean")
    assert fake_openai.requests[-1]["messages"][-1]["content"] == text


def test_a_factory_may_return_a_llamaindex_llm():
    pytest.importorskip("llama_index.llms.openai")
    from app.providers.llamaindex_provider import LlamaIndexChatModel

    model = build_chat_model(
        settings(model_provider="custom", model_factory="tests.factory_models:build_llamaindex")
    )
    assert isinstance(model, LlamaIndexChatModel)


@pytest.mark.parametrize(
    "provider, model_name",
    [
        ("openai", "gpt-6-luna"),
        ("anthropic", "claude-haiku-4-5"),
        ("google_genai", "gemini-3.5-flash-lite"),
        ("groq", "llama-3.3-70b-versatile"),
    ],
)
def test_the_providers_own_key_variable_works_from_the_env_file(
    monkeypatch, tmp_path, provider, model_name
):
    """A .env file fills the settings, not the process environment."""
    variable = KEY_VARIABLES[provider]
    monkeypatch.delenv(variable, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(f"MODEL_PROVIDER={provider}\n{variable}=not-a-real-key\n")
    loaded = Settings(_env_file=env_file, model_name=model_name)
    assert isinstance(build_chat_model(loaded), BaseChatModel)
