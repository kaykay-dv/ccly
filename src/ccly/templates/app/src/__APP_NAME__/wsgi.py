"""WSGI entry point for gunicorn.

Run this from the site directory, where the ``.env`` file lives::

    gunicorn __APP_NAME__.wsgi:application
"""

from ccly.project.wsgi import application

__all__ = ["application"]
