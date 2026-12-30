"""Model factories used by the tests. MODEL_FACTORY points here as tests.factory_models:<name>."""

from langchain_core.language_models.fake_chat_models import FakeListChatModel


def build_fake() -> FakeListChatModel:
    return FakeListChatModel(responses=["ok"])


def build_not_a_model() -> object:
    return object()


def build_llamaindex() -> object:
    from llama_index.llms.openai import OpenAI

    return OpenAI(model="gpt-4o-mini", api_key="sk-test")
