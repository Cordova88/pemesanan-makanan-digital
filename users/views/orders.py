"""Order history, order detail and the audit log."""

from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from orders.models import AuditLog, Order

from .common import choice_or_blank, cms_required, filter_by_period

PAGE_SIZE = 25


@cms_required
def orders(request: HttpRequest) -> HttpResponse:
    records = Order.objects.select_related('table').order_by('-created_at', '-pk')
    status_choices = list(Order._meta.get_field('status').choices)
    type_choices = list(Order._meta.get_field('order_type').choices)

    q = request.GET.get('q', '').strip()
    status = choice_or_blank(request.GET.get('status', ''), status_choices)
    order_type = choice_or_blank(request.GET.get('type', ''), type_choices)

    if q:
        records = records.filter(
            Q(public_id__icontains=q)
            | Q(customer_name__icontains=q)
            | Q(table__number__icontains=q)
        )

    if status:
        records = records.filter(status=status)

    if order_type:
        records = records.filter(order_type=order_type)

    records, period = filter_by_period(records, request.GET.get('period', ''))

    paginator = Paginator(records, PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get('page'))
    params = {
        key: value
        for key, value in {'q': q, 'status': status, 'type': order_type, 'period': period}.items()
        if value
    }

    return render(
        request,
        'users/orders.html',
        {
            'orders': page_obj,
            'page_obj': page_obj,
            'total': paginator.count,
            'q': q,
            'status': status,
            'order_type': order_type,
            'period': period,
            'status_choices': status_choices,
            'type_choices': type_choices,
            'querystring': urlencode(params),
            'filtered': bool(params),
        },
    )


@cms_required
def order_detail(request: HttpRequest, public_id: str) -> HttpResponse:
    order = get_object_or_404(
        Order.objects.select_related(
            'table', 'payment', 'processed_by_cashier', 'cancelled_by_cashier', 'refunded_by'
        ).prefetch_related('items__variants', 'items__addons'),
        public_id=public_id.upper(),
    )
    audit_logs = order.audit_logs.select_related('actor').order_by('-created_at')[:20]

    return render(
        request,
        'users/order_detail.html',
        {
            'order': order,
            'audit_logs': audit_logs,
        },
    )


@cms_required
def audit_log(request: HttpRequest) -> HttpResponse:
    records = AuditLog.objects.select_related('order', 'actor').order_by('-created_at', '-pk')
    action_choices = list(AuditLog.Action.choices)

    q = request.GET.get('q', '').strip()
    action = choice_or_blank(request.GET.get('action', ''), action_choices)

    if q:
        records = records.filter(
            Q(order__public_id__icontains=q)
            | Q(order__customer_name__icontains=q)
            | Q(actor__username__icontains=q)
        )

    if action:
        records = records.filter(action=action)

    records, period = filter_by_period(records, request.GET.get('period', ''))

    paginator = Paginator(records, PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get('page'))
    params = {
        key: value for key, value in {'q': q, 'action': action, 'period': period}.items() if value
    }

    return render(
        request,
        'users/audit_log.html',
        {
            'logs': page_obj,
            'page_obj': page_obj,
            'total': paginator.count,
            'q': q,
            'action': action,
            'period': period,
            'action_choices': action_choices,
            'querystring': urlencode(params),
            'filtered': bool(params),
        },
    )
