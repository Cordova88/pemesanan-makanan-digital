"""Staff CMS views, one module per area. users/urls.py imports them all from here."""

from .accounts import account_edit, accounts
from .auth import staff_login, staff_logout
from .catalog import (
    addon_edit,
    addons,
    categories,
    category_edit,
    menu_item_edit,
    menu_items,
    tag_delete,
    tag_edit,
    tags,
    variant_group_edit,
    variant_option_edit,
    variants,
)
from .dashboard import dashboard
from .orders import audit_log, order_detail, orders
from .tables import table_edit, table_qr, table_qr_download, tables
