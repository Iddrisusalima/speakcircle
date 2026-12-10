"""
Content for a call: the prompt, its questions, and the private role cards.

    suggest("debate", "Technology")
    -> {
         "format": "debate",
         "topic": "This house believes ...",
         "talking_points": [...],                       # follow-ups / panel questions / listener questions
         "plan": {"for": [...], "against": [...], "tips": [...]},   # role-card content
         "source": "ai" | "library",
       }

Gemini writes fresh content when a key is set. If there is no key, Gemini is busy,
or its answer is not usable, we fall back to the built-in library, so the button always works.
"""

import json
import logging
import random

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.auth import require_user
from src.config import GEMINI_MODEL, GOOGLE_API_KEY
from src.formats import DEFAULT_FORMAT, FORMATS, format_json

log = logging.getLogger("speakcircle.topics")

router = APIRouter(prefix="/api/topics", tags=["topics"])

CATEGORIES = ["Everyday life", "Work and career", "Technology", "Education", "Society", "Fun and creative"]


# ---------------------------------------------------------------
# Built-in library: one list per format
# ---------------------------------------------------------------


def item(topic, points=(), for_=(), against=(), tips=(), category=None):
    return {
        "topic": topic,
        "talking_points": list(points),
        "plan": {"for": list(for_), "against": list(against), "tips": list(tips)},
        "category": category,
    }


