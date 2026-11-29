"""JSON shapes for the customer menu API (/api/menu/) and the class that builds them."""

from collections.abc import Iterable
from decimal import Decimal
from typing import TypedDict

from .models import AddOn, MenuItem, VariantGroup, VariantOption


class VariantOptionPayload(TypedDict):
    id: int
    name: str
    price_adjustment: str


class VariantGroupPayload(TypedDict):
    id: int
    name: str
    required: bool
    options: list[VariantOptionPayload]


class AddOnPayload(TypedDict):
    id: int
    name: str
    price: str


class MenuItemPayload(TypedDict):
    id: int
    name: str
    description: str
    price: str
    category: str
    image_url: str
    detail_image_url: str
    tags: list[str]
    variants: list[VariantGroupPayload]
    addons: list[AddOnPayload]


class CustomerMenuPayload(TypedDict):
    items: list[MenuItemPayload]


def money(value: Decimal) -> str:
    """Prices travel as strings with two decimals so the browser never sees float rounding."""
    return format(value, ".2f")


class CustomerMenu:
    """Turns the orderable catalog into the JSON the storefront loads."""

    TAG_LIMIT = 3

    def __init__(self, items: Iterable[MenuItem]) -> None:
        self._items = items

    def as_payload(self) -> CustomerMenuPayload:
        return {"items": [self._item(item) for item in self._items]}

    def _item(self, item: MenuItem) -> MenuItemPayload:
        return {
            "id": item.id,
            "name": item.name,
            "description": item.description,
            "price": money(item.price),
            "category": item.category.name,
            "image_url": item.image_url,
            "detail_image_url": item.detail_image_url,
            "tags": [tag.label for tag in item.tags.all()[: self.TAG_LIMIT]],
            "variants": self.variants_of(item),
            "addons": self.addons_of(item),
        }

    @classmethod
    def variants_of(cls, item: MenuItem) -> list[VariantGroupPayload]:
        """Active option groups of an item; also used by the chatbot's recommendations."""
        return [cls._variant_group(group) for group in item.variant_groups.filter(is_active=True)]

    @classmethod
    def addons_of(cls, item: MenuItem) -> list[AddOnPayload]:
        return [cls._addon(addon) for addon in item.allowed_addons.orderable()]

    @staticmethod
    def _variant_group(group: VariantGroup) -> VariantGroupPayload:
        return {
            "id": group.id,
            "name": group.name,
            "required": group.is_required,
            "options": [CustomerMenu._variant_option(option) for option in group.options.filter(is_active=True)],
        }

    @staticmethod
    def _variant_option(option: VariantOption) -> VariantOptionPayload:
        return {"id": option.id, "name": option.name, "price_adjustment": money(option.price_adjustment)}

    @staticmethod
    def _addon(addon: AddOn) -> AddOnPayload:
        return {"id": addon.id, "name": addon.name, "price": money(addon.price)}
