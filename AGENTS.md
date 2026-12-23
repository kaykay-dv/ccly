# ccly

ccly (Cicely) is a portable Django project. The project lives in this package. A site is a directory with a `.env` file. Apps are separate packages created with `ccly create` and loaded by name.

Admin is served at `/<app_name>/m/`. Each app's `urls` module is included at `/`. The package includes Django REST framework, an OpenAPI document, django-axes, django-ratelimit, and pyotp TOTP for the admin.

## Changes

When you change files in this repository, summarize those changes in `CHANGES.md` under the current version listed in `pyproject.toml`.