LIBRARY = {
    "open": [
        item(
            "Is it better to live in a big city or a small town?",
            [
                "What would you miss most about where you live now?",
                "How do your surroundings shape your habits?",
                "Where do you see yourself in ten years?",
            ],
            category="Everyday life",
        ),
        item(
            "What makes a good friend?",
            [
                "Share a time a friend really showed up for you.",
                "Can you be friends with someone you disagree with?",
                "Has social media changed friendship?",
            ],
            category="Everyday life",
        ),
        item(
            "Should you follow your passion or follow the money?",
            [
                "Have you ever turned down an opportunity?",
                "Can a passion become boring when it is your job?",
                "What does success mean to you?",
            ],
            category="Work and career",
        ),
        item(
            "How do you speak up in a meeting full of senior people?",
            [
                "Describe a time you stayed quiet and regretted it.",
                "What helps you feel confident before speaking?",
                "How should leaders make room for quieter voices?",
            ],
            category="Work and career",
        ),
        item(
            "Mobile money changed Africa. What should technology fix next?",
            [
                "What everyday problem annoys you most?",
                "Who should build the solution: governments or startups?",
                "Would you start a tech business?",
            ],
            category="Technology",
        ),
        item(
            "Is social media making us more connected or more lonely?",
            [
                "What app could you never delete, and why?",
                "Have you ever taken a break from social media?",
                "How do you decide what to believe online?",
            ],
            category="Technology",
        ),
        item(
            "Should public speaking be taught in every school?",
            [
                "When did you first speak in front of a crowd?",
                "Is confidence learned or natural?",
                "What makes a speaker worth listening to?",
            ],
            category="Education",
        ),
        item(
            "What does it take to be a good leader?",
            [
                "Name a leader you admire and say why.",
                "Can a leader be liked and respected at the same time?",
                "Are leaders born or made?",
            ],
            category="Society",
        ),
        item(
            "You have one year off and enough money. What do you do?",
            ["Where would you go first?", "What skill would you learn?", "Would you come back to the same life?"],
            category="Fun and creative",
        ),
    ],
    "debate": [
        item(
            "This house believes university education should be free for everyone.",
            for_=[
                "Talent is everywhere; money should not decide who studies.",
                "Graduates pay back through taxes and jobs.",
                "Free education reduces inequality between regions.",
            ],
            against=[
                "Someone still pays: free for students means costly for taxpayers.",
                "Free places can lower quality if funding is thin.",
                "Money could do more in primary schools.",
            ],
            category="Education",
        ),
        item(
            "This house believes remote work is better than working in an office.",
            for_=[
                "No commute means more time and less stress.",
                "Companies can hire the best people anywhere.",
                "Results matter more than being seen at a desk.",
            ],
            against=[
                "New staff learn fastest next to experienced colleagues.",
                "Trust and friendships grow face to face.",
                "Home is not a good workplace for everyone.",
            ],
            category="Work and career",
        ),
        item(
            "This house would ban smartphones in secondary schools.",
            for_=[
                "Students focus better without notifications.",
                "It reduces bullying and pressure from social media.",
                "Breaks become time to talk to real people.",
            ],
            against=[
                "Phones are learning tools and safety tools.",
                "Schools should teach responsible use, not hide the problem.",
                "Bans are hard to enforce fairly.",
            ],
            category="Technology",
        ),
        item(
            "This house believes social media does more harm than good.",
            for_=[
                "It is designed to be addictive.",
                "False news spreads faster than corrections.",
                "Constant comparison hurts self-esteem.",
            ],
            against=[
                "Small businesses reach customers for free.",
                "It gives a voice to people traditional media ignored.",
                "It keeps families in different countries close.",
            ],
            category="Society",
        ),
        item(
            "This house believes leaders are made, not born.",
            for_=[
                "Skills like speaking and deciding can be practised.",
                "Many great leaders were shy as children.",
                "Mentors and experience shape leaders.",
            ],
            against=[
                "Some people naturally draw others in.",
                "Temperament under pressure is hard to teach.",
                "Training only polishes what is already there.",
            ],
            category="Society",
        ),
    ],
    "interview": [
        item(
            "Graduate trainee at a commercial bank",
            [
                "Why banking, and why us?",
                "Tell us about a time you worked with numbers under pressure.",
                "How would you explain a loan to a customer who is nervous about borrowing?",
                "Describe a time you disagreed with a team member.",
                "Where do you see yourself in five years?",
            ],
            tips=[
                "Know one fact about the bank before you start.",
                "Use real examples: situation, action, result.",
                "Smile and slow down; nerves make people speak fast.",
            ],
            category="Work and career",
        ),
        item(
            "Junior software developer at a startup",
            [
                "Walk us through a project you built.",
                "Tell us about a bug that took you a long time to fix.",
                "How do you learn a new technology quickly?",
                "What would you do if you disagreed with a technical decision?",
                "Why a startup instead of a big company?",
            ],
            tips=[
                "Explain your project to a non-technical person first.",
                "It is fine to say what you do not know yet.",
                "Show curiosity: ask about the team's biggest challenge.",
            ],
            category="Technology",
        ),
        item(
            "Teaching assistant at a secondary school",
            [
                "Why do you want to work with young people?",
                "How would you help a student who has stopped trying?",
                "Tell us about a time you explained something difficult.",
                "How would you handle a noisy class?",
                "What makes a lesson memorable?",
            ],
            tips=[
                "Share a teacher who influenced you.",
                "Give practical examples, not theories.",
                "Show patience in how you speak.",
            ],
            category="Education",
        ),
        item(
            "Customer service lead at a telecom company",
            [
                "Tell us about a time you calmed down an angry customer.",
                "How do you handle a problem you cannot solve right away?",
                "How would you motivate a tired team at the end of a long day?",
                "What does great service mean to you?",
                "Why should we choose you?",
            ],
            tips=[
                "Show empathy in your examples.",
                "Keep answers to about one minute.",
                "End answers with what you learned.",
            ],
            category="Work and career",
        ),
    ],
    "pitch": [
        item(
            "Pitch an app that helps market traders sell more.",
            [
                "How will traders hear about it?",
                "Why would they pay for it?",
                "What happens when there is no internet?",
            ],
            tips=["Open with a trader's real problem.", "Say who pays and why.", "Finish with one clear ask."],
            category="Technology",
        ),
        item(
            "Pitch a way to reduce plastic waste in your city.",
            ["Who pays for it?", "How will you get people to change habits?", "How will you know it worked?"],
            tips=[
                "Start with a number or a picture people can imagine.",
                "Keep it to one idea.",
                "Say what you need to start.",
            ],
            category="Society",
        ),
        item(
            "Pitch a club or society your school or office is missing.",
            ["Who will run it?", "How often will it meet?", "Why has nobody started it yet?"],
            tips=["Say who it is for.", "Describe the first meeting.", "Invite the listeners to join."],
            category="Education",
        ),
        item(
            "Pitch yourself for your dream job in 90 seconds.",
            ["What is your biggest weakness for this job?", "What have you already done towards it?", "Why now?"],
            tips=[
                "Lead with what you can do, not your life story.",
                "Give one proof: a project, a result, a number.",
                "End with the job you want.",
            ],
            category="Work and career",
        ),
    ],
    "story": [
        item(
            "A time a stranger helped you",
            [
                "Where were you, and what did you need?",
                "What did the stranger do?",
                "Did it change how you treat strangers?",
            ],
        ),
        item(
            "The best advice you ever ignored",
            ["Who gave you the advice?", "Why did you ignore it?", "What happened next?"],
        ),
        item(
            "A moment you felt really proud", ["What had you worked for?", "Who was there?", "How did you celebrate?"]
        ),
        item(
            "A time you had to speak up", ["What made it hard to speak?", "What did you say?", "How did people react?"]
        ),
        item("Your first day somewhere new", ["Where was it?", "Who did you meet first?", "What surprised you?"]),
    ],
}


def from_library(format_key: str, category: str | None, avoid: str = "") -> dict:
    pool = LIBRARY[format_key]
    matching = [entry for entry in pool if entry["category"] == category] or pool
    choices = [entry for entry in matching if entry["topic"] != avoid] or matching
    entry = random.choice(choices)
    return {
        "format": format_key,
        "topic": entry["topic"],
        "talking_points": list(entry["talking_points"]),
        "plan": {key: list(value) for key, value in entry["plan"].items()},
        "source": "library",
    }


# ---------------------------------------------------------------
# Gemini
# ---------------------------------------------------------------

LIST = {"type": "array", "items": {"type": "string"}}

