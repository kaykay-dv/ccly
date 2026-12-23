# ccly

![Alaska](src/ccly/templates/app/static/img/alaska.png)

ccly (pronounced like "Cicely") is a shared Django runtime for running microservices as standalone Python packages. Scaffold an app with ccly create, run it in a .env-configured site directory with ccly init, and get DRF, OpenAPI, 2FA, rate limiting, and optional OAuth 2 out of the box.

## Supported features

- Admin at `/<app_name>/m/`, with password reset and two-factor authentication
- Django REST framework and an OpenAPI document (drf-spectacular)
- Login lockout after repeated failed attempts (django-axes)
- Rate limiting, 60 requests a minute by default (django-ratelimit)
- Separate cookie and cache names, so two sites can share a domain
- Optional OpenID Connect client and OAuth 2 identity provider

## Quick start

Install ccly from PyPI. Python 3.12 or newer. The current release is an alpha, so pip needs `--pre`.

```bash
pip install --pre ccly
ccly create bulletin
cd bulletin
pip install -e .
```

From any other directory, point a site at that app and start it:

```bash
ccly init bulletin
ccly migrate
ccly createsuperuser
ccly runserver
```

`ccly ini` is an alias of `ccly init`. Pass `--force` to replace an existing `.env`.

- Admin: http://127.0.0.1:8000/bulletin/m/
- OpenAPI docs: http://127.0.0.1:8000/api/docs/
- Schema: http://127.0.0.1:8000/api/schema/
- Health: http://127.0.0.1:8000/bulletin/health/

## Create an app

`ccly create` writes a src-layout package, including `AGENTS.md` and a Sphinx project that uses the Read the Docs theme. The HTML is built into `docs/_build/html/`. The app includes `GET /bulletin/health/`, which returns the JSON string `"OK"`. It also writes `wsgi.py` and `asgi.py`. gunicorn and uvicorn are optional extras and are not installed by default.

## Start a site

`ccly create bulletin` writes the app. `ccly init` writes the site in the current directory, which is separate from the app: a `.env` file that names the apps to load. The default database is `db.sqlite3` in that same directory, and `collectstatic` writes to `staticfiles` there. Run `ccly migrate`, `ccly createsuperuser`, and `ccly runserver` from the site directory. Any other name is passed through to Django.

`ccly create bulletin` produces this layout:

```text
bulletin/
  pyproject.toml
  README.md
  AGENTS.md
  docs/
    conf.py
    index.rst
    requirements.txt
    _build/html/
  tests/
    test_health.py
  src/bulletin/
    apps.py
    models.py
    views.py
    urls.py
    serializers.py
    admin.py
    ccly_settings.py
    migrations/
    wsgi.py
    asgi.py
    static/img/alaska.png
```

| Path | What it is |
| --- | --- |
| `pyproject.toml` | Package name, version, and optional `wsgi` and `asgi` extras of the bulletin app |
| `README.md` | How to install the bulletin app |
| `AGENTS.md` | Instructions for agents working with the bulletin app |
| `docs/` | Sphinx project of the bulletin app. HTML is in `docs/_build/html/` when Sphinx is installed |
| `tests/test_health.py` | Check for `GET /bulletin/health/` of the bulletin app |
| `src/bulletin/models.py` | Models for the bulletin app |
| `src/bulletin/views.py` | The health view of the bulletin app |
| `src/bulletin/urls.py` | Routes of the bulletin app, included at `/`. The health route is `/bulletin/health/` |
| `src/bulletin/serializers.py` | REST serializers for the bulletin app |
| `src/bulletin/admin.py` | Admin registrations for the bulletin app. The admin itself is at `/bulletin/m/` |
| `src/bulletin/ccly_settings.py` | Settings the bulletin app adds, including the admin logo path |
| `src/bulletin/migrations/` | Migrations of the bulletin app |
| `src/bulletin/wsgi.py` and `asgi.py` | Entry points of the bulletin app for gunicorn and uvicorn |
| `src/bulletin/static/img/alaska.png` | Logo of the bulletin app, shown beside the project name in the admin |

## gunicorn / uvicorn

On a production server, install ccly and the published app into a virtual environment. gunicorn and uvicorn are extras of the app, not of ccly, so pick the server when you install the app:

```bash
python -m venv /opt/bulletin
/opt/bulletin/bin/pip install --pre ccly
/opt/bulletin/bin/pip install "/opt/src/bulletin[wsgi]"
```

