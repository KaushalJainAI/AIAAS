"""Store the tokens in Backend/.env.connectors as encrypted credentials for one account.

    python scripts/load_connector_tokens.py --email you@example.com          # dry run
    python scripts/load_connector_tokens.py --email you@example.com --apply
    python scripts/load_connector_tokens.py --email you@example.com --apply slack github

Each service whose token is filled in becomes one `Credential` of its credential type,
saved through `CredentialSerializer` (the same path as the Connections page), so the
type's field schema is enforced and the secret fields are Fernet-encrypted with
CREDENTIAL_ENCRYPTION_KEY. Re-running updates the existing credential of that name
instead of adding a second one. Prints which services were stored, never a value.

It writes to whichever database the settings point at (local SQLite by default). A
production database is not touched unless you run it there on purpose.
"""
import argparse
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "workflow_backend.settings.local")

import django  # noqa: E402

django.setup()

from check_connector_tokens import ENV_FILE, load_env  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402

from credentials.models import Credential, CredentialType  # noqa: E402
from credentials.serializers import CredentialSerializer  # noqa: E402

# service name -> (credential type slug, {schema field: .env.connectors key}); the first
# key of each map is the one that must be filled for the service to be stored.
SERVICES = {
    "slack": ("slack", {"token": "SLACK_BOT_TOKEN", "teamId": "SLACK_TEAM_ID"}),
    "github": ("github", {"token": "GITHUB_TOKEN"}),
    "todoist": ("card-todoist", {"apiKey": "TODOIST_API_TOKEN"}),
    "trello": ("card-trello", {"apiKey": "TRELLO_API_KEY", "token": "TRELLO_TOKEN"}),
    "clickup": ("card-clickup", {"apiKey": "CLICKUP_API_TOKEN"}),
    "airtable": ("card-airtable", {"apiKey": "AIRTABLE_TOKEN"}),
    "calendly": ("card-calendly", {"apiKey": "CALENDLY_TOKEN"}),
    "calcom": ("card-calcom", {"apiKey": "CALCOM_API_KEY"}),
    "netlify": ("card-netlify", {"apiKey": "NETLIFY_TOKEN"}),
    "vercel": ("card-vercel", {"apiKey": "VERCEL_TOKEN"}),
    "cloudflare": ("card-cloudflare", {"apiKey": "CLOUDFLARE_API_TOKEN"}),
    "typeform": ("card-typeform", {"apiKey": "TYPEFORM_TOKEN"}),
    "jotform": ("card-jotform", {"apiKey": "JOTFORM_API_KEY"}),
    "contentful": ("card-contentful", {"apiKey": "CONTENTFUL_TOKEN"}),
    "brevo": ("card-brevo", {"apiKey": "BREVO_API_KEY"}),
    "mailchimp": ("card-mailchimp", {"apiKey": "MAILCHIMP_API_KEY"}),
    "klaviyo": ("card-klaviyo", {"apiKey": "KLAVIYO_PRIVATE_KEY"}),
    "postmark": ("card-postmark", {"apiKey": "POSTMARK_SERVER_TOKEN"}),
    "freshdesk": ("card-freshdesk", {"apiKey": "FRESHDESK_API_KEY"}),
    "openweather": ("card-openweather", {"apiKey": "OPENWEATHER_API_KEY"}),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--email", required=True, help="Account that will own the credentials")
    parser.add_argument("--apply", action="store_true", help="Write; without it, only report")
    parser.add_argument("services", nargs="*", help="Limit to these services")
    args = parser.parse_args()

    user = get_user_model().objects.filter(email__iexact=args.email).first()
    if user is None:
        sys.exit("No account with that email in this database.")
    env = load_env(ENV_FILE)
    wanted = args.services or list(SERVICES)
    failed = False

    for name in wanted:
        if name not in SERVICES:
            print(f"SKIP  {name:<12} unknown service")
            continue
        slug, fields = SERVICES[name]
        data = {field: env.get(key, "") for field, key in fields.items() if env.get(key)}
        if next(iter(fields)) not in data:
            print(f"SKIP  {name:<12} no token in {ENV_FILE.name}")
            continue
        ctype = CredentialType.objects.filter(slug=slug, is_active=True).first()
        if ctype is None:
            print(f"FAIL  {name:<12} credential type {slug} missing (run migrate)")
            failed = True
            continue
        label = f"{ctype.name} (from .env.connectors)"
        existing = Credential.objects.filter(user=user, name=label).first()
        serializer = CredentialSerializer(
            existing, data={"name": label, "credential_type": ctype.id, "data": data},
            partial=existing is not None,
        )
        if not serializer.is_valid():
            # Errors name fields, never values.
            print(f"FAIL  {name:<12} {sorted(serializer.errors)}")
            failed = True
            continue
        if args.apply:
            serializer.save(user=user)
        verb = "UPDATE" if existing else "CREATE"
        print(f"{verb if args.apply else 'WOULD ' + verb:<6}  {name:<12} {slug} fields={sorted(data)}")

    if not args.apply:
        print("Dry run: nothing written. Add --apply to store.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
