"""Role logic in src/formats.py. Pure functions: no server, no database."""

from src.formats import (
    FORMATS,
    GENERIC_CARDS,
    assign_roles,
    next_roles,
    role_card,
    role_for_newcomer,
    role_label,
)

PEOPLE = [1, 2, 3, 4, 5]


def test_every_format_has_an_agenda_and_labels():
    for fmt in FORMATS.values():
        assert fmt.agenda, fmt.key
        assert fmt.topic_label and fmt.topic_noun, fmt.key


def test_debate_sides_are_balanced():
    roles = assign_roles("debate", PEOPLE)
    values = list(roles.values())
    assert abs(values.count("for") - values.count("against")) <= 1
    assert set(roles) == set(PEOPLE)


def test_interview_has_exactly_one_candidate():
    roles = assign_roles("interview", PEOPLE)
    assert list(roles.values()).count("candidate") == 1
    assert list(roles.values()).count("panel") == 4


def test_pitch_gives_everyone_a_unique_speaking_position():
    roles = assign_roles("pitch", PEOPLE)
    assert sorted(roles.values()) == [f"speaker:{n}" for n in range(1, 6)]


def test_open_discussion_has_no_roles():
    assert set(assign_roles("open", PEOPLE).values()) == {""}


def test_late_joiner_goes_to_the_smaller_debate_side():
    assert role_for_newcomer("debate", ["for", "for", "against"]) == "against"
    assert role_for_newcomer("debate", ["for", "against"]) == "for"


def test_late_joiner_takes_the_next_speaking_position():
    assert role_for_newcomer("story", ["speaker:1", "speaker:3", "speaker:2"]) == "speaker:4"


def test_swap_sides_flips_every_debater():
    swapped = next_roles("debate", {1: "for", 2: "against"}, [1, 2])
    assert swapped == {1: "against", 2: "for"}


def test_next_candidate_gives_everyone_a_turn():
    roles = {1: "candidate", 2: "panel", 3: "panel"}
    candidates = []
    for _ in range(3):
        roles = next_roles("interview", roles, [1, 2, 3])
        candidates.append(next(uid for uid, role in roles.items() if role == "candidate"))
    assert candidates == [2, 3, 1]


def test_role_labels_are_readable():
    assert role_label("debate", "for") == "For"
    assert role_label("pitch", "speaker:2") == "Speaker 2"
    assert role_label("story", "speaker:2") == "Storyteller 2"
    assert role_label("open", "") == ""


def test_each_debate_side_sees_only_its_own_arguments():
    plan = {"for": ["pro point"], "against": ["con point"], "tips": []}
    assert role_card("debate", "for", "Motion", [], plan)["lines"] == ["pro point"]
    assert role_card("debate", "against", "Motion", [], plan)["lines"] == ["con point"]


def test_host_written_prompts_still_get_useful_cards():
    card = role_card("debate", "for", "A motion the host typed", [], {})
    assert card["lines"] == GENERIC_CARDS["for"]


def test_no_card_without_a_role():
    assert role_card("debate", "", "Motion", [], {}) is None
