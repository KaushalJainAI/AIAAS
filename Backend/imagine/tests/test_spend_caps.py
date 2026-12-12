"""O6: every Imagine generation is in the cost ledger, and the daily caps refuse
before the provider is called.

The provider is the only thing faked (`OpenRouterService`), so the rows, the
caps and the refusal sentence are the real code paths.
"""
from decimal import Decimal
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from agents.spend import rupees_for_usd
from imagine.models import Generation
from imagine.services.dispatcher import run_generation
from imagine.services.openrouter import MissingOpenRouterCredentialError
from imagine.spend import ESTIMATE_USD, check_caps
from logs.models import CostEntry

PNG = 'data:image/png;base64,iVBORw0KGgo='


def _user(name='capper'):
    return get_user_model().objects.create_user(username=name, password='pw')


def _image_service(cost=None, error=None):
    service = Mock()
    if error:
        service.generate_image.return_value = {'error': error}
    else:
        service.generate_image.return_value = {
            'status': 'completed', 'url': PNG, 'urls': [PNG], 'cost': cost,
        }
    return service


def _dispatch(user, service, kind='image', prompt='a fox'):
    gen = Generation.objects.create(
        user=user, type=kind, prompt=prompt, model='some/model')
    with patch('imagine.services.dispatcher.OpenRouterService.for_user',
               return_value=service), \
            patch('imagine.services.documents.persist_generation_as_document'):
        run_generation(gen)
    gen.refresh_from_db()
    return gen


@override_settings(IMAGINE_DAILY_IMAGES=50, IMAGINE_DAILY_VIDEOS=5,
                   IMAGINE_DAILY_AUDIO=30, IMAGINE_DAILY_RUPEES=500)
class LedgerTests(TestCase):
    def test_a_reported_cost_settles_the_row(self):
        user = _user()
        gen = _dispatch(user, _image_service(cost=0.02))
        self.assertEqual(gen.status, 'completed')
        row = CostEntry.objects.get(user=user, kind='image')
        self.assertEqual(row.amount_usd, Decimal('0.02'))
        self.assertFalse(row.estimated)
        self.assertFalse(row.failed)
        self.assertEqual(row.model, 'some/model')
        self.assertEqual(row.source, f'imagine:{gen.id}')

    def test_an_unreported_cost_keeps_the_estimate(self):
        user = _user()
        _dispatch(user, _image_service(cost=None))
        row = CostEntry.objects.get(user=user, kind='image')
        self.assertTrue(row.estimated)
        self.assertEqual(row.amount_usd, ESTIMATE_USD['image'])
        self.assertGreaterEqual(row.amount_inr, 1)

    def test_a_billed_failure_is_a_failed_attempt_with_its_cost(self):
        user = _user()
        gen = _dispatch(user, _image_service(error='provider 500'))
        self.assertEqual(gen.status, 'failed')
        row = CostEntry.objects.get(user=user, kind='image')
        self.assertTrue(row.failed)
        self.assertGreaterEqual(row.amount_inr, 1)

    def test_a_zero_priced_call_is_still_one_call(self):
        user = _user()
        _dispatch(user, _image_service(cost=0))
        row = CostEntry.objects.get(user=user, kind='image')
        self.assertEqual(row.amount_inr, 0)
        self.assertEqual(check_caps(user, 'image'), None)

    def test_the_allowance_is_reserved_before_the_call_returns(self):
        """Requests that arrive together cannot all pass the cap: the row is
        already there while the provider is still being called."""
        user = _user()
        seen = []

        def slow_call(*args, **kwargs):
            seen.append(CostEntry.objects.filter(user=user, kind='image').count())
            return {'status': 'completed', 'url': PNG, 'urls': [PNG], 'cost': 0.01}

        service = Mock()
        service.generate_image.side_effect = slow_call
        _dispatch(user, service)
        self.assertEqual(seen, [1])

    def test_a_generation_that_never_reaches_the_provider_writes_no_row(self):
        user = _user()
        gen = Generation.objects.create(user=user, type='image', prompt='a fox',
                                        model='some/model')
        with patch('imagine.services.dispatcher.OpenRouterService.for_user',
                   side_effect=MissingOpenRouterCredentialError('no key')):
            run_generation(gen)
        gen.refresh_from_db()
        self.assertEqual(gen.status, 'failed')
        self.assertEqual(CostEntry.objects.filter(user=user).count(), 0)


