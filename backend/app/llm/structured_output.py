"""Getting typed, validated objects out of a language model.

Two layers of protection against unreliable small models:
1. Ollama is given the JSON schema, which makes it produce JSON of the right shape.
2. The reply is still parsed and validated here; if it is wrong we show the model what was
   wrong and ask once more (a "repair" retry) before giving up with a clear error.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Sequence

from pydantic import BaseModel, ValidationError

from app.exceptions import LlmOutputError
from app.llm.output_parser import OutputParseError, extract_json
from app.llm.prompts import REPAIR_PROMPT
from app.llm.types import ChatMessage, ChatOptions, ChatResult

logger = logging.getLogger(__name__)

# Any async function shaped like `chat(messages, options=..., format=...) -> ChatResult`.
ChatFn = Callable[..., Awaitable[ChatResult]]


def parse_model[T: BaseModel](text: str, model_cls: type[T]) -> T:
    """Parse and validate a reply. Raises OutputParseError with a short, model-readable reason."""
    data = extract_json(text, expect=dict)
    try:
        return model_cls.model_validate(data)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in error['loc']) or 'reply'}: {error['msg']}"
            for error in exc.errors()
        )
        raise OutputParseError(problems[:300]) from exc


async def generate_structured[T: BaseModel](
    chat: ChatFn,
    messages: Sequence[ChatMessage],
    model_cls: type[T],
    *,
    max_repairs: int = 1,
) -> T:
    """Ask the model for an instance of `model_cls`, repairing a bad answer up to `max_repairs` times."""
    options = ChatOptions(temperature=0.0)  # we want the most likely answer, not a creative one
    schema = model_cls.model_json_schema()
    conversation = list(messages)
    problem = ""
    for attempt in range(max_repairs + 1):
        result = await chat(conversation, options=options, format=schema)
        try:
            return parse_model(result.content, model_cls)
        except OutputParseError as exc:
            problem = str(exc)
            logger.warning("Structured output attempt %d failed: %s", attempt + 1, problem)
            conversation = [
                *messages,
                ChatMessage("assistant", result.content),
                ChatMessage("user", REPAIR_PROMPT.format(error=problem)),
            ]
    raise LlmOutputError(f"The model did not return valid structured output ({problem}).")
