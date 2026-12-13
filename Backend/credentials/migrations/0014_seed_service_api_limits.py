"""Data migration: the free and cheapest-paid API limits of each connector service.

Researched 2026-12-13 from each vendor's own docs and pricing pages (source_url on
every row). A number sits in per_minute / per_day / per_month only when the vendor
states a limit for exactly that window; limits stated per second, per hour, per 10 s,
per 5 or 15 minutes are quoted in `notes` instead of being converted, because a
converted number is a claim the vendor never made. Null means "not stated", not
"unlimited". Prices are the vendor's monthly USD figure where shown.

Re-check before relying on a figure: vendors change limits without notice.
"""
import datetime
from decimal import Decimal

from django.db import migrations

VERIFIED = datetime.date(2026, 12, 13)

# slug -> (free row, paid row); each row: plan_name, usd, per_minute, per_day, per_month, unit, notes, source_url
LIMITS = {
    "slack": (
        ("Free", None, None, None, None, "per method, per workspace",
         "Tiered per method: conversations.list Tier 2 (20+/min); conversations.history 1/min for "
         "non-Marketplace apps (2025). 429 + Retry-After.",
         "https://docs.slack.dev/apis/web-api/rate-limits"),
        ("Pro", None, None, None, None, "per method, per workspace",
         "Web API limits do not depend on the paid plan.",
         "https://docs.slack.dev/apis/web-api/rate-limits"),
    ),
    "github": (
        ("Free", None, None, None, None, "per user (personal access token)",
         "5,000 requests per hour; secondary limits per minute. 403/429, wait for x-ratelimit-reset.",
         "https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api"),
        ("Pro", None, None, None, None, "per user (personal access token)",
         "Same 5,000 requests per hour; REST limits do not differ by plan.",
         "https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api"),
    ),
    "card-todoist": (
        ("Beginner", None, None, None, None, "per user",
         "1,000 partial-sync and 100 full-sync requests per user per 15 minutes.",
         "https://developer.todoist.com/api/v1/request-limits.md"),
        ("Pro", Decimal("5.00"), None, None, None, "per user",
         "$5/mo billed yearly ($7 monthly). Same per-15-minute limits; none stated per plan.",
         "https://todoist.com/pricing"),
    ),
    "card-trello": (
        ("Free", None, None, None, None, "per API key and per token",
         "300 requests per 10 s per key, 100 per 10 s per token; /1/members/ 100 per 900 s. 429.",
         "https://developer.atlassian.com/cloud/trello/guides/rest-api/rate-limits/"),
        ("Standard", Decimal("5.00"), None, None, None, "per API key and per token",
         "$5/user/mo yearly ($6 monthly). Same limits; no plan difference stated.",
         "https://trello.com/pricing"),
    ),
    "card-clickup": (
        ("Free Forever", None, 100, None, None, "per token",
         "Set by the workspace's plan. 429 with X-RateLimit-* headers.",
         "https://developer.clickup.com/docs/rate-limits"),
        ("Unlimited", Decimal("9.00"), 100, None, None, "per token",
         "$9/user/mo billed yearly. Business also 100/min; Core not in the rate-limit table.",
         "https://developer.clickup.com/docs/rate-limits"),
    ),
    "card-airtable": (
        ("Free", None, None, None, None, "per base",
         "5 requests per second per base; 50/s per user. 429, then wait 30 s.",
         "https://airtable.com/developers/web/api/rate-limits"),
        ("Team", Decimal("20.00"), None, None, None, "per base",
         "$20/user/mo billed yearly. Same per-second limits; none stated per plan.",
         "https://airtable.com/pricing"),
    ),
    "card-calendly": (
        ("Free", None, 50, None, None, "per user",
         "Create Event Invitee 5 per user per day on Free. 429 with X-RateLimit-* headers.",
         "https://developer.calendly.com/api-docs/overview/rate-limits"),
        ("Standard", Decimal("10.00"), 500, None, None, "per user",
         "Create Event Invitee 10/min, 50/hour, 100/day on paid plans.",
         "https://developer.calendly.com/api-docs/overview/rate-limits"),
    ),
    "card-calcom": (
        ("Free", None, 120, None, None, "per API key or access token",
         "API v2 default. Whether the free plan includes API keys is unconfirmed.",
         "https://cal.com/docs/api-reference/v2/introduction"),
        ("Teams", Decimal("16.00"), 120, None, None, "per API key or access token",
         "$12/user/mo yearly. 200/min on request; 800/min for an extra charge.",
         "https://cal.com/docs/api-reference/v2/introduction"),
    ),
    "card-netlify": (
        ("Free", None, 500, None, None, "",
         "Most API requests; deploys capped at 3 per minute and 100 per day.",
         "https://docs.netlify.com/api-and-cli-guides/api-guides/get-started-with-api/"),
        ("Personal", Decimal("9.00"), 500, None, None, "",
         "One general limit with no plan tiers; higher by contacting support.",
         "https://docs.netlify.com/api-and-cli-guides/api-guides/get-started-with-api/"),
    ),
    "card-vercel": (
        ("Hobby", None, None, 100, None, "per owner, per endpoint",
         "The per-day figure is for deployments (also 100/hour); other endpoints have their own limits. "
         "429 + Retry-After.",
         "https://vercel.com/docs/rest-api/reference/rate-limits"),
        ("Pro", Decimal("20.00"), None, 6000, None, "per owner, per endpoint",
         "Deployments 6,000/day and 450/hour; other endpoints have their own per-minute limits.",
         "https://vercel.com/docs/rest-api/reference/rate-limits"),
    ),
    "card-cloudflare": (
        ("Free", None, None, None, None, "per user",
         "1,200 requests per 5 minutes per user (dashboard, keys and tokens share it); 200/s per IP. "
         "429 + retry-after.",
         "https://developers.cloudflare.com/fundamentals/api/reference/limits/"),
        ("Pro", Decimal("25.00"), None, None, None, "per user",
         "Same API limit; no plan difference shown. $20/mo billed yearly.",
         "https://developers.cloudflare.com/fundamentals/api/reference/limits/"),
    ),
    "card-typeform": (
        ("Free", None, None, None, None, "per account",
         "2 requests per second for the Create and Responses APIs; webhooks not limited.",
         "https://www.typeform.com/developers/get-started/"),
        ("Basic", Decimal("29.00"), None, None, None, "per account",
         "Same 2/s limit. Pricing page shows $29 monthly and $39 in another table: unconfirmed.",
         "https://www.typeform.com/pricing/"),
    ),
    "card-jotform": (
        ("Starter", None, None, 1000, None, "per account",
         "Resets at midnight US Eastern. Over limit, forms load but widgets/integrations may fail.",
         "https://www.jotform.com/help/406-daily-api-call-limits/"),
        ("Bronze", Decimal("39.00"), None, 10000, None, "per account",
         "Silver 50,000/day, Gold 100,000/day, Enterprise uncapped. Help table dated 2024-03.",
         "https://www.jotform.com/help/406-daily-api-call-limits/"),
    ),
    "card-contentful": (
        ("Free", None, None, None, 100000, "per organisation, all APIs",
         "CMA 7 requests per second per space. Hard caps on Free. 429 + X-Contentful-RateLimit-Reset.",
         "https://www.contentful.com/pricing/"),
        ("Lite", Decimal("300.00"), None, None, 1000000, "per organisation, all APIs",
         "CMA 10 requests per second per space. $5 per extra 1M calls.",
         "https://www.contentful.com/pricing/"),
    ),
    "card-brevo": (
        ("Free", None, None, None, None, "per endpoint",
         "Send email 1,000 req/s; other endpoints 100 per hour. Sends: 300 emails/day. 429.",
         "https://developers.brevo.com/docs/api-limits"),
        ("Starter", Decimal("9.00"), None, None, None, "per endpoint",
         "Same API tier as Free. Sends: 5,000 emails/month.",
         "https://developers.brevo.com/docs/api-limits"),
    ),
    "card-mailchimp": (
        ("Free", None, None, None, None, "per user",
         "Only stated limit: 10 simultaneous connections. Sends: 500/month. 429 at the limit.",
         "https://mailchimp.com/developer/marketing/api-concepts/rate-limits-and-timeouts/"),
        ("Essentials", None, None, None, None, "per user",
         "10 simultaneous connections; 120 s call timeout. Price not shown on the fetched page.",
         "https://mailchimp.com/developer/marketing/api-concepts/rate-limits-and-timeouts/"),
    ),
    "card-klaviyo": (
        ("Free", None, None, None, None, "per account",
         "Per endpoint: burst 1-350/s, steady 15-3,500/min. Sends: 500 emails/month. 429 + Retry-After.",
         "https://developers.klaviyo.com/en/docs/rate_limits_and_error_handling"),
        ("Email", Decimal("20.00"), None, None, None, "per account",
         "Same per-endpoint limits; none stated per plan. Priced for 500 profiles.",
         "https://www.klaviyo.com/pricing"),
    ),
    "card-postmark": (
        ("Free", None, None, None, None, "",
         "No API request limit stated. Sends: 100 emails/month, no overage. 429 documented.",
         "https://postmarkapp.com/pricing"),
        ("Basic", Decimal("15.00"), None, None, None, "",
         "No API request limit stated. Sends: 10,000/month, $1.80 per extra 1,000.",
         "https://postmarkapp.com/pricing"),
    ),
    "card-freshdesk": (
        ("Free", None, 0, None, None, "per account",
         "No free plan on the pricing page; rate table lists Free at 0 calls/min. 14-day trial 50/min.",
         "https://support.freshdesk.com/support/solutions/articles/225439-what-are-the-rate-limits-for-the-api-calls-to-freshdesk"),
        ("Growth", Decimal("19.00"), 100, None, None, "per account",
         "$19/agent/mo billed yearly. Pro 400/min, Enterprise 700/min.",
         "https://support.freshdesk.com/support/solutions/articles/225439-what-are-the-rate-limits-for-the-api-calls-to-freshdesk"),
    ),
    "card-openweather": (
        ("Free", None, 60, None, 1000000, "per account, all keys",
         "Current Weather API included. Over the limit: 429; no extra charge.",
         "https://openweathermap.org/full-price"),
        ("Startup", Decimal("40.00"), 600, None, 10000000, "per account, all keys",
         "Fixed monthly price; calls beyond the limit are refused, not billed.",
         "https://openweathermap.org/full-price"),
    ),
}

