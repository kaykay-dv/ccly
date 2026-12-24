# Changes

## 0.2.0a3

### Packaging

- The Alaska logo is removed. The admin shows a logo only when an app sets `CCLY_LOGO`.

### Documentation

- Removed the Alaska logo from `README.md`. The relative image path does not resolve outside GitHub.
- The Quick start URLs say what the admin, OpenAPI docs, schema, and health endpoints do.
- The README and generated `AGENTS.md` say the admin shows a logo only when the app sets `CCLY_LOGO`.
- The Create an app and Start a site sections in `README.md` are shorter and no longer repeat the Quick start.
- The generated app layout in `README.md` uses tree lines so each directory level is visible.
- The Create an app table says bulletin tests belong in `tests/`.
- Supported features in `README.md` lists two-factor authentication and Sphinx documentation.
- `README.md` has a ccly_settings.py section covering app settings and `env`.

## 0.2.0a2

### Documentation

- Updated README

## 0.2.0a1

### Packaging

- Publishing runs in the test workflow and only after the test matrix succeeds.
- Build ccly and generated apps with setuptools instead of hatchling.
- Sphinx and the Read the Docs theme are no longer package dependencies. Generated apps install them from `docs/requirements.txt`.
- `ccly create` writes `wsgi.py` and `asgi.py`. gunicorn and uvicorn are optional extras (`wsgi` and `asgi`) and are not installed by default.

### Configuration

- `CCLY_STATIC_ROOT` sets the directory `collectstatic` writes. The default is `staticfiles` in the site directory.
- `CCLY_SESSION_EXPIRE_AT_BROWSER_CLOSE` sets Django `SESSION_EXPIRE_AT_BROWSER_CLOSE`. The default is `true`, so closing the browser ends the session. The idle keepalive test expects a session cookie without Max-Age.
- The init test checks install hints only for apps that are actually missing from the environment.
- django-ipware resolves the client IP for rate limiting and login lockout. Forwarded headers are trusted only when `CCLY_IPWARE_PROXY_TRUSTED_IPS` or `CCLY_IPWARE_PROXY_COUNT` is set.

### Admin

- The admin requires two-factor authentication. After the first successful login, the user must set up a second factor. `CCLY_2FA=false` turns this off only when `CCLY_DEBUG=true`. If 2FA is off and debug is off, a Django check stops startup.
- Admin TOTP uses pyotp. Devices are stored on the site, setup and token entry stay under `/<app_name>/m/`, and a successful token redirects to `next`. Removing the active device forces setup again.
- The TOTP setup form uses a Next button, names the site when it asks for a mobile authenticator app, and explains the TOTP secret.
- Admin logout works before TOTP is finished. Setup and token entry both offer Cancel, which logs the user out.
- The TOTP Cancel button sits to the left of Next, uses the same button styling, and is red.
- After TOTP setup the admin shows eight one-time backup codes. A backup code at login removes the lost authenticator and starts setup again. Signed-in users can generate a new set from the admin.
- Authenticator setup asks for one token, then shows the recovery codes, then opens the admin. The codes can be downloaded as `<app_name>_recovery_codes.txt`.
- The Download recovery codes link is centered and red.
- Recovery codes sit in a bordered box with a copy icon in the upper right. The notice that they will not be shown again is red.
- The authenticator QR code uses the Django site host as the issuer name. A port is written with a hyphen so the username stays visible.
- App versions moved from the admin header into a light footer on every admin page. When debug is on, the header shows a red DEBUG warning in that place.
- The DEBUG warning is a small red superscript. The admin header link for backup codes reads 2FA Recovery codes.
- The DEBUG superscript sits on a white background so the red text stays readable on the admin header.
- The admin header link to the API documentation reads API.
- The admin header no longer shows a View site link.

### URLs

- Each app's `urls` module is included at `/`. Admin stays at `/<app_name>/m/`. The generated healthcheck stays at `/<app_name>/health/`.
- `README.md` warns, in a warning callout, that apps on the same site can register clashing URLs.

## 0.1.0

### Admin

- The admin and its password reset are served at `/<app_name>/m/`.
- The admin header shows each installed app's version in a badge beside its name. The version is read with the distribution name, and with the import name when the package map does not list the app.
- The admin signs out after `CCLY_ADMIN_IDLE_SECONDS` without browser activity. The default is 1800 seconds. `0` leaves Django's two-week session.

### Continuous integration

- GitHub Actions runs the test suite on Python 3.12 and 3.13.

### Extras

- `ccly create --extras` accepts plugin names. `oauth_client` adds mozilla-django-oidc to the app and writes its settings into `.env` on `ccly init`.
- `oauth_provider` adds django-oauth-toolkit. The site serves OAuth 2 at `/o/`, and OpenID Connect turns on when `OIDC_RSA_PRIVATE_KEY` is set.
- The project test site pins `CCLY_LANGUAGE_CODE` to `en-us` so the admin login check does not follow the machine language.

### App environment

- Apps can advertise `.env` settings from `ccly_settings.py` with `env`, including `env("CCLY_API_KEY", required=True)`.
- Startup checks fail when a required advertised variable is missing or blank.

### Packaging

- Require Python 3.12 or newer.
- Marked ccly as alpha in `pyproject.toml` and added Django and Python classifiers.
- Added Karl (https://github.com/kaykay-dv/) as the package author.

### Site locale

- `ccly init` sets `CCLY_TIME_ZONE` and `CCLY_LANGUAGE_CODE` from the machine when it can read them, and otherwise uses `UTC` and `en-us`.

### Documentation

- `README.md` covers install, the site, configuration, and apps, with a Quick start, a list of supported features, and the Alaska logo.
- `ccly create` adds a Sphinx project with the Read the Docs theme and builds the HTML docs.
- Generated `AGENTS.md` requires the documentation to be updated whenever the app changes.
- `AGENTS.md` describes ccly and requires file changes to be summarized in this file under the current version listed in `pyproject.toml`.
