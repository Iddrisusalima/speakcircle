"""
Practice formats: what makes a SpeakCircle call more than "a room with a topic".

Each format has:
    - its own kind of prompt (a debate motion, a job to interview for, a pitch challenge...)
    - an agenda, so the group knows what to do minute by minute
    - roles, handed out when the host starts the call (For/Against, Candidate/Panel, speaking order)
    - a private role card for each person (your side's arguments, your panel questions...)

This file is pure logic: no database, no web. That makes it easy to read and to test.
"""

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Format:
    key: str
    name: str
    summary: str
    topic_label: str  # what the prompt is called in this format
    topic_noun: str  # short form for buttons: "Suggest another motion"
    topic_placeholder: str
    points_label: str  # what the list of questions is called
    points_public: bool  # False = only some roles may see the questions (e.g. the interview panel)
    agenda: tuple[str, ...]
    next_label: str = ""  # host button that rotates roles; empty = no roles


FORMATS: dict[str, Format] = {
    "open": Format(
        key="open",
        name="Open discussion",
        summary="Talk freely around one question, with follow-ups to go deeper.",
        topic_label="Topic",
        topic_noun="topic",
        topic_placeholder="e.g. What makes a great team leader?",
        points_label="Follow-up questions",
        points_public=True,
        agenda=(
            "The host reads the topic out loud.",
            "Everyone gives a first answer in about one minute.",
            "Use the follow-up questions to go deeper.",
            "Close: each person names one idea they heard from someone else.",
        ),
    ),
    "debate": Format(
        key="debate",
        name="Debate",
        summary="One motion, two sides. You are given For or Against, whatever you really think.",
        topic_label="Motion",
        topic_noun="motion",
        topic_placeholder="e.g. This house believes exams should be replaced by projects.",
        points_label="",
        points_public=False,
        agenda=(
            "Opening: one minute each, alternating For and Against.",
            "Rebuttal: answer one point the other side made.",
            "Open floor: anyone can respond to anyone.",
            "Closing: one sentence each on why your side won.",
        ),
        next_label="Swap sides",
    ),
    "interview": Format(
        key="interview",
        name="Mock interview",
        summary="One candidate, everyone else is the panel. Rotate so each person gets a turn.",
        topic_label="Role being interviewed for",
        topic_noun="role",
        topic_placeholder="e.g. Graduate trainee at a bank",
        points_label="Panel questions",
        points_public=False,
        agenda=(
            "The candidate introduces themselves in one minute.",
            "Each panelist asks one question from their card.",
            "The panel picks one answer and asks a follow-up.",
            "Feedback: each panelist names one strength and one thing to improve.",
            "The host moves to the next candidate.",
        ),
        next_label="Next candidate",
    ),
    "pitch": Format(
        key="pitch",
        name="Pitch",
        summary="Everyone pitches an idea in 90 seconds. Listeners ask one tough question each.",
        topic_label="Challenge",
        topic_noun="challenge",
        topic_placeholder="e.g. Pitch an app that helps market traders sell more.",
        points_label="Questions listeners can ask",
        points_public=True,
        agenda=(
            "Two minutes of silent preparation.",
            "Speakers pitch in order, 90 seconds each.",
            "After each pitch, listeners ask one question.",
            "Everyone votes for the most convincing pitch (not their own).",
        ),
        next_label="New speaking order",
    ),
    "story": Format(
        key="story",
        name="Storytelling",
        summary="Each person tells a short true story on the prompt. Listeners say what stayed with them.",
        topic_label="Story prompt",
        topic_noun="prompt",
        topic_placeholder="e.g. A time a stranger helped you",
        points_label="Questions to help you remember a story",
        points_public=True,
        agenda=(
            "One minute to think of your story.",
            "Storytellers speak in order, two minutes each.",
            "After each story, one listener says what stayed with them.",
            "Last round: ask one storyteller a question about their story.",
        ),
        next_label="New speaking order",
    ),
}

DEFAULT_FORMAT = "open"