# GitHub's credential type is otherwise created only by `seed_connector_credentials`;
# these are that command's values, so a fresh database gets the same row.
GITHUB_TYPE = {
    "name": "GitHub",
    "auth_method": "api_key",
    "description": "GitHub personal access token",
    "icon": "Github",
    "fields_schema": [{
        "name": "token", "label": "Personal Access Token", "type": "password",
        "required": True, "placeholder": "ghp_...",
    }],
}


def load(apps, schema_editor):
    CredentialType = apps.get_model("credentials", "CredentialType")
    ServiceApiLimit = apps.get_model("credentials", "ServiceApiLimit")
    CredentialType.objects.get_or_create(slug="github", defaults=GITHUB_TYPE)
    for slug, rows in LIMITS.items():
        ctype = CredentialType.objects.filter(slug=slug).first()
        if ctype is None:  # a database without that card: nothing to attach to
            continue
        for plan, row in zip(("free", "paid"), rows):
            plan_name, usd, per_minute, per_day, per_month, unit, notes, source_url = row
            ServiceApiLimit.objects.update_or_create(
                credential_type=ctype, plan=plan,
                defaults={
                    "plan_name": plan_name, "usd_per_month": usd,
                    "per_minute": per_minute, "per_day": per_day, "per_month": per_month,
                    "unit": unit, "notes": notes, "source_url": source_url,
                    "verified_on": VERIFIED,
                },
            )


def unload(apps, schema_editor):
    ServiceApiLimit = apps.get_model("credentials", "ServiceApiLimit")
    ServiceApiLimit.objects.filter(credential_type__slug__in=list(LIMITS), verified_on=VERIFIED).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("credentials", "0013_service_api_limit"),
        ("mcp_integration", "0028_api_cards_coming_soon_notes"),
    ]

    operations = [migrations.RunPython(load, unload)]
