"""Shared Jinja2 environment for the dashboard."""

from pathlib import Path

from fastapi.templating import Jinja2Templates

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

_BUCKET_BADGE = {
    "excellent": "bg-green-100 text-green-800",
    "good": "bg-blue-100 text-blue-800",
    "review": "bg-amber-100 text-amber-800",
    "skip": "bg-gray-100 text-gray-600",
}
templates.env.filters["bucket_badge"] = lambda b: _BUCKET_BADGE.get(b, "bg-gray-100 text-gray-600")