# Used when a host wrote their own prompt, so there are no AI-written cards
GENERIC_CARDS = {
    "for": [
        "Lead with your strongest reason.",
        "Back it with a real example.",
        "Answer the best point from the other side.",
    ],
    "against": [
        "Lead with your strongest reason.",
        "Back it with a real example.",
        "Answer the best point from the other side.",
    ],
    "candidate": [
        "Answer with a real example: situation, what you did, the result.",
        "Pause before you answer; it looks confident, not slow.",
        "Finish by asking the panel one question.",
    ],
    "panel": [
        "Why do you want this role?",
        "Tell us about a time you solved a difficult problem.",
        "What would you do in your first month?",
    ],
    "speaker": ["Start with the problem, not your idea.", "Say who it helps and how.", "End with one clear ask."],
}


def format_json(fmt: Format) -> dict:
    return {
        "key": fmt.key,
        "name": fmt.name,
        "summary": fmt.summary,
        "topic_label": fmt.topic_label,
        "topic_noun": fmt.topic_noun,
        "topic_placeholder": fmt.topic_placeholder,
        "points_label": fmt.points_label,
        "agenda": list(fmt.agenda),
        "next_label": fmt.next_label,
    }


# ---------------------------------------------------------------
# Roles
#   Stored as short strings: "for", "against", "candidate", "panel", "speaker:2", or "" (no role)
# ---------------------------------------------------------------


def speaker_number(role: str) -> int:
    return int(role.split(":")[1]) if role.startswith("speaker:") else 0


def assign_roles(format_key: str, user_ids: list[int]) -> dict[int, str]:
    """Roles for everyone in the room when the call starts. Random, so nobody always goes first."""
    ids = list(user_ids)
    random.shuffle(ids)

    if format_key == "debate":
        return {uid: ("for" if i % 2 == 0 else "against") for i, uid in enumerate(ids)}
    if format_key == "interview":
        return {uid: ("candidate" if i == 0 else "panel") for i, uid in enumerate(ids)}
    if format_key in ("pitch", "story"):
        return {uid: f"speaker:{i + 1}" for i, uid in enumerate(ids)}
    return {uid: "" for uid in ids}


def role_for_newcomer(format_key: str, current_roles: list[str]) -> str:
    """Someone joins a call that has already started."""
    if format_key == "debate":
        return "for" if current_roles.count("for") <= current_roles.count("against") else "against"
    if format_key == "interview":
        return "panel" if "candidate" in current_roles else "candidate"
    if format_key in ("pitch", "story"):
        return f"speaker:{max([speaker_number(r) for r in current_roles] + [0]) + 1}"
    return ""


def next_roles(format_key: str, roles: dict[int, str], join_order: list[int]) -> dict[int, str]:
    """The host's rotate button: swap debate sides, pass the interview to the next person, reshuffle speakers."""
    if format_key == "debate":
        return {uid: ("against" if role == "for" else "for") for uid, role in roles.items()}

    if format_key == "interview":
        current = next((uid for uid, role in roles.items() if role == "candidate"), None)
        position = join_order.index(current) if current in join_order else -1
        new_candidate = join_order[(position + 1) % len(join_order)]
        return {uid: ("candidate" if uid == new_candidate else "panel") for uid in roles}

    return assign_roles(format_key, list(roles))


def role_label(format_key: str, role: str) -> str:
    if role.startswith("speaker:"):
        return f"{'Storyteller' if format_key == 'story' else 'Speaker'} {speaker_number(role)}"
    return {"for": "For", "against": "Against", "candidate": "Candidate", "panel": "Panel"}.get(role, "")


def role_card(format_key: str, role: str, topic: str, points: list[str], plan: dict) -> dict | None:
    """What only this person sees: their side's arguments, their panel questions, their turn."""
    if role == "for":
        return {"title": "You argue FOR the motion", "lines": plan.get("for") or GENERIC_CARDS["for"]}
    if role == "against":
        return {"title": "You argue AGAINST the motion", "lines": plan.get("against") or GENERIC_CARDS["against"]}
    if role == "candidate":
        return {"title": f"You are the candidate for: {topic}", "lines": plan.get("tips") or GENERIC_CARDS["candidate"]}
    if role == "panel":
        return {"title": "You are on the interview panel. Ask one of these:", "lines": points or GENERIC_CARDS["panel"]}
    if role.startswith("speaker:"):
        n = speaker_number(role)
        if format_key == "story":
            return {
                "title": f"You tell story number {n}",
                "lines": points
                or ["Pick a moment, not a whole life story.", "Say how you felt, not only what happened."],
            }
        return {"title": f"You pitch in position {n}", "lines": plan.get("tips") or GENERIC_CARDS["speaker"]}
    return None
