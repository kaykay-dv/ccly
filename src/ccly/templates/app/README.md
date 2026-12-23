# __APP_NAME__

A Django app packaged for PyPI. Load it with ccly:

```bash
pip install -e .
ccly init __APP_NAME__
ccly migrate
ccly runserver
```

gunicorn and uvicorn are optional extras. Install them from this directory, then run the server from the site directory:

```bash
pip install -e ".[wsgi]"
pip install -e ".[asgi]"
```

```bash
gunicorn __APP_NAME__.wsgi:application
uvicorn __APP_NAME__.asgi:application
```

`GET /__APP_NAME__/health/` returns the JSON string `"OK"`.

Put deployment-wide values, such as an external API URL, `CCLY_LOGO`, or `env("CCLY_API_KEY", required=True)`, in `ccly_settings.py`. Uppercase names there are added to the ccly Django settings and replace an earlier value of the same name. `INSTALLED_APPS` is appended to the project's apps.

`AGENTS.md` describes how to develop this app with ccly.

Documentation is in `docs/` (Sphinx, Read the Docs theme). Install the build tools with `pip install -r docs/requirements.txt`. HTML is written to `docs/_build/html/`.
