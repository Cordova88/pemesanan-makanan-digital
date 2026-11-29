import json
import logging
from collections.abc import Mapping
from typing import cast
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.cache import never_cache

from cart.services import CartService
from menu.models import MenuItem
from menu.payloads import CustomerMenu, money
from menu.selection import MenuSelection

from .services.chatbot import ChatbotService, ChatbotUnavailable
from .services.conversation_store import ConversationStore, ConversationConflict
from .services.language import tag_label
from .services.recommendation import RecommendationMatch, SearchConstraintsPayload
from .services.response_types import ChatbotResponse, ChatReply, RecommendationCard
from .services.tag_extractor import PreferencesPayload
from .services.security import ChatInput, ChatInputError, UsageGuard, request_context
from .services.telemetry import request_event

logger = logging.getLogger(__name__)


def _body(request: HttpRequest) -> dict[str, object]:
    body = json.loads(request.body or "{}")

    if not isinstance(body, dict):
        raise ValueError('Pesan tidak valid.')

    return cast(dict[str, object], body)


def _item(match: RecommendationMatch) -> RecommendationCard:
    item = match.item
    minimum = MenuSelection.minimum_payable(item)
    return {
        "id": item.id,
        "name": item.name,
        "image_url": item.image_url,
        "category": item.category.name,
        "description": item.description,
        "price": money(item.price),
        "minimum_payable": money(minimum) if minimum is not None else None,
        "price_basis": "base_price",
        "final_price_confirmed": False,
        "labels": list(match.labels),
        "match_reasons": list(match.match_reasons),
        "variants": CustomerMenu.variants_of(item),
        "addons": CustomerMenu.addons_of(item),
    }


def _public_preferences(preferences: PreferencesPayload) -> PreferencesPayload:
    return {
        **preferences,
        "tags": [tag_label(tag) for tag in preferences.get("tags", [])],
        "mood_tags": [tag_label(tag) for tag in preferences.get("mood_tags", [])],
        "excluded_tags": [tag_label(tag) for tag in preferences.get("excluded_tags", [])],
        "soft_excluded_tags": [tag_label(tag) for tag in preferences.get("soft_excluded_tags", [])],
    }


def _public_active_search(search: SearchConstraintsPayload) -> SearchConstraintsPayload:
    return {
        **search,
        "required_tags": [tag_label(tag) for tag in search.get("required_tags", [])],
        "excluded_tags": [tag_label(tag) for tag in search.get("excluded_tags", [])],
    }


def _reply(request_id: str, outcome: str, payload: Mapping[str, object], status: int = 200) -> JsonResponse:
    """JSON response tagged with the request id; every chat outcome is logged once here."""
    response = JsonResponse(payload, status=status)
    response['X-Request-ID'] = request_id
    request_event(request_id, outcome, status)
    return response


def _client_nonce(request: HttpRequest) -> str:
    nonce = request.session.get('chatbot_client_id')

    if isinstance(nonce, str) and len(nonce) == 32:
        return nonce

    # Existing session cookies give parallel first requests one identity.
    if request.session.session_key:
        return UsageGuard.identity('chat-client:' + request.session.session_key)[:32]

    return uuid4().hex


def _public_result(service_result: ChatbotResponse) -> ChatReply:
    """Chatbot result as the browser sees it: menu cards and readable tag labels."""
    result: ChatReply = {
        "message": service_result["message"],
        "state": service_result["state"],
        "preferences": _public_preferences(service_result["preferences"]),
        "recommendations": [_item(match) for match in service_result["recommendations"]],
        "quick_replies": service_result["quick_replies"],
    }

    if "active_search" in service_result:
        result["active_search"] = _public_active_search(service_result["active_search"])

    return result


def _abandon_turn(request: HttpRequest, turn: ConversationStore | None) -> None:
    """Keep the provider usage counted, but do not save this turn's conversation changes."""
    if turn is not None:
        try:
            turn.preserve_usage()
        except Exception:
            pass  # Shared provider quotas remain authoritative on storage failure.

    request.session.modified = False


@never_cache
@require_POST
def chat(request: HttpRequest) -> JsonResponse:
    request_id = uuid4().hex
    context_token = None
    turn = None

    try:
        body = ChatInput.from_request(request)
        nonce = _client_nonce(request)
        guard = UsageGuard()
        session_id = guard.identity(nonce)
        client_id = guard.identity(str(request.META.get('REMOTE_ADDR', 'unknown'))[:128])
        context_token = request_context.set(
            {'request_id': request_id, 'session': session_id, 'client': client_id}
        )

        if not guard.allow_request(session_id, client_id):
            if guard.unavailable:
                response = _reply(request_id, 'guard_unavailable', {'error': 'Layanan sementara belum tersedia.'}, 503)
            else:
                response = _reply(request_id, 'rate_limited', {'error': 'Terlalu banyak pesan. Coba lagi sebentar.'}, 429)
            response['Retry-After'] = '60'
            return response

        request.session['chatbot_client_id'] = nonce
        turn = ConversationStore(nonce, request.session, body.revision)
        service_result = ChatbotService(turn.session).reply(
            body.message,
            body.action == 'more',
            body.action,
        )
        result = _public_result(service_result)
        result['revision'] = turn.commit()
        turn.mirror(request.session, enabled=settings.DEBUG)

        return _reply(request_id, 'success', result)

    except ConversationConflict as error:
        # Do not let SessionMiddleware save a stale main-session mirror.
        request.session.modified = False
        return _reply(
            request_id,
            'revision_conflict',
            {
                'error': 'Percakapan sudah berubah. Kirim ulang pesan berdasarkan pilihan terbaru.',
                'revision': error.revision,
            },
            409,
        )

    except ChatInputError as error:
        return _reply(request_id, 'input_rejected', {'error': str(error)}, error.status)

    except ChatbotUnavailable as error:
        _abandon_turn(request, turn)
        return _reply(request_id, 'ai_unavailable', {'error': str(error)}, 503)

    except Exception:
        _abandon_turn(request, turn)
        logger.warning('Chatbot request failed (request_id=%s)', request_id)
        return _reply(request_id, 'internal_error', {'error': 'Layanan sementara belum tersedia.'}, 503)

    finally:
        if context_token is not None:
            request_context.reset(context_token)


@require_POST
def add_to_cart(request: HttpRequest) -> JsonResponse:
    try:
        body = _body(request)
        item = MenuItem.objects.get(pk=body.get("menu_item_id"))

        CartService(request.session).add_item(
            item.id,
            int(cast(str | int, body.get("quantity", 1))),
            body.get("variant_ids", []),
            body.get("addon_ids", []),
        )

        return JsonResponse({"message": "✅ Sudah masuk ke keranjang!"})

    except (
        MenuItem.DoesNotExist,
        ValidationError,
        ValueError,
        TypeError,
        json.JSONDecodeError,
    ) as exc:
        return JsonResponse({"error": str(exc)}, status=400)


@require_GET
def chatbot_page(request: HttpRequest) -> HttpResponse:
    return render(request, "recommendation/chatbot.html")