# One schema for every format; the instructions say which fields to fill
CONTENT_SCHEMA = {
    "type": "object",
    "properties": {
        "topic": {"type": "string"},
        "talking_points": LIST,
        "for_points": LIST,
        "against_points": LIST,
        "tips": LIST,
    },
    "required": ["topic", "talking_points", "for_points", "against_points", "tips"],
}

INSTRUCTIONS = {
    "open": "topic: one open question people can have different opinions on, under 20 words. "
    "talking_points: exactly 3 follow-up questions that invite personal stories and opinions. "
    "Leave for_points, against_points and tips empty.",
    "debate": "topic: a debate motion starting with 'This house believes' or 'This house would', under 20 words, "
    "balanced so either side can win. for_points: 3 short arguments for the motion. "
    "against_points: 3 short arguments against it. Leave talking_points and tips empty.",
    "interview": "topic: a realistic entry-level job and type of organisation, under 10 words. "
    "talking_points: 5 questions an interview panel would ask: motivation, a 'tell us about a time' "
    "question, a problem-solving question, teamwork, and a closing question. "
    "tips: 3 short tips for the candidate. Leave for_points and against_points empty.",
    "pitch": "topic: a pitch challenge starting with 'Pitch', about a real everyday problem, under 20 words. "
    "talking_points: 3 tough but fair questions listeners can ask after a pitch. "
    "tips: 3 tips for a strong 90-second pitch. Leave for_points and against_points empty.",
    "story": "topic: a short storytelling prompt about a personal experience, under 10 words, "
    "for example 'A time a stranger helped you'. talking_points: 3 short questions that help "
    "someone remember and shape their story. Leave for_points, against_points and tips empty.",
}

PROMPT = """You write material for SpeakCircle, where small groups (2 to 6 people) practise
speaking in a live voice call of about 15 minutes.

Format: {format_name} - {format_summary}
Category: {category}
Do not repeat this prompt: {avoid}

{instructions}

Everything must be friendly for people from many cultures: nothing graphic, no political
parties, no religion. Each list item is one short sentence, under 15 words.

Example of a good answer:
{example}
"""


def clean_list(values, limit=5) -> list[str]:
    return [str(v).strip()[:200] for v in (values or []) if str(v).strip()][:limit]


def is_usable(format_key: str, content: dict) -> bool:
    """Never trust model output blindly: each format needs its own fields filled."""
    if not 3 <= len(content["topic"]) <= 300:
        return False
    plan = content["plan"]
    if format_key == "debate":
        return len(plan["for"]) >= 2 and len(plan["against"]) >= 2
    if format_key == "interview":
        return len(content["talking_points"]) >= 3
    return len(content["talking_points"]) >= 2


def from_gemini(format_key: str, category: str | None, avoid: str = "") -> dict | None:
    """Returns content from Gemini, or None if anything goes wrong."""
    if not GOOGLE_API_KEY:
        return None

    fmt = FORMATS[format_key]
    example = from_library(format_key, category)
    example_json = {
        "topic": example["topic"],
        "talking_points": example["talking_points"],
        "for_points": example["plan"]["for"],
        "against_points": example["plan"]["against"],
        "tips": example["plan"]["tips"],
    }

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=GOOGLE_API_KEY, http_options=types.HttpOptions(timeout=15_000))
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=PROMPT.format(
                format_name=fmt.name,
                format_summary=fmt.summary,
                category=category or "any",
                avoid=avoid or "(none)",
                instructions=INSTRUCTIONS[format_key],
                example=json.dumps(example_json),
            ),
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_json_schema=CONTENT_SCHEMA,
                temperature=1.0,  # higher = more variety between clicks
            ),
        )
        data = json.loads(response.text)
    except Exception as error:  # no network, quota used up, model busy, bad JSON...
        log.warning("Gemini content failed, using the library: %s", error)
        return None

    content = {
        "format": format_key,
        "topic": str(data.get("topic", "")).strip(),
        "talking_points": clean_list(data.get("talking_points")),
        "plan": {
            "for": clean_list(data.get("for_points")),
            "against": clean_list(data.get("against_points")),
            "tips": clean_list(data.get("tips")),
        },
        "source": "ai",
    }
    return content if is_usable(format_key, content) else None


def suggest(format_key: str = DEFAULT_FORMAT, category: str | None = None, avoid: str = "") -> dict:
    if format_key not in FORMATS:
        format_key = DEFAULT_FORMAT
    if category not in CATEGORIES:
        category = None
    return from_gemini(format_key, category, avoid) or from_library(format_key, category, avoid)


# ---------------------------------------------------------------
# Routes
# ---------------------------------------------------------------


class SuggestBody(BaseModel):
    format: str = DEFAULT_FORMAT
    category: str | None = None
    avoid: str = ""  # the prompt on screen now, so "another one" gives something new


@router.get("/options")
def options():
    """Everything the host form needs: the formats and the categories."""
    return {"formats": [format_json(f) for f in FORMATS.values()], "categories": CATEGORIES}


@router.post("/suggest")
def suggest_route(body: SuggestBody, user=Depends(require_user)):
    return suggest(body.format, body.category, body.avoid)
