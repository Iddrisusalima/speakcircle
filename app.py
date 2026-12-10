"""
SpeakCircle web server.

Run it with:   python app.py
Then open:     http://127.0.0.1:8000
"""

from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src import auth, rooms, topics
from src.database import init_db

STATIC_DIR = Path(__file__).parent / "static"

init_db()

app = FastAPI(title="SpeakCircle")

# The API: everything under /api answers with JSON
app.include_router(auth.router)
app.include_router(rooms.router)
app.include_router(topics.router)

# The website: one HTML page plus its CSS and JavaScript
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC_DIR / "index.html")


# "Add to Home Screen" files. They are served from the root on purpose:
# a service worker only controls pages at or below its own address.
@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(STATIC_DIR / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    """Some browsers ask for this address even when the page names another icon."""
    return FileResponse(STATIC_DIR / "icons" / "mark.svg", media_type="image/svg+xml")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    return FileResponse(STATIC_DIR / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/health", include_in_schema=False)
def health():
    """For Render's health check."""
    return {"ok": True}


if __name__ == "__main__":
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
