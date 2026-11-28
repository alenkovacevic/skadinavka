"""Vercel entrypoint for the `backend` service (vercel.json: entrypoint "main:app").

Locally the API still runs as `uvicorn api.main:app`.
"""
from api.main import app  # noqa: F401