Use `[asgi]` instead of `[wsgi]` for uvicorn. A package already on an index is installed the same way: `pip install "bulletin[wsgi]"`.

Make a site directory, separate from the app, and put the environment there. Set `CCLY_DEBUG=false`, the public host, and the database URL in `.env`. The HTTPS settings are listed below.

```bash
mkdir -p /srv/bulletin
cd /srv/bulletin
/opt/bulletin/bin/ccly init bulletin
/opt/bulletin/bin/ccly migrate
/opt/bulletin/bin/ccly collectstatic --noinput
/opt/bulletin/bin/gunicorn bulletin.wsgi:application --bind 0.0.0.0:8000
```

The ASGI command, from the same directory, is `uvicorn bulletin.asgi:application --host 0.0.0.0 --port 8000`. The process must be started in the site directory so it reads that `.env`. Put a reverse proxy in front of the bind address and point it at the files in `staticfiles`.

## Configuration

`ccly init` writes a `.env` file. These are the variables and the defaults that are used.

### Core

| Variable | Purpose | Default |
| --- | --- | --- |
| `CCLY_SECRET_KEY` | Django secret key | Generated |
| `CCLY_DEBUG` | Debug mode | `true` |
| `CCLY_2FA` | Two-factor authentication for the admin. `false` is allowed only when debug is on | `true` |
| `CCLY_ALLOWED_HOSTS` | Comma-separated hosts | `localhost,127.0.0.1` |
| `CCLY_APPS` | Comma-separated import names to install and mount | App names passed to `ccly init` |
| `CCLY_DATABASE_URL` | Database URL | `sqlite:///db.sqlite3` |
| `CCLY_CONN_MAX_AGE` | Persistent database connections, in seconds | `0` |
| `CCLY_TIME_ZONE` | Time zone | Machine time zone, or `UTC` |
| `CCLY_LANGUAGE_CODE` | Language code | Machine language, or `en-us` |
| `CCLY_STATIC_URL` | Static URL | `static/` |
| `CCLY_STATIC_ROOT` | Directory `collectstatic` writes. Relative paths use the site directory | `staticfiles` |

Set `CCLY_CONN_MAX_AGE` above `0` when the database is not SQLite.

### Cookies and cache

`ccly init` invents a new session cookie, CSRF cookie, language cookie, and cache prefix for each site. Two sites can then be served from the same domain without sharing logins or cache entries. Leave `CCLY_COOKIE_DOMAIN` empty so those cookies stay on that host.

| Variable | Purpose | Default |
| --- | --- | --- |
| `CCLY_SESSION_COOKIE_NAME` | Session cookie. Unique per site | `ccly_<id>_session` |
| `CCLY_CSRF_COOKIE_NAME` | CSRF cookie. Unique per site | `ccly_<id>_csrf` |
| `CCLY_LANGUAGE_COOKIE_NAME` | Language cookie. Unique per site | `ccly_<id>_language` |
| `CCLY_CACHE_PREFIX` | Cache key prefix. Unique per site | `ccly_<id>` |
| `CCLY_COOKIE_DOMAIN` | Cookie domain. Empty keeps cookies on this host | Empty |
| `CCLY_SESSION_COOKIE_PATH` | Session cookie path | `/` |
| `CCLY_CSRF_COOKIE_PATH` | CSRF cookie path | `/` |
| `CCLY_SESSION_COOKIE_SAMESITE` | `Lax`, `Strict`, or `None` | `Lax` |
| `CCLY_CSRF_COOKIE_SAMESITE` | `Lax`, `Strict`, or `None` | `Lax` |
| `CCLY_SESSION_EXPIRE_AT_BROWSER_CLOSE` | End the Django session when the browser closes | `true` |
| `CCLY_COOKIE_SECURE` | Secure flag for the session, CSRF, and language cookies | `false` |
| `CCLY_ADMIN_IDLE_SECONDS` | Sign out of the admin after this many seconds without browser activity. `0` leaves the two-week session | `1800` |

Activity in a signed-in admin page slides that lifetime forward. The page posts the admin logout form when the browser has been idle for the whole limit, which ends the session. Closing the browser ends the session. Set `CCLY_SESSION_EXPIRE_AT_BROWSER_CLOSE=false` to keep the session until that idle time runs out. Leaving the browser idle with JavaScript turned off still ends the session when the time runs out. API calls that use this session cookie share the limit. Basic authentication does not.

