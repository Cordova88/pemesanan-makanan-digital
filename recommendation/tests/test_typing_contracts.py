"""Check lazy Python 3.14 annotations and the internal/wire response boundary."""

import importlib
import inspect
from decimal import Decimal
from typing import get_type_hints
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from menu.models import Category, MenuItem
from ..services.recommendation import RecommendationMatch
from ..services.ai.tools import is_positive_id, is_text, unique_list
from ..services.language import normalize_text
from ..services.response_types import ChatbotResponse, ChatReply, QuickReply, RecommendationCard
from ..services.tag_extractor import Preferences


class AnnotationResolutionTests(SimpleTestCase):
    def test_all_service_and_view_callable_annotations_resolve(self) -> None:
        names = (
            'ai.assistant',
            'ai.tools',
            'chatbot',
            'conversation_session',
            'conversation_store',
            'gemini',
            'language',
            'recommendation',
            'response_types',
            'security',
            'serializable',
            'tag_extractor',
            'telemetry',
            'text_generator',
        )
        modules = [importlib.import_module(f'recommendation.services.{name}') for name in names]
        modules.append(importlib.import_module('recommendation.views'))
        checked = 0

        for module in modules:
            namespace = dict(vars(module))
            functions = []

            for value in vars(module).values():
                if getattr(value, '__module__', None) != module.__name__:
                    continue

                if inspect.isfunction(value):
                    functions.append(value)
                elif inspect.isclass(value):
                    get_type_hints(value, globalns=namespace)

                    for member in vars(value).values():
                        if isinstance(member, (staticmethod, classmethod)):
                            functions.append(member.__func__)
                        elif isinstance(member, property) and member.fget is not None:
                            functions.append(member.fget)
                        elif inspect.isfunction(member):
                            functions.append(member)

            for function in functions:
                function = inspect.unwrap(function)

                # Python 3.14 generates this hook; it is not a source callable.
                if function.__name__ == '__annotate__':
                    continue

                with self.subTest(function=f'{module.__name__}.{function.__qualname__}'):
                    signature = inspect.signature(function)
                    hints = get_type_hints(function, globalns=namespace)
                    self.assertIn('return', hints)

                    for name in signature.parameters:
                        if name not in ('self', 'cls'):
                            self.assertIn(name, hints)

                checked += 1

        self.assertGreater(checked, 60)

    def test_response_schemas_preserve_required_and_optional_keys(self) -> None:
        self.assertEqual(
            ChatbotResponse.__required_keys__,
            {
                'message',
                'state',
                'preferences',
                'recommendations',
                'quick_replies',
            },
        )
        self.assertEqual(ChatbotResponse.__optional_keys__, {'active_search'})
        self.assertEqual(QuickReply.__required_keys__, {'label', 'value'})
        self.assertEqual(QuickReply.__optional_keys__, {'action'})


class TypedResponseBoundaryTests(TestCase):
    def test_wire_response_serializes_recommendations_without_internal_fields(self) -> None:
        category = Category.objects.create(name='Makanan')
        item = MenuItem.objects.create(
            name='Nasi', category=category, price=Decimal('10000.50')
        )
        result = {
            'message': 'Ini pilihan untukmu.',
            'state': 'RECOMMENDING',
            'preferences': Preferences().to_dict(state='RECOMMENDING'),
            'recommendations': [RecommendationMatch(item, 4, ('Nasi',), ('Nasi',))],
            'quick_replies': [],
        }

        with patch('recommendation.views.ChatbotService') as service:
            service.return_value.reply.return_value = result
            response = self.client.post(
                '/api/recommendation/chat/',
                {'message': 'mau nasi'},
                content_type='application/json',
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertNotIn('explanations', payload)
        self.assertEqual(payload['recommendations'][0]['price'], '10000.50')
        self.assertEqual(payload['recommendations'][0]['id'], item.pk)
        self.assertNotIn('explanation', payload['recommendations'][0])
        # The typed shapes describe exactly what the browser receives.
        self.assertEqual(set(payload), ChatReply.__required_keys__ | {'revision'})
        self.assertEqual(set(payload['recommendations'][0]), set(RecommendationCard.__annotations__))


class UniqueListTests(SimpleTestCase):
    def test_accepts_a_short_list_of_valid_distinct_values(self) -> None:
        self.assertEqual(unique_list([3, 1], limit=8, is_valid=is_positive_id), [3, 1])
        self.assertEqual(unique_list([], limit=8, is_valid=is_positive_id), [])

    def test_rejects_non_lists_too_many_items_and_invalid_items(self) -> None:
        for value in (None, (1, 2), {1: 1}, list(range(1, 10)), [1, 0], [1, True], ['1']):
            with self.subTest(value=value):
                self.assertIsNone(unique_list(value, limit=8, is_valid=is_positive_id))

    def test_duplicates_are_compared_by_key(self) -> None:
        self.assertIsNone(unique_list([2, 2], limit=8, is_valid=is_positive_id))
        self.assertIsNone(
            unique_list(['Es Teh', 'es  teh'], limit=8, is_valid=is_text, key=normalize_text)
        )
        self.assertEqual(
            unique_list(['Es Teh', 'Kopi'], limit=8, is_valid=is_text, key=normalize_text),
            ['Es Teh', 'Kopi'],
        )
