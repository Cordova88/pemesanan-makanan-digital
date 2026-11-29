"""Catalog tools the AI may call. Each tool validates its own arguments and answers from the database."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Collection, Hashable
import logging
from typing import Any, ClassVar, TypedDict, TypeVar

from django.contrib.sessions.backends.base import SessionBase
from google.genai import types

from menu.models import Category, MenuItem
from recommendation.services.language import normalize_text
from recommendation.services.recommendation import (
    RecommendationMatch,
    RecommendationService,
    SearchConstraints,
)
from recommendation.services.tag_extractor import Preferences, TagExtractor
from recommendation.services.text_generator import ToolResult

logger = logging.getLogger(__name__)

# Conversation state shared with the AI prompt; free-form JSON by design.
Context = dict[str, Any]
T = TypeVar("T")


def _error(message: str) -> ToolResult:
    return {"ok": False, "error": message}


def unique_list(
    value: object,
    *,
    limit: int,
    is_valid: Callable[[object], bool],
    key: Callable[[T], Hashable] = lambda item: item,
) -> list[T] | None:
    """``value`` if it is a list of at most ``limit`` valid items with no duplicates, else None.

    Duplicates are compared by ``key`` (e.g. normalised text), which only runs on valid items.
    """
    if not isinstance(value, list) or len(value) > limit or not all(is_valid(item) for item in value):
        return None
    if len({key(item) for item in value}) != len(value):
        return None
    return value


def is_positive_id(value: object) -> bool:
    return type(value) is int and value > 0  # bool is rejected on purpose


def is_text(value: object) -> bool:
    return isinstance(value, str) and bool(normalize_text(value))


class ItemFacts(TypedDict):
    id: int
    name: str
    category: str
    price: str
    available: bool
    description: str
    tags: list[str]


def item_facts(item: MenuItem) -> ItemFacts:
    """What the AI may say about an item; prices stay strings so nothing is rounded."""
    return {
        "id": item.pk,
        "name": item.name,
        "category": item.category.name,
        "price": format(item.price, ".2f"),
        "available": item.is_orderable,
        "description": item.description[:500],
        "tags": sorted(tag.name for tag in item.tags.all()),
    }


class CatalogTool(ABC):
    """One function the AI may call. GeminiAssistant finds tools by ``name``."""

    name: ClassVar[str]
    declaration: ClassVar[types.FunctionDeclaration]

    @abstractmethod
    def run(self, arguments: object, context: Context) -> ToolResult:
        """Validate the AI's arguments and answer; return {"ok": False, "error": ...} on bad input."""


class MenuDetailsTool(CatalogTool):
    name = "get_menu_details"
    declaration = types.FunctionDeclaration(
        name=name,
        description="Retrieve facts about actual menu items by their database IDs.",
        parameters_json_schema={
            "type": "object",
            "properties": {
                "item_ids": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "maxItems": 5,
                }
            },
            "required": ["item_ids"],
        },
    )

    def run(self, arguments: object, context: Context) -> ToolResult:
        item_ids: list[int] | None = unique_list(
            arguments.get("item_ids") if isinstance(arguments, dict) else None,
            limit=5,
            is_valid=is_positive_id,
        )
        if item_ids is None:
            return _error("Invalid menu item IDs.")
        items = MenuItem.objects.filter(pk__in=item_ids).select_related("category").prefetch_related("tags")
        by_id = {item.pk: item_facts(item) for item in items}
        return {
            "ok": True,
            "items": [by_id[item_id] for item_id in item_ids if item_id in by_id],
        }


