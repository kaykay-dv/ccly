# Developing __APP_NAME__

This repository is a Django app packaged for PyPI. It is loaded by [ccly](https://github.com/kaykay-dv/ccly), which owns the Django project. Do not add a project, a `manage.py`, or a second settings module for the site.

ccly serves the admin at `/__APP_NAME__/m/` and the OpenAPI document at `/api/docs/`. This app's `urls.py` is included at `/`.

## Documentation

Sphinx documentation lives in `docs/` and uses the Read the Docs theme. Whenever a change is made, the documentation must be updated as well. Rebuild it from this directory:

```bash
pip install -r docs/requirements.txt
sphinx-build -b html docs docs/_build/html
```

## Run it

From this directory:

```bash
pip install -e .
```

From the site directory, where the `.env` file lives:

```bash
ccly init __APP_NAME__
ccly migrate
ccly runserver
```

Pass other Django commands through ccly as well: `ccly makemigrations`, `ccly shell`, `ccly check`, `ccly createsuperuser`.

gunicorn and uvicorn are optional extras, not installed by `pip install -e .`. Install them from this directory:

```bash
pip install -e ".[wsgi]"
pip install -e ".[asgi]"
```

Then, from the site directory:

```bash
gunicorn __APP_NAME__.wsgi:application
uvicorn __APP_NAME__.asgi:application
```

## Where code goes

- Models belong in `src/__APP_NAME__/models.py`. After changing them, run `ccly makemigrations __APP_NAME__` and commit the migration files under `src/__APP_NAME__/migrations/`.
- Register models with the admin in `admin.py`.
- HTTP API code belongs in `views.py`, with serializers in `serializers.py` and routes in `urls.py`. ccly includes `urls.py` at `/`.
- `GET /__APP_NAME__/health/` must keep returning the JSON string `"OK"`.
- Tests belong in `tests/`.

Keep the src layout. The import name and the PyPI name are both `__APP_NAME__`.

## Settings

Values that are the same for every deployment belong in `src/__APP_NAME__/ccly_settings.py`. ccly copies uppercase names from that module into its own Django settings. A name that ccly, or an earlier app, already set is replaced. Use this for an external API URL and other constants shipped with the package:

```python
from ccly.env import env

CCLY_LOGO = "img/logo.png"
CCLY_API_KEY = env("CCLY_API_KEY", required=True)
EXTERNAL_API_URL = "https://api.example.com"
INSTALLED_APPS = ["third.party.app"]
```

`env` reads a value from the site `.env` file and advertises that variable to ccly. `required=True` makes `ccly check` and server startup fail until the variable is set. Omit `required` and pass a default for an optional value: `env("CCLY_API_KEY", default="")`.

`CCLY_LOGO` is the logo beside the project name in the admin navbar. If it is unset, no logo is shown. To add one, put a file under this app's `static/` directory and set `CCLY_LOGO` to that path.

`INSTALLED_APPS` is not replaced. Those names are appended to the project's list, and a name that is already installed is skipped. Read the resulting values with `django.conf.settings`. Do not import Django settings from `ccly_settings.py`. Per-deployment values stay in the site's `.env` file, which ccly reads.

## Django practice

- Add a migration for every model change and keep it in the package.
- Give new routes a `name`, and include them in `urls.py` so they show up in the OpenAPI schema.
- Prefer `get_user_model()` over importing `User` directly.
- Validate external input in serializers or forms. Do not trust data from the external API described in `ccly_settings.py`.
- Keep privileged behavior behind the existing authentication. The healthcheck stays public (`AllowAny`).
- ccly rate-limits requests. The default is 60 a minute for each signed-in user, or for each IP. Change `CCLY_RATELIMIT_RATE`, `CCLY_RATELIMIT_KEY`, `CCLY_RATELIMIT_ENABLE`, and `CCLY_RATELIMIT_FAIL_OPEN` in the site's `.env`.
- Run `ccly check` after changing settings, URLs, or installed models.
