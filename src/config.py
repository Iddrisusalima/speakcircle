"""
All settings in one place. They come from environment variables (or a .env file),
so the same code runs on your laptop and on Render without changes.
"""

import os

from dotenv import load_dotenv

load_dotenv()

# Gemini key for topic suggestions. Without it, topics come from a built-in library.
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

# "Continue with Google" Client ID (public, not a secret). Without it the button is hidden.
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()

# Online PostgreSQL (for example Neon). Without it, a local SQLite file is used.
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

# Room rules
MIN_ROOM_SIZE = 2
MAX_ROOM_SIZE = 6
CODE_LENGTH = 6

# A member who has not checked in for this long is treated as gone
PRESENCE_TIMEOUT_SECONDS = 90

SESSION_DAYS = 30
