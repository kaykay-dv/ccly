"""ASGI entry point for uvicorn.

Run this from the site directory, where the ``.env`` file lives::

    uvicorn __APP_NAME__.asgi:application
"""

from ccly.project.asgi import application

__all__ = ["application"]
