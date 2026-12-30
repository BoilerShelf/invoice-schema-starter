"""A model that answers with what the test gives it. It never touches the network."""

from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatResult
from langchain_core.runnables import Runnable, RunnableLambda


class FakeModel(BaseChatModel):
    """`reply` is returned by the structured call, or raised if it is an exception."""

    reply: Any = None
    seen: list[BaseMessage] = []

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(self, *args: Any, **kwargs: Any) -> ChatResult:
        raise NotImplementedError("This model gives structured output only.")

    def with_structured_output(self, schema: Any, **kwargs: Any) -> Runnable:
        async def answer(messages: list[BaseMessage]) -> Any:
            self.seen = messages
            if isinstance(self.reply, Exception):
                raise self.reply
            return self.reply

        return RunnableLambda(answer)
