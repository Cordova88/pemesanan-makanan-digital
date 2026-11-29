"""CMS landing page with today's numbers."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from menu.models import Category, MenuItem
from orders.models import Order

from .common import cms_required


@cms_required
def dashboard(request: HttpRequest) -> HttpResponse:
    return render(
        request,
        'users/dashboard.html',
        {
            'active_menu_items': MenuItem.objects.filter(is_active=True, is_available=True).count(),
            'categories_count': Category.objects.count(),
            'pending_orders': Order.objects.filter(status=Order.Status.PENDING).count(),
            'today_orders': Order.objects.filter(created_at__date=timezone.localdate()).count(),
            'low_stock': MenuItem.objects.filter(
                stock_estimate__isnull=False, stock_estimate__lte=5, is_active=True
            ).order_by('stock_estimate', 'name'),
            'recent_orders': Order.objects.select_related('table').order_by('-created_at')[:8],
        },
    )