The default cache is per process. Point Django at a shared cache when you run more than one process. The cache prefix keeps two sites apart when they share that cache.

### HTTPS

For a public HTTPS server, set `CCLY_DEBUG=false`, `CCLY_COOKIE_SECURE=true`, `CCLY_SECURE_SSL_REDIRECT=true`, and `CCLY_SECURE_HSTS_SECONDS=31536000`. Behind a reverse proxy, set `CCLY_SECURE_PROXY_SSL_HEADER=HTTP_X_FORWARDED_PROTO,https` and list the public origins in `CCLY_CSRF_TRUSTED_ORIGINS` (for example `https://bulletin.example.com`). Also set `CCLY_IPWARE_PROXY_TRUSTED_IPS` to the proxy addresses, or `CCLY_IPWARE_PROXY_COUNT` to the number of proxies in front of Django, so rate limiting and login lockout use the client IP. The proxy must overwrite `X-Forwarded-For`; a client-supplied value must not be passed through. With trusted proxies, that header must list the client and then the trusted proxy hops, for example `203.0.113.10, 10.0.0.2`.

| Variable | Purpose | Default |
| --- | --- | --- |
| `CCLY_SECURE_SSL_REDIRECT` | Redirect HTTP to HTTPS | `false` |
| `CCLY_SECURE_HSTS_SECONDS` | HSTS lifetime. `0` disables it | `0` |
| `CCLY_SECURE_HSTS_INCLUDE_SUBDOMAINS` | Include subdomains in HSTS | `false` |
| `CCLY_SECURE_HSTS_PRELOAD` | Allow HSTS preload | `false` |
| `CCLY_SECURE_PROXY_SSL_HEADER` | Proxy HTTPS header, for example `HTTP_X_FORWARDED_PROTO,https` | Empty |
| `CCLY_CSRF_TRUSTED_ORIGINS` | Comma-separated origins, including the scheme | Empty |
| `CCLY_USE_X_FORWARDED_HOST` | Trust `X-Forwarded-Host` from a proxy | `false` |
| `CCLY_IPWARE_PROXY_TRUSTED_IPS` | Comma-separated proxy IPs or CIDRs whose `X-Forwarded-For` is trusted | Empty |
| `CCLY_IPWARE_PROXY_COUNT` | Number of proxies in front of Django. Empty leaves forwarded headers untrusted | Empty |

### Email

To send mail, set `CCLY_EMAIL_BACKEND` to `django.core.mail.backends.smtp.EmailBackend` and fill in `CCLY_EMAIL_HOST`.

| Variable | Purpose | Default |
| --- | --- | --- |
| `CCLY_EMAIL_BACKEND` | Email backend | `django.core.mail.backends.console.EmailBackend` |
| `CCLY_DEFAULT_FROM_EMAIL` | From address for password reset | `webmaster@localhost` |
| `CCLY_EMAIL_HOST` | SMTP host, used when the backend is SMTP | `localhost` |
| `CCLY_EMAIL_PORT` | SMTP port | `587` |
| `CCLY_EMAIL_HOST_USER` | SMTP username | Empty |
| `CCLY_EMAIL_HOST_PASSWORD` | SMTP password | Empty |
| `CCLY_EMAIL_USE_TLS` | STARTTLS. Do not enable this and SSL together | `true` |
| `CCLY_EMAIL_USE_SSL` | Implicit TLS. Do not enable this and TLS together | `false` |

### Login lockout

| Variable | Purpose | Default |
| --- | --- | --- |
| `CCLY_AXES_FAILURE_LIMIT` | Failed logins before lockout | `5` |
| `CCLY_AXES_COOLOFF_HOURS` | Lockout cooloff in hours | `1` |

### Rate limiting

Static files are not counted. A request past the rate gets HTTP 403.

Anonymous requests are counted by client IP. With no proxy settings, that address is `REMOTE_ADDR`. Behind a reverse proxy, set `CCLY_IPWARE_PROXY_TRUSTED_IPS` or `CCLY_IPWARE_PROXY_COUNT` so the client address comes from `X-Forwarded-For`. `CCLY_RATELIMIT_IP_META_KEY` remains available for an unusual header or callable.

| Variable | Purpose | Default |
| --- | --- | --- |
| `CCLY_RATELIMIT_ENABLE` | Rate limiting | `true` |
| `CCLY_RATELIMIT_RATE` | Allowed requests. Empty means no limit | `60/m` |
| `CCLY_RATELIMIT_KEY` | Who is counted: `user_or_ip`, `ip`, or `user` | `user_or_ip` |
| `CCLY_RATELIMIT_FAIL_OPEN` | Allow requests when the cache is down | `false` |

