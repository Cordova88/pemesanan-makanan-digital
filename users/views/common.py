"""Pieces shared by the staff CMS views: access decorators, form saving and list filters."""

from datetime import timedelta
from typing import TypeVar

from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.db.models import Model, QuerySet
from django.forms import ModelForm
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from ..access import StaffAccess

ModelT = TypeVar("ModelT", bound=Model)

cms_required = user_passes_test(
    lambda user: StaffAccess(user).can_manage_catalog, login_url='staff:login'
)
accounts_required = user_passes_test(
    lambda user: StaffAccess(user).can_manage_accounts, login_url='staff:login'
)


def save_form(
    request: HttpRequest,
    form_class: type[ModelForm],
    instance: Model | None,
    template: str,
    title: str,
    success_url: str,
    **context: object,
) -> HttpResponse:
    """Show a create/edit form; on a valid POST save it and go back to the list."""
    form = form_class(request.POST or None, request.FILES or None, instance=instance)

    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Data berhasil disimpan.')

        return redirect(success_url)

    return render(request, template, {'form': form, 'title': title, **context})


def filter_by_period(records: QuerySet[ModelT], period: str) -> tuple[QuerySet[ModelT], str]:
    """Keep rows created today ('today') or in the last 7 days ('7'); anything else means all time.

    Returns the filtered rows and the period actually applied ('' when ignored).
    """
    if period == 'today':
        return records.filter(created_at__date=timezone.localdate()), period

    if period == '7':
        return records.filter(created_at__gte=timezone.now() - timedelta(days=7)), period

    return records, ''


def choice_or_blank(value: str, choices: list[tuple[str, str]]) -> str:
    """Return value if it is one of the field's choices, else '' (filter not applied)."""
    return value if value in {choice for choice, _ in choices} else ''
