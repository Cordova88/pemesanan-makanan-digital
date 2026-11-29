from django.http import HttpRequest, HttpResponse
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET
from .models import MenuItem
from .payloads import CustomerMenu


@require_GET
def customer_menu(request: HttpRequest) -> HttpResponse:
    items = (
        MenuItem.objects.orderable()
        .select_related("category")
        .prefetch_related("variant_groups__options", "allowed_addons", "tags")
    )

    return JsonResponse(CustomerMenu(items).as_payload())


def storefront(request: HttpRequest) -> HttpResponse:
    """Customer-facing shell; live menu and cart data are loaded from server APIs."""

    return render(request, "menu/storefront.html")
