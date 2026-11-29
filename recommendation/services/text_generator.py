"""What the chatbot needs from an AI provider; GeminiClient is the real one, tests use fakes."""

from abc import ABC, abstractmethod
from collections.abc import Callable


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
        tool_declarations: list,
        tool_handler: Callable[[str, dict], object],
        before_request: Callable[[], bool],
        max_iterations: int = 4,
    ) -> tuple[str | None, list]:
        """Chat with tool calling and return (reply text or None, raw tool results).

        ``tool_handler(name, arguments)`` runs a tool the model asked for, and
        ``before_request()`` must return True before each provider call (usage budget).
        """
