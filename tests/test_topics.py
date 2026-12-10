"""Content suggestions: the library, the Gemini fallback, and the checks on model output."""

import pytest

from src import topics
from src.formats import FORMATS


@pytest.mark.parametrize("format_key", list(FORMATS))
def test_library_content_is_usable_for_every_format(format_key):
    for _ in range(10):
        content = topics.from_library(format_key, None)
        assert topics.is_usable(format_key, content), content


def test_without_a_key_suggestions_come_from_the_library():
    assert topics.suggest("debate")["source"] == "library"


def test_avoid_gives_a_different_prompt():
    first = topics.suggest("story")
    for _ in range(10):
        assert topics.suggest("story", avoid=first["topic"])["topic"] != first["topic"]


def test_unknown_format_and_category_fall_back_safely():
    content = topics.suggest("karaoke", "Not a category")
    assert content["format"] == "open" and content["topic"]


def test_gemini_failure_falls_back_to_the_library(monkeypatch):
    class BrokenClient:
        def __init__(self, *args, **kwargs):
            raise ConnectionError("no internet")

    monkeypatch.setattr(topics, "GOOGLE_API_KEY", "fake-key")
    monkeypatch.setattr("google.genai.Client", BrokenClient)
    assert topics.suggest("pitch")["source"] == "library"


def test_model_output_is_checked_before_use():
    empty_debate = {
        "topic": "This house believes tests matter.",
        "talking_points": [],
        "plan": {"for": ["one"], "against": [], "tips": []},
    }
    assert not topics.is_usable("debate", empty_debate)
    assert not topics.is_usable("open", {"topic": "", "talking_points": ["a", "b"], "plan": {}})


def test_options_lists_every_format(client):
    names = [f["name"] for f in client.get("/api/topics/options").json()["formats"]]
    assert names == ["Open discussion", "Debate", "Mock interview", "Pitch", "Storytelling"]
