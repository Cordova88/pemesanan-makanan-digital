"""Shared contract for chatbot state objects that live in the session as plain dicts."""

from abc import ABC, abstractmethod
from typing import Generic, Self, TypeVar

# The TypedDict a class saves itself as, e.g. BudgetPayload for BudgetConstraint.
PayloadT = TypeVar("PayloadT")


class SessionSerializable(ABC, Generic[PayloadT]):
    """Saved to the session as a JSON-safe dict and rebuilt from that dict.

    Subclasses name their payload type: ``class BudgetConstraint(SessionSerializable[BudgetPayload])``.
    """

    __slots__ = ()  # subclasses that use __slots__ keep instances without a __dict__

    @abstractmethod
    def to_dict(self) -> PayloadT:
        """Return a JSON-safe dict that from_dict() can turn back into an equal object."""

    @classmethod
    @abstractmethod
    def from_dict(cls, data: PayloadT) -> Self:
        """Rebuild the object from to_dict() output; raise ValueError on bad stored data."""
