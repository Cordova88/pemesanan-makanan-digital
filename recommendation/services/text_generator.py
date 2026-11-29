"""What the chatbot needs from an AI provider; GeminiClient is the real one, tests use fakes."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from typing import Any, TypedDict

# JSON a catalog tool sends back to the AI (shape differs per tool).
ToolResult = dict[str, Any]
# Runs the tool the AI asked for: (tool name, arguments) -> result.
ToolHandler = Callable[[str, dict[str, object]], ToolResult]


class ToolCall(TypedDict):
    """One tool call made during converse(), recorded for the caller."""

    name: str
    arguments: dict[str, object]
    result: ToolResult


class TextGenerator(ABC):
    @property
    @abstractmethod
    def available(self) -> bool:
        """True when the provider is configured and switched on."""

    @abstractmethod
    def generate(self, prompt: str) -> str | None:
        """Return response text, or None when generation is unavailable/failed.

        Provider adapters handle their own provider/network failures. Consumers
        remain responsible for parsing and validating the returned text.
        """

    @abstractmethod
    def converse(
        self,
        message: str,
        system_instruction: str,
        tool_declarations: Sequence[object],
        tool_handler: ToolHandler,
        before_request: Callable[[], bool],
        max_iterations: int = 4,
    ) -> tuple[str | None, list[ToolCall]]:
        """Chat with tool calling and return (reply text or None, the tool calls made).

        ``tool_declarations`` are provider-specific declaration objects. ``tool_handler``
        runs a tool the model asked for, and ``before_request()`` must return True before
        each provider call (usage budget).
        """