## Apps

Each app that provides a `urls` module is included at `/`. The app chooses its own paths. Admin remains at `/<app_name>/m/`. A new app serves `GET /<app_name>/health/`.

> [!WARNING]
> A site with more than one app can register the same path twice. The first matching route wins, so overlapping URLs from different apps can hide each other.

### App settings

An app can also provide `ccly_settings.py`. Uppercase names in that module are added to the Django settings, for example an external API URL:

```python
EXTERNAL_API_URL = "https://api.example.com"
```

A later app replaces a value that ccly, or an earlier app, already set. `INSTALLED_APPS` is extended instead: names from the app are appended, and names already present stay where they are.

```python
INSTALLED_APPS = ["third.party.app"]
```

### Environment settings

A setting that belongs to the app, but must be configured per site, is read from `.env` with `env`. ccly records each call. Startup fails when a required variable is missing or blank:

```python
from ccly.env import env

CCLY_API_KEY = env("CCLY_API_KEY", required=True)
```

### Logo

`CCLY_LOGO` is the static path of the image shown to the left of the project name in the admin. A new app sets it to `img/alaska.png` and ships that file in `src/<app>/static/img`. Change the setting, and add the new file under `static/`, to use another logo.

## Extras

`--extras` takes one or more optional features. Each feature is a plugin. Several can be selected together:

```bash
ccly create bulletin --extras oauth_client oauth_provider
```

### OAuth client

`oauth_client` adds [mozilla-django-oidc](https://github.com/mozilla/mozilla-django-oidc):

```bash
ccly create bulletin --extras oauth_client
```

The app's `ccly_settings.py` wires the OpenID Connect client. After the app is installed, `ccly init` writes the provider's client id, secret, and endpoint URLs into `.env`. The callback URL is `http://127.0.0.1:8000/oidc/callback/`.

### Identity provider

`oauth_provider` adds [django-oauth-toolkit](https://django-oauth-toolkit.readthedocs.io/en/latest/) so the site can issue tokens:

```bash
ccly create bulletin --extras oauth_provider
```

`ccly migrate` creates the provider tables. Register an application in the admin, then use the endpoints under `/o/`: `/o/authorize/`, `/o/token/`, `/o/revoke_token/`, and `/o/introspect/`. A browser that is not signed in is sent to the admin login.

| Variable | Purpose | Default |
| --- | --- | --- |
| `OAUTHLIB_INSECURE_TRANSPORT` | Allow HTTP. Any value counts, including `false`; clear it to require HTTPS | `1` |
| `OAUTH2_ACCESS_TOKEN_EXPIRE_SECONDS` | Access token lifetime | `3600` |
| `OAUTH2_REFRESH_TOKEN_EXPIRE_SECONDS` | Idle refresh token lifetime. `0` means no expiry | `1209600` (14 days) |
| `OAUTH2_PKCE_REQUIRED` | Require PKCE on the authorization code grant | `true` |
| `OAUTH2_ROTATE_REFRESH_TOKEN` | Issue a new refresh token on each refresh | `true` |
| `OAUTH2_REFRESH_TOKEN_REUSE_PROTECTION` | Revoke the token family when a rotated refresh token is reused | `true` |
| `OAUTH2_ALLOWED_REDIRECT_URI_SCHEMES` | Comma-separated redirect schemes. Use `https` on a public site | `http,https` |
| `OAUTH2_SCOPES` | Comma-separated `name:description` scopes | `read:Read scope,write:Write scope` |
| `OIDC_RSA_PRIVATE_KEY` | PEM private key. Empty keeps OpenID Connect off | Empty |

Before a public deployment, clear `OAUTHLIB_INSECURE_TRANSPORT` and set `OAUTH2_ALLOWED_REDIRECT_URI_SCHEMES=https`. Paste a PEM key into `OIDC_RSA_PRIVATE_KEY` to enable OpenID Connect; `openid` is added to the scopes when that key is set.

To accept a token on one view without replacing the project's API settings:

```python
from oauth2_provider.contrib.rest_framework import OAuth2Authentication, TokenHasScope

class MyView(APIView):
    authentication_classes = [OAuth2Authentication]
    permission_classes = [TokenHasScope]
    required_scopes = ["read"]
```

