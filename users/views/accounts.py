"""Staff account management (superusers only)."""

from django.contrib import messages
from django.contrib.auth.models import User
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from ..forms import AccountForm
from .common import accounts_required


def _account_role(user: User) -> tuple[str, str]:
    """(key, label) for the role badge on the accounts list."""
    if user.is_superuser:
        return 'superuser', 'Superuser'

    if user.is_staff:
        return 'admin', 'Administrator'

    if any(group.name == 'Cashier' for group in user.groups.all()):
        return 'cashier', 'Kasir'

    return 'none', 'Tanpa akses staf'


@accounts_required
@require_http_methods(['GET', 'POST'])
def accounts(request: HttpRequest) -> HttpResponse:
    records = list(User.objects.prefetch_related('groups').order_by('username'))

    for record in records:
        record.role_key, record.role_label = _account_role(record)

    form = AccountForm(request.POST or None, actor=request.user)

    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Akun berhasil dibuat.')

        return redirect('staff:accounts')

    return render(request, 'users/accounts.html', {'form': form, 'accounts': records})


@accounts_required
@require_http_methods(['GET', 'POST'])
def account_edit(request: HttpRequest, pk: int) -> HttpResponse:
    account = get_object_or_404(User, pk=pk)
    form = AccountForm(request.POST or None, instance=account, actor=request.user)

    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Akun berhasil diperbarui.')

        return redirect('staff:accounts')

    return render(
        request,
        'users/form.html',
        {
            'form': form,
            'title': 'Edit Akun %s' % account.username,
            'cancel_url': reverse('staff:accounts'),
        },
    )
