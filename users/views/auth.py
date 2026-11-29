"""Staff sign-in and sign-out."""

from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from ..access import StaffAccess


@require_http_methods(['GET', 'POST'])
def staff_login(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect(StaffAccess(request.user).home_route)

    form = AuthenticationForm(request, data=request.POST or None)

    if request.method == 'POST' and form.is_valid():
        user = form.get_user()
        access = StaffAccess(user)

        if not (user.is_staff or access.is_cashier):
            form.add_error(None, 'Akun ini tidak memiliki akses staf.')
        else:
            login(request, user)
            nxt = request.GET.get('next', '')

            if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
                return redirect(nxt)

            return redirect(access.home_route)

    return render(request, 'users/login.html', {'form': form})


@login_required
@require_POST
def staff_logout(request: HttpRequest) -> HttpResponse:
    logout(request)

    return redirect('staff:login')
