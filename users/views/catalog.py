"""Menu catalog management: categories, tags, menu items, variants and add-ons."""

from collections.abc import Iterable

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from menu.models import AddOn, Category, MenuItem, MenuTag, VariantGroup, VariantOption
from recommendation.services.tag_extractor import TagExtractor

from ..forms import (
    AddOnForm,
    CategoryForm,
    MenuItemForm,
    MenuTagEditForm,
    MenuTagForm,
    VariantGroupForm,
    VariantOptionForm,
)
from .common import cms_required, save_form


# --- Categories ---

@cms_required
@require_http_methods(['GET', 'POST'])
def categories(request: HttpRequest) -> HttpResponse:
    records = Category.objects.order_by('name')

    if request.method == 'POST':
        return save_form(
            request,
            CategoryForm,
            None,
            'users/categories.html',
            'Tambah Kategori',
            'staff:categories',
            categories=records,
        )

    return render(request, 'users/categories.html', {'form': CategoryForm(), 'categories': records})


@cms_required
@require_http_methods(['GET', 'POST'])
def category_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return save_form(
        request,
        CategoryForm,
        get_object_or_404(Category, pk=pk),
        'users/form.html',
        'Edit Kategori',
        'staff:categories',
        cancel_url=reverse('staff:categories'),
    )


# --- Tags ---

def _mark_recognized(records: Iterable[MenuTag]) -> list[MenuTag]:
    """Flag tags the chatbot already understands, so staff can see which ones need aliases."""
    known = set(TagExtractor.ALIASES)
    rows = list(records)

    for tag in rows:
        tag.recognized = tag.name in known

    return rows


@cms_required
@require_http_methods(['GET', 'POST'])
def tags(request: HttpRequest) -> HttpResponse:
    query = request.GET.get('q', '').strip()
    records = MenuTag.objects.annotate(menu_count=Count('menu_items')).order_by('name')
    total = records.count()

    if query:
        records = records.filter(Q(name__icontains=query) | Q(display_name__icontains=query))

    context = {'tags': _mark_recognized(records), 'query': query, 'tag_total': total}

    if request.method == 'POST':
        return save_form(
            request,
            MenuTagForm,
            None,
            'users/tags.html',
            'Tambah Tag Menu',
            'staff:tags',
            **context,
        )

    return render(request, 'users/tags.html', {'form': MenuTagForm(), **context})


@cms_required
@require_http_methods(['GET', 'POST'])
def tag_edit(request: HttpRequest, pk: int) -> HttpResponse:
    with transaction.atomic():
        tag = get_object_or_404(MenuTag.objects.select_for_update(), pk=pk)
        form = MenuTagEditForm(request.POST if request.method == 'POST' else None, instance=tag)

        if request.method == 'POST' and form.is_valid():
            form.save()
            tag.menu_items.set(form.cleaned_data['menus'])
            messages.success(request, 'Tag dan pemakaiannya pada menu berhasil disimpan.')

            return redirect('staff:tags')

    return render(
        request,
        'users/form.html',
        {
            'form': form,
            'title': 'Edit Tag Menu',
            'cancel_url': reverse('staff:tags'),
            'tag_usage_count': tag.menu_items.count(),
            'show_tag_usage': True,
        },
    )


@cms_required
@require_http_methods(['GET', 'POST'])
def tag_delete(request: HttpRequest, pk: int) -> HttpResponse:
    if request.method == 'POST':
        with transaction.atomic():
            tag = get_object_or_404(MenuTag.objects.select_for_update(), pk=pk)

            if tag.menu_items.exists() and request.POST.get('confirm_detach') != 'yes':
                messages.error(
                    request, 'Konfirmasikan pelepasan tag dari semua menu sebelum menghapusnya.'
                )
            else:
                tag.menu_items.clear()
                tag.delete()
                messages.success(request, 'Tag berhasil dihapus. Semua menu tetap tersimpan.')

        return redirect('staff:tags')

    tag = get_object_or_404(MenuTag, pk=pk)

    return render(
        request,
        'users/tag_confirm_delete.html',
        {
            'tag': tag,
            'items': tag.menu_items.order_by('name'),
            'alias_count': tag.aliases.count(),
        },
    )


# --- Menu items ---

@cms_required
@require_http_methods(['GET', 'POST'])
def menu_items(request: HttpRequest) -> HttpResponse:
    query = request.GET.get('q', '').strip()
    records = (
        MenuItem.objects.select_related('category')
        .prefetch_related('tags')
        .order_by('category__name', 'name')
    )

    if query:
        records = records.filter(Q(name__icontains=query) | Q(category__name__icontains=query))

    if request.method == 'POST':
        return save_form(
            request,
            MenuItemForm,
            None,
            'users/menu_items.html',
            'Tambah Menu',
            'staff:menu-items',
            items=records,
            query=query,
        )

    return render(
        request, 'users/menu_items.html', {'form': MenuItemForm(), 'items': records, 'query': query}
    )


@cms_required
@require_http_methods(['GET', 'POST'])
def menu_item_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return save_form(
        request,
        MenuItemForm,
        get_object_or_404(MenuItem, pk=pk),
        'users/menu_item_form.html',
        'Edit Menu',
        'staff:menu-items',
    )


# --- Variants ---

@cms_required
@require_http_methods(['GET', 'POST'])
def variants(request: HttpRequest) -> HttpResponse:
    groups = VariantGroup.objects.select_related('menu_item').prefetch_related('options').all()
    posted = request.method == 'POST'
    is_option = request.POST.get('kind') == 'option'
    # Bind only the submitted form; distinct IDs avoid duplicate label targets.
    group_form = VariantGroupForm(
        request.POST if posted and not is_option else None, auto_id='group_%s'
    )
    option_form = VariantOptionForm(
        request.POST if posted and is_option else None, auto_id='option_%s'
    )
    submitted_form = option_form if is_option else group_form

    if posted and submitted_form.is_valid():
        submitted_form.save()
        messages.success(request, 'Data berhasil disimpan.')

        return redirect('staff:variants')

    return render(
        request,
        'users/variants.html',
        {'groups': groups, 'group_form': group_form, 'option_form': option_form},
    )


@cms_required
@require_http_methods(['GET', 'POST'])
def variant_group_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return save_form(
        request,
        VariantGroupForm,
        get_object_or_404(VariantGroup, pk=pk),
        'users/form.html',
        'Edit Grup Varian',
        'staff:variants',
        cancel_url=reverse('staff:variants'),
    )


@cms_required
@require_http_methods(['GET', 'POST'])
def variant_option_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return save_form(
        request,
        VariantOptionForm,
        get_object_or_404(VariantOption, pk=pk),
        'users/form.html',
        'Edit Opsi Varian',
        'staff:variants',
        cancel_url=reverse('staff:variants'),
    )


# --- Add-ons ---

@cms_required
@require_http_methods(['GET', 'POST'])
def addons(request: HttpRequest) -> HttpResponse:
    records = AddOn.objects.prefetch_related('menu_items').order_by('name')

    if request.method == 'POST':
        return save_form(
            request,
            AddOnForm,
            None,
            'users/addons.html',
            'Tambah Add-on',
            'staff:addons',
            addons=records,
        )

    return render(request, 'users/addons.html', {'form': AddOnForm(), 'addons': records})


@cms_required
@require_http_methods(['GET', 'POST'])
def addon_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return save_form(
        request,
        AddOnForm,
        get_object_or_404(AddOn, pk=pk),
        'users/form.html',
        'Edit Tambahan',
        'staff:addons',
        cancel_url=reverse('staff:addons'),
    )
