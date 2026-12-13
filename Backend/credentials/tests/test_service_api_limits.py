"""ServiceApiLimit: the per-service free/paid API limits table and its seed data."""
import importlib

from django.db import IntegrityError, transaction
from django.test import TestCase

from credentials.models import CredentialType, ServiceApiLimit

seed = importlib.import_module("credentials.migrations.0014_seed_service_api_limits")


class SeededLimitsTests(TestCase):
    def test_every_seeded_service_has_a_free_and_a_paid_row(self):
        for slug in seed.LIMITS:
            plans = set(ServiceApiLimit.objects.filter(credential_type__slug=slug).values_list("plan", flat=True))
            self.assertEqual(plans, {"free", "paid"}, slug)

    def test_github_type_exists_after_migrate(self):
        # Before this migration only a management command created it.
        self.assertTrue(CredentialType.objects.filter(slug="github").exists())

    def test_every_row_names_its_source_and_date(self):
        for row in ServiceApiLimit.objects.all():
            self.assertTrue(row.source_url.startswith("https://"), row)
            self.assertEqual(row.verified_on, seed.VERIFIED, row)

    def test_unstated_limits_are_null_not_zero(self):
        # GitHub states 5,000 per hour only: no minute/day/month figure may be invented.
        github = ServiceApiLimit.objects.get(credential_type__slug="github", plan="free")
        self.assertIsNone(github.per_minute)
        self.assertIsNone(github.per_day)
        self.assertIsNone(github.per_month)
        self.assertIn("5,000 requests per hour", github.notes)

    def test_stated_limits_are_stored(self):
        weather = ServiceApiLimit.objects.get(credential_type__slug="card-openweather", plan="free")
        self.assertEqual((weather.per_minute, weather.per_month), (60, 1_000_000))
        jotform = ServiceApiLimit.objects.get(credential_type__slug="card-jotform", plan="paid")
        self.assertEqual(jotform.per_day, 10_000)

    def test_seed_text_fits_its_columns(self):
        for slug, rows in seed.LIMITS.items():
            for plan_name, _usd, _m, _d, _mo, unit, notes, _url in rows:
                self.assertLessEqual(len(plan_name), 80, slug)
                self.assertLessEqual(len(unit), 40, slug)
                self.assertLessEqual(len(notes), 200, slug)


class ConstraintTests(TestCase):
    def setUp(self):
        self.ctype = CredentialType.objects.create(name="Example", slug="example-svc", auth_method="api_key")

    def test_one_row_per_service_and_plan(self):
        ServiceApiLimit.objects.create(credential_type=self.ctype, plan="free")
        with self.assertRaises(IntegrityError), transaction.atomic():
            ServiceApiLimit.objects.create(credential_type=self.ctype, plan="free")
        ServiceApiLimit.objects.create(credential_type=self.ctype, plan="paid")  # the other plan is fine

    def test_rows_go_with_their_service(self):
        ServiceApiLimit.objects.create(credential_type=self.ctype, plan="free")
        self.ctype.delete()
        self.assertFalse(ServiceApiLimit.objects.filter(credential_type__slug="example-svc").exists())
