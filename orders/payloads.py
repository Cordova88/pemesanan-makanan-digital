"""Order API shapes: creation inputs (shared with cart checkout) and the order JSON sent back."""

from typing import NotRequired, TypedDict


class OrderItemInput(TypedDict):
    menu_item_id: int
    quantity: int | str
    variant_ids: NotRequired[list[int]]
    addon_ids: NotRequired[list[int]]


class OrderInput(TypedDict, total=False):
    customer_name: str
    phone: str
    order_type: str
    table_token: str
    note: str
    items: list[OrderItemInput]


class OrderChoicePayload(TypedDict):
    name: str


class OrderLinePayload(TypedDict):
    id: int
    name: str
    menu_item_id: int | None
    image_url: str
    quantity: int
    unit_price: str
    line_total: str
    variants: list[OrderChoicePayload]
    addons: list[OrderChoicePayload]


class PaymentPayload(TypedDict):
    method: str
    amount: str
    paid_at: str
    external_reference: str


class TablePayload(TypedDict):
    number: str
    token: str


class OrderPayload(TypedDict):
    public_id: str
    status: str
    is_paid: bool
    total: str
    expires_at: str
    qr_reference: str
    pay_qr_url: str
    payment: PaymentPayload | None
    note: str
    order_type: str
    table: TablePayload | None
    items: list[OrderLinePayload]