class SearchMenuTool(CatalogTool):
    name = "search_menu"
    declaration = types.FunctionDeclaration(
        name=name,
        description=(
            "Search active and available menu items using validated tags, "
            "category, budget, and the current conversation context."
        ),
        parameters_json_schema={
            "type": "object",
            "properties": {
                "required_tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Tags to require, e.g. 'sweet' (or 'manis'), 'spicy' (or 'pedas'), "
                        "'drink' (or 'minuman'), 'chicken' (or 'ayam'), 'rice' (or 'nasi'), "
                        "'crispy' (or 'renyah'). Do NOT include budget words like 'hemat' or 'murah' here."
                    ),
                    "maxItems": 8,
                },
                "excluded_tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "maxItems": 8,
                },
                "excluded_item_ids": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "maxItems": 8,
                },
                "excluded_item_names": {
                    "type": "array",
                    "items": {"type": "string"},
                    "maxItems": 8,
                },
                "category": {
                    "type": ["string", "null"],
                    "description": "Category name: 'Makanan' or 'Minuman'. Use null if not specified.",
                },
                "max_price": {"type": ["integer", "null"]},
                "exclude_shown": {"type": "boolean"},
            },
            "required": [
                "required_tags",
                "excluded_tags",
                "excluded_item_ids",
                "excluded_item_names",
                "category",
                "max_price",
                "exclude_shown",
            ],
        },
    )

    AFFORDABLE_TERMS = frozenset({
        "hemat",
        "murah",
        "affordable",
        "terjangkau",
        "ekonomis",
        "ramah di kantong",
        "ramah dikantong",
        "pas di kantong",
        "pas dikantong",
        "pas di dompet",
    })
    # Mood/situation tags the AI tends to add; they rarely match the catalog, so they never filter.
    SOFT_TAGS = frozenset({
        "quick_meal", "filling", "light", "satisfying", "comfort_food",
        "late_night", "breakfast", "lunch", "dinner", "sharing", "solo",
        "hot", "warm", "warming", "mild",
    })
    RESULT_LIMIT = 3
    EXCLUDED_IDS_SESSION_KEY = "recommendation_excluded_item_ids"

    def __init__(
        self,
        recommender: RecommendationService,
        tag_extractor: TagExtractor,
        session: SessionBase | None = None,
    ) -> None:
        self.recommender = recommender
        self.tag_extractor = tag_extractor
        self.session = session

    def run(self, arguments: object, context: Context) -> ToolResult:
        if not isinstance(arguments, dict):
            return _error("Tool arguments must be an object.")
        allowed_tags = self.tag_extractor.get_allowed_tags()
        validated_required = self._validated_tags(arguments.get("required_tags"), allowed_tags)
        if validated_required is None:
            return _error("Invalid catalog tags.")
        required, tag_prefer_affordable = validated_required
        excluded, legacy_excluded_names = self._validated_exclusions(
            arguments.get("excluded_tags", []),
            allowed_tags,
        )
        explicit_ids = self._validated_item_ids(arguments.get("excluded_item_ids", []))
        explicit_names = self._validated_item_names(arguments.get("excluded_item_names", []))

        category = arguments.get("category")
        if category is not None:
            category = self._resolve_category(category, allowed_tags, required)
            if category is _INVALID:
                return _error("Invalid category.")
            if category is _UNKNOWN:
                return _error("Category is not in the catalog.")
        max_price = arguments.get("max_price")
        if max_price is not None and (
            type(max_price) is not int or max_price <= 0 or max_price > 1_000_000
        ):
            return _error("Invalid maximum price.")
        if excluded is None or explicit_ids is None:
            return _error("Invalid catalog tags.")
        required = [tag for tag in required if tag not in self.SOFT_TAGS] or required

        resolved_ids = (
            None if explicit_names is None
            else self._resolve_excluded_item_names(list(explicit_names) + legacy_excluded_names)
        )
        if resolved_ids is None:
            return _error("Invalid excluded menu names.")
        persisted_ids = set(context.get("excluded_item_ids", [])) | set(explicit_ids) | resolved_ids
        context["excluded_item_ids"] = sorted(persisted_ids)
        self._persist_excluded_item_ids(persisted_ids)

        current = Preferences.from_dict(context.get("preferences", {}))
        if tag_prefer_affordable:
            current.prefer_affordable = True
            context["prefer_affordable"] = True
        if category is None and "drink" not in required and "drink" not in current.tags:
            category = "Makanan"  # default to food unless the customer is asking for a drink
        shown_ids = context.get("shown_ids", []) if arguments.get("exclude_shown") is True else []
        exclude_ids = set(shown_ids) | persisted_ids

        required, constraints, matches, relaxed_dropped_tag = self._rank_with_relaxation(
            current, required, excluded, category, max_price, exclude_ids
        )
        context["last_tool_constraints"] = constraints.to_dict()
        context["last_tool_matches"] = matches
        logger.info(
            "Gemini search_menu completed (tags=%s, category=%s, max_price=%s, "
            "status=%s, item_ids=%s)",
            sorted(required),
            category,
            max_price,
            "matches" if matches else "no_matches",
            [match.item.id for match in matches],
        )
        return {
            "ok": True,
            "search_status": "matches" if matches else "no_matches",
            "relaxed_dropped_tag": relaxed_dropped_tag,
            "catalog_statement": (
                "These are the only matching items returned for these filters."
                if matches
                else "No items matched these filters; this does not prove the catalog is empty."
            ),
            "items": [item_facts(match.item) for match in matches],
            "excluded_item_ids": sorted(persisted_ids),
            "constraints": constraints.to_dict(),
        }

    @staticmethod
    def _resolve_category(category: object, allowed_tags: Collection[str], required: list[str]) -> object:
        """Map the AI's category word to an active category name.

        Returns the name (or None: search every category), _UNKNOWN when the word matches no
        category, or _INVALID for malformed input. Dessert/snack requests may add a
        'sweet'/'snack' tag to ``required``.
        """
        if not isinstance(category, str) or len(category) > 100:
            return _INVALID
        cat_norm = normalize_text(category)
        active_cats = {
            name.casefold(): name
            for name in Category.objects.filter(is_active=True).values_list("name", flat=True)
        }
        if category.casefold() in active_cats:
            return active_cats[category.casefold()]
        if cat_norm in ("drink", "beverage", "minum", "minuman") and "minuman" in active_cats:
            return active_cats["minuman"]
        if cat_norm in ("food", "makan", "makanan") and "makanan" in active_cats:
            return active_cats["makanan"]
        if cat_norm in ("dessert", "hidangan penutup", "pencuci mulut"):
            if "sweet" in allowed_tags and "sweet" not in required:
                required.append("sweet")
            return active_cats.get("makanan", next(iter(active_cats.values()), None))
        if cat_norm in ("snack", "camilan", "cemilan"):
            if "camilan" in active_cats:
                return active_cats["camilan"]
            if "snack" in allowed_tags and "snack" not in required:
                required.append("snack")
            return active_cats.get("makanan", None)
        return _UNKNOWN

    def _rank_with_relaxation(
        self,
        preferences: Preferences,
        required: list[str],
        excluded: list[str],
        category: str | None,
        max_price: int | None,
        exclude_ids: set[int],
    ) -> tuple[list[str], SearchConstraints, list[RecommendationMatch], str | None]:
        """Rank with all tags; if nothing matches, retry dropping one tag at a time.

        Returns (tags used, constraints used, matches, dropped tag or None).
        """
        def search(tags: list[str]) -> tuple[SearchConstraints, list[RecommendationMatch]]:
            constraints = SearchConstraints(
                required_tags=frozenset(tags),
                excluded_tags=frozenset(excluded),
                category=category,
                max_price=max_price,
                moods=frozenset(preferences.moods),
            )
            matches = self.recommender.rank(
                preferences, limit=self.RESULT_LIMIT, exclude_ids=exclude_ids, constraints=constraints
            )
            return constraints, matches

        constraints, matches = search(required)
        if not matches and len(required) > 1:
            for dropped_tag in required:
                relaxed_required = [tag for tag in required if tag != dropped_tag]
                relaxed_constraints, relaxed_matches = search(relaxed_required)
                if relaxed_matches:
                    return relaxed_required, relaxed_constraints, relaxed_matches, dropped_tag
        return required, constraints, matches, None

    def _get_tag_alias_map(self, allowed: Collection[str]) -> dict[str, str]:
        alias_map = {}
        for canonical in allowed:
            alias_map[canonical.casefold()] = canonical
            alias_map[normalize_text(canonical)] = canonical
        for canonical, aliases in self.tag_extractor.aliases.items():
            if canonical in allowed:
                for alias in aliases:
                    alias_map[normalize_text(alias)] = canonical
                    alias_map[alias.casefold()] = canonical
        return alias_map

    def _validated_tags(
        self,
        value: object,
        allowed: Collection[str],
    ) -> tuple[list[str], bool] | None:
        """(canonical tags, whether a budget word like 'hemat' was used), or None if invalid."""
        if not isinstance(value, list) or len(value) > 8:
            return None
        alias_map = self._get_tag_alias_map(allowed)
        resolved: dict[str, None] = {}  # insertion-ordered set: first mention wins
        prefer_affordable = False
        for tag in value:
            if not isinstance(tag, str) or not tag.strip():
                return None
            norm = normalize_text(tag)
            if norm in self.AFFORDABLE_TERMS or tag.strip().casefold() in self.AFFORDABLE_TERMS:
                prefer_affordable = True
                continue
            canonical = alias_map.get(norm) or alias_map.get(tag.strip().casefold())
            if canonical and canonical in allowed:
                resolved[canonical] = None
            elif tag in allowed:
                resolved[tag] = None
            else:
                return None
        return list(resolved), prefer_affordable

    def _validated_exclusions(
        self,
        value: object,
        allowed: Collection[str],
    ) -> tuple[list[str] | None, list[str]]:
        """(excluded tags, leftover words treated as menu names); tags are None if invalid."""
        words: list[str] | None = unique_list(value, limit=8, is_valid=is_text, key=normalize_text)
        if words is None:
            return None, []
        alias_map = self._get_tag_alias_map(allowed)
        tags: dict[str, None] = {}  # insertion-ordered set
        names: list[str] = []
        for item in words:
            norm = normalize_text(item)
            canonical = alias_map.get(norm) or alias_map.get(item.strip().casefold())
            if canonical and canonical in allowed:
                tags[canonical] = None
            elif item in allowed:
                tags[item] = None
            else:
                names.append(item)
        return list(tags), names

    @staticmethod
    def _validated_item_ids(value: object) -> list[int] | None:
        return unique_list(value, limit=8, is_valid=is_positive_id)

    @staticmethod
    def _validated_item_names(value: object) -> list[str] | None:
        return unique_list(
            value,
            limit=8,
            is_valid=lambda name: is_text(name) and len(name) <= 120,
            key=normalize_text,
        )

    @staticmethod
    def _resolve_excluded_item_names(names: Collection[str]) -> set[int] | None:
        """IDs of the named items, or None if any name is not on the (active) menu."""
        normalized = {normalize_text(name) for name in names}
        if not normalized:
            return set()
        items = MenuItem.objects.filter(
            is_active=True,
            category__is_active=True,
        ).only("id", "name")
        resolved = {item.id for item in items if normalize_text(item.name) in normalized}
        known_names = {normalize_text(item.name) for item in items if normalize_text(item.name) in normalized}
        if known_names != normalized:
            return None
        return resolved

    def _persist_excluded_item_ids(self, item_ids: Collection[int]) -> None:
        if self.session is not None:
            self.session[self.EXCLUDED_IDS_SESSION_KEY] = sorted(item_ids)
            self.session.modified = True


# Sentinels returned by SearchMenuTool._resolve_category.
_INVALID = object()  # the AI sent a malformed category value
_UNKNOWN = object()  # a well-formed word that matches no category
