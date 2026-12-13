"""Check the tokens in Backend/.env.connectors with one real, read-only HTTPS call each.

    python scripts/check_connector_tokens.py            # every service with a value
    python scripts/check_connector_tokens.py slack github

Each check is a GET (Slack's auth.test is a POST that changes nothing) against the
vendor's "who am I" endpoint. It prints PASS/FAIL, the HTTP status and a harmless
identity (account or workspace name). It never prints a token, and any token that
appears in an error body is masked before it is shown. Blank values are skipped.

This is a dev helper: it proves a token works before you enter it on the
Connections page, where AIAAS stores it encrypted. It is not the app's own
connector check.
"""
import base64
import json
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env.connectors"
TIMEOUT_S = 15

try:  # a Python without system CAs (seen on Windows) fails TLS; certifi is in the venv
    import certifi
    SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CONTEXT = ssl.create_default_context()


def load_env(path):
    values = {}
    if not path.exists():
        sys.exit(f"Missing {path}")
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def basic(user, password):
    raw = base64.b64encode(f"{user}:{password}".encode()).decode()
    return {"Authorization": f"Basic {raw}"}


def first(data, *paths):
    """The first present value among dotted paths, for a harmless identity line."""
    for path in paths:
        node = data
        for part in path.split("."):
            if isinstance(node, list):
                node = node[0] if node else None
            node = node.get(part) if isinstance(node, dict) else None
        if node not in (None, ""):
            return str(node)
    return ""


# name -> (env keys, builder returning (method, url, headers), identity paths, ok test)
def checks(env):
    e = env.get
    return {
        "slack": (["SLACK_BOT_TOKEN"],
                  lambda: ("POST", "https://slack.com/api/auth.test", bearer(e("SLACK_BOT_TOKEN"))),
                  ["team", "user"], lambda d: d.get("ok") is True),
        "slack-channels": (["SLACK_BOT_TOKEN"],
                  lambda: ("GET", "https://slack.com/api/conversations.list?limit=1&types=public_channel",
                           bearer(e("SLACK_BOT_TOKEN"))),
                  ["channels.name"], lambda d: d.get("ok") is True),
        "github": (["GITHUB_TOKEN"],
                   lambda: ("GET", "https://api.github.com/user",
                            {**bearer(e("GITHUB_TOKEN")), "Accept": "application/vnd.github+json"}),
                   ["login"], None),
        "todoist": (["TODOIST_API_TOKEN"],
                    lambda: ("GET", "https://api.todoist.com/api/v1/user", bearer(e("TODOIST_API_TOKEN"))),
                    ["full_name", "email"], None),
        "trello": (["TRELLO_API_KEY", "TRELLO_TOKEN"],
                   lambda: ("GET", "https://api.trello.com/1/members/me?" + urllib.parse.urlencode(
                       {"key": e("TRELLO_API_KEY"), "token": e("TRELLO_TOKEN")}), {}),
                   ["username"], None),
        "clickup": (["CLICKUP_API_TOKEN"],
                    lambda: ("GET", "https://api.clickup.com/api/v2/user", {"Authorization": e("CLICKUP_API_TOKEN")}),
                    ["user.username"], None),
        "airtable": (["AIRTABLE_TOKEN"],
                     lambda: ("GET", "https://api.airtable.com/v0/meta/whoami", bearer(e("AIRTABLE_TOKEN"))),
                     ["email", "id"], None),
        "calendly": (["CALENDLY_TOKEN"],
                     lambda: ("GET", "https://api.calendly.com/users/me", bearer(e("CALENDLY_TOKEN"))),
                     ["resource.name"], None),
        "calcom": (["CALCOM_API_KEY"],
                   lambda: ("GET", "https://api.cal.com/v2/me",
                            {**bearer(e("CALCOM_API_KEY")), "cal-api-version": "2024-08-13"}),
                   ["data.username", "data.email"], None),
        "netlify": (["NETLIFY_TOKEN"],
                    lambda: ("GET", "https://api.netlify.com/api/v1/user", bearer(e("NETLIFY_TOKEN"))),
                    ["full_name", "slug"], None),
        "vercel": (["VERCEL_TOKEN"],
                   lambda: ("GET", "https://api.vercel.com/v2/user", bearer(e("VERCEL_TOKEN"))),
                   ["user.username"], None),
        "cloudflare": (["CLOUDFLARE_API_TOKEN"],
                       lambda: ("GET", "https://api.cloudflare.com/client/v4/user/tokens/verify",
                                bearer(e("CLOUDFLARE_API_TOKEN"))),
                       ["result.status"], lambda d: d.get("success") is True),
        "typeform": (["TYPEFORM_TOKEN"],
                     lambda: ("GET", "https://api.typeform.com/me", bearer(e("TYPEFORM_TOKEN"))),
                     ["alias", "email"], None),
        "jotform": (["JOTFORM_API_KEY"],
                    lambda: ("GET", "https://api.jotform.com/user", {"APIKEY": e("JOTFORM_API_KEY")}),
                    ["content.username"], lambda d: d.get("responseCode") == 200),
        "contentful": (["CONTENTFUL_TOKEN"],
                       lambda: ("GET", "https://api.contentful.com/users/me", bearer(e("CONTENTFUL_TOKEN"))),
                       ["firstName", "email"], None),
        "brevo": (["BREVO_API_KEY"],
                  lambda: ("GET", "https://api.brevo.com/v3/account", {"api-key": e("BREVO_API_KEY")}),
                  ["companyName", "email"], None),
        "mailchimp": (["MAILCHIMP_API_KEY"],
                      lambda: ("GET", f"https://{e('MAILCHIMP_API_KEY').rsplit('-', 1)[-1]}.api.mailchimp.com/3.0/ping",
                               basic("aiaas", e("MAILCHIMP_API_KEY"))),
                      ["health_status"], None),
        "klaviyo": (["KLAVIYO_PRIVATE_KEY"],
                    lambda: ("GET", "https://a.klaviyo.com/api/accounts/",
                             {"Authorization": f"Klaviyo-API-Key {e('KLAVIYO_PRIVATE_KEY')}",
                              "revision": "2026-10-15", "Accept": "application/vnd.api+json"}),
                    ["data.attributes.contact_information.organization_name"], None),
        "postmark": (["POSTMARK_SERVER_TOKEN"],
                     lambda: ("GET", "https://api.postmarkapp.com/server",
                              {"X-Postmark-Server-Token": e("POSTMARK_SERVER_TOKEN"), "Accept": "application/json"}),
                     ["Name"], None),
        "freshdesk": (["FRESHDESK_DOMAIN", "FRESHDESK_API_KEY"],
                      lambda: ("GET", f"https://{e('FRESHDESK_DOMAIN').removeprefix('https://').strip('/')}/api/v2/agents/me",
                               basic(e("FRESHDESK_API_KEY"), "X")),
                      ["contact.name"], None),
        "openweather": (["OPENWEATHER_API_KEY"],
                        lambda: ("GET", "https://api.openweathermap.org/data/2.5/weather?" + urllib.parse.urlencode(
                            {"q": "London", "appid": e("OPENWEATHER_API_KEY")}), {}),
                        ["name"], None),
    }


