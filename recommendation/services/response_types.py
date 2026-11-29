"""Chatbot shapes: what ChatbotService returns, and the JSON the chat API sends to the browser."""

from typing import NotRequired, TypedDict

from menu.payloads import AddOnPayload, VariantGroupPayload

from .recommendation import RecommendationMatch, SearchConstraintsPayload
from .tag_extractor import PreferencesPayload


class QuickReply(TypedDict):
    label: str
    value: str
    action: NotRequired[str]


class ChatbotResponse(TypedDict):
    message: str
    state: str
    preferences: PreferencesPayload
    recommendations: list[RecommendationMatch]
    quick_replies: list[QuickReply]
    active_search: NotRequired[SearchConstraintsPayload]


class RecommendationCard(TypedDict):
    """One recommended item as a menu card in the chat."""

    id: int
    name: str
    image_url: str
    category: str
    description: str
    price: str
    minimum_payable: str | None
    price_basis: str
    final_price_confirmed: bool
    labels: list[str]
    match_reasons: list[str]
    variants: list[VariantGroupPayload]
    addons: list[AddOnPayload]


class ChatReply(TypedDict):
    """ChatbotResponse as sent to the browser: matches become cards, tags become labels."""

    message: str
    state: str
    preferences: PreferencesPayload
    recommendations: list[RecommendationCard]
    quick_replies: list[QuickReply]
    active_search: NotRequired[SearchConstraintsPayload]
    revision: NotRequired[int]