@override_settings(IMAGINE_DAILY_RUPEES=500)
class CountCapTests(TestCase):
    def test_zero_means_none_allowed_and_the_provider_is_never_called(self):
        user = _user('zero')
        service = _image_service(cost=0.01)
        with override_settings(IMAGINE_DAILY_IMAGES=0):
            gen = _dispatch(user, service)
        self.assertEqual(gen.status, 'failed')
        self.assertIn('turned off', gen.error_message)
        self.assertIn('nothing was charged', gen.error_message.lower())
        service.generate_image.assert_not_called()
        self.assertEqual(CostEntry.objects.filter(user=user).count(), 0)

    def test_the_count_refuses_once_today_is_used_up(self):
        user = _user('counted')
        with override_settings(IMAGINE_DAILY_IMAGES=2):
            _dispatch(user, _image_service(cost=0.01))
            _dispatch(user, _image_service(cost=0.01))
            service = _image_service(cost=0.01)
            gen = _dispatch(user, service)
        self.assertEqual(gen.status, 'failed')
        self.assertIn("today's limit of 2 images", gen.error_message)
        service.generate_image.assert_not_called()

    def test_each_kind_has_its_own_count(self):
        user = _user('kinds')
        with override_settings(IMAGINE_DAILY_IMAGES=1, IMAGINE_DAILY_AUDIO=5):
            _dispatch(user, _image_service(cost=0.01))
            self.assertIsNotNone(check_caps(user, 'image'))
            self.assertIsNone(check_caps(user, 'audio'))

    def test_blank_or_negative_means_unlimited(self):
        user = _user('free')
        with override_settings(IMAGINE_DAILY_IMAGES=None, IMAGINE_DAILY_RUPEES=None):
            for _ in range(3):
                _dispatch(user, _image_service(cost=0.01))
            self.assertIsNone(check_caps(user, 'image'))
        self.assertEqual(CostEntry.objects.filter(user=user, kind='image').count(), 3)

    def test_the_count_is_per_account(self):
        first, second = _user('first'), _user('second')
        with override_settings(IMAGINE_DAILY_IMAGES=1):
            _dispatch(first, _image_service(cost=0.01))
            self.assertIsNotNone(check_caps(first, 'image'))
            self.assertIsNone(check_caps(second, 'image'))


class RupeeCapTests(TestCase):
    def test_the_next_call_estimate_is_added_before_the_cap(self):
        user = _user('rupees')
        spent = 9
        CostEntry.objects.create(user=user, kind='image', amount_inr=spent,
                                 source='seed', amount_usd=Decimal('0.10'))
        est = rupees_for_usd(ESTIMATE_USD['image'])
        with override_settings(IMAGINE_DAILY_IMAGES=None, IMAGINE_DAILY_RUPEES=spent + est - 1):
            self.assertIsNotNone(check_caps(user, 'image'))
        with override_settings(IMAGINE_DAILY_IMAGES=None, IMAGINE_DAILY_RUPEES=spent + est):
            self.assertIsNone(check_caps(user, 'image'))

    def test_a_zero_rupee_cap_refuses_and_says_so(self):
        user = _user('zero-rupees')
        with override_settings(IMAGINE_DAILY_IMAGES=None, IMAGINE_DAILY_RUPEES=0):
            message = check_caps(user, 'image')
        self.assertIn('turned off', message)

    def test_a_refusal_names_the_spend_and_the_limit(self):
        user = _user('message')
        CostEntry.objects.create(user=user, kind='video', amount_inr=100, source='seed')
        with override_settings(IMAGINE_DAILY_IMAGES=None, IMAGINE_DAILY_RUPEES=100):
            message = check_caps(user, 'audio')
        self.assertIn("Today's Imagine spend is ₹100", message)
        self.assertIn('₹100 daily limit', message)
        self.assertIn('Nothing was generated', message)