def mask(text, secrets):
    for secret in secrets:
        if secret and len(secret) >= 6:
            text = text.replace(secret, "****")
    return text


def run_one(name, keys, build, identity_paths, ok_test, env):
    secrets = [env.get(k, "") for k in keys]
    if not all(secrets):
        return None
    method, url, headers = build()
    headers = {"User-Agent": "aiaas-connector-check", **headers}
    request = urllib.request.Request(url, method=method, headers=headers,
                                     data=b"" if method == "POST" else None)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S, context=SSL_CONTEXT) as response:
            status, body = response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        status, body = exc.code, exc.read().decode("utf-8", "replace")
    except Exception as exc:  # network, DNS, TLS
        return "FAIL", "-", mask(f"{type(exc).__name__}: {exc}", secrets)
    try:
        data = json.loads(body)
    except ValueError:
        data = {}
    passed = 200 <= status < 300 and (ok_test(data) if ok_test else True)
    if passed:
        return "PASS", status, first(data, *identity_paths) if isinstance(data, dict) else ""
    detail = first(data, "error", "message", "errors.0.message", "errors.message", "detail") if isinstance(data, dict) else ""
    return "FAIL", status, mask(detail or body[:160], secrets)


def main():
    env = load_env(ENV_FILE)
    wanted = {a.lower() for a in sys.argv[1:]}
    rows, skipped = [], []
    for name, (keys, build, ident, ok_test) in checks(env).items():
        if wanted and name not in wanted and name.split("-")[0] not in wanted:
            continue
        result = run_one(name, keys, build, ident, ok_test, env)
        if result is None:
            skipped.append(name)
        else:
            rows.append((name, *result))
    for name, verdict, status, info in rows:
        print(f"{verdict:4}  {name:15} HTTP {status}  {info}")
    if skipped:
        print(f"skipped (no value yet): {', '.join(skipped)}")
    sys.exit(1 if any(r[1] == "FAIL" for r in rows) else 0)


if __name__ == "__main__":
    main()
