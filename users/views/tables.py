"""Restaurant tables and their ordering QR codes."""

from base64 import b64encode
from io import BytesIO

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from orders.models import Table

from ..forms import TableForm
from .common import cms_required, save_form


@cms_required
@require_http_methods(['GET', 'POST'])
def tables(request: HttpRequest) -> HttpResponse:
    records = Table.objects.order_by('number')

    if request.method == 'POST':
        return save_form(
            request,
            TableForm,
            None,
            'users/tables.html',
            'Tambah Meja',
            'staff:tables',
            tables=records,
        )

    return render(request, 'users/tables.html', {'form': TableForm(), 'tables': records})


@cms_required
@require_http_methods(['GET', 'POST'])
def table_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return save_form(
        request,
        TableForm,
        get_object_or_404(Table, pk=pk),
        'users/form.html',
        'Edit Meja',
        'staff:tables',
        cancel_url=reverse('staff:tables'),
    )


def _table_url(request: HttpRequest, table: Table) -> str:
    return request.build_absolute_uri('%s?table=%s' % (reverse('storefront'), table.token))


def _qr_png(data: str) -> bytes:
    try:
        import qrcode
    except ImportError as exc:
        raise RuntimeError(
            'Paket qrcode belum terpasang. Jalankan pip install -r requirements.txt.'
        ) from exc

    image = qrcode.make(data)
    output = BytesIO()
    image.save(output, format='PNG')

    return output.getvalue()


@cms_required
def table_qr(request: HttpRequest, pk: int) -> HttpResponse:
    table = get_object_or_404(Table, pk=pk)

    try:
        qr_data = _qr_png(_table_url(request, table))
    except RuntimeError as exc:
        messages.error(request, str(exc))

        return redirect('staff:tables')

    return render(
        request,
        'users/table_qr.html',
        {
            'table': table,
            'table_url': _table_url(request, table),
            'qr_data': b64encode(qr_data).decode(),
            'local_qr_host': request.get_host().split(':')[0] in {'127.0.0.1', 'localhost'},
        },
    )


@cms_required
def table_qr_download(request: HttpRequest, pk: int) -> HttpResponse:
    table = get_object_or_404(Table, pk=pk)

    try:
        response = HttpResponse(_qr_png(_table_url(request, table)), content_type='image/png')
    except RuntimeError as exc:
        return HttpResponse(str(exc), status=503, content_type='text/plain')

    response['Content-Disposition'] = 'attachment; filename="rasakita-table-%s.png"' % table.pk

    return response
