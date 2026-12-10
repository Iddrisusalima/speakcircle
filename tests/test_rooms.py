"""Room rules: codes, visibility, size limit, host powers, presence, formats and secret role cards."""

from datetime import timedelta

from src.database import RoomMember, SessionLocal, User, utc_now
from src.rooms import CODE_ALPHABET


def join(client, code, who):
    return client.post(f"/api/rooms/{code}/join", headers=who)


def view(client, code, who):
    return client.get(f"/api/rooms/{code}", headers=who).json()


# ---------- Creating ----------


def test_new_room_gets_a_readable_code_and_the_host_inside(make_user, make_room):
    room = make_room(make_user("Azima"))
    assert len(room["code"]) == 6
    assert set(room["code"]) <= set(CODE_ALPHABET)
    assert room["status"] == "waiting"
    assert room["member_count"] == 1 and room["is_host"]


def test_ai_room_without_a_typed_topic_gets_one(make_user, make_room):
    room = make_room(make_user("Azima"), topic_mode="ai", format="story")
    assert room["topic"]


def test_room_validation(client, make_user):
    host = make_user("Azima")
    base = {"title": "Practice call", "visibility": "public", "max_people": 4, "topic_mode": "ai"}
    bad_bodies = [
        {**base, "title": "Hi"},
        {**base, "max_people": 1},
        {**base, "max_people": 7},
        {**base, "visibility": "secret"},
        {**base, "format": "karaoke"},
        {**base, "topic_mode": "host", "topic": ""},
    ]
    for body in bad_bodies:
        assert client.post("/api/rooms", headers=host, json=body).status_code == 400, body


# ---------- Joining ----------


def test_private_rooms_are_not_listed_but_can_be_joined_by_code(client, make_user, make_room):
    host, guest = make_user("Azima"), make_user("Kofi")
    room = make_room(host, visibility="private")
    assert client.get("/api/rooms/public", headers=guest).json()["rooms"] == []
    assert join(client, room["code"].lower(), guest).status_code == 200


def test_public_rooms_are_listed(client, make_user, make_room):
    make_room(make_user("Azima"), title="Morning chat")
    listing = client.get("/api/rooms/public", headers=make_user("Kofi")).json()["rooms"]
    assert [r["title"] for r in listing] == ["Morning chat"]


def test_full_room_refuses_more_people(client, make_user, make_room):
    room = make_room(make_user("Azima"), max_people=2)
    assert join(client, room["code"], make_user("Kofi")).status_code == 200
    assert join(client, room["code"], make_user("Esi")).status_code == 409


def test_wrong_code_is_a_clear_404(client, make_user):
    assert join(client, "ZZZZZZ", make_user("Kofi")).status_code == 404


def test_you_are_in_one_room_at_a_time(client, make_user, make_room):
    kofi = make_user("Kofi")
    first, second = make_room(make_user("Azima")), make_room(make_user("Esi"))
    join(client, first["code"], kofi)
    join(client, second["code"], kofi)
    assert view(client, first["code"], kofi)["is_member"] is False
    assert view(client, second["code"], kofi)["is_member"] is True


# ---------- Host powers ----------


def test_only_the_host_can_start_and_only_with_two_people(client, make_user, make_room):
    host, guest = make_user("Azima"), make_user("Kofi")
    room = make_room(host)
    assert client.post(f"/api/rooms/{room['code']}/start", headers=host).status_code == 409  # alone
    join(client, room["code"], guest)
    assert client.post(f"/api/rooms/{room['code']}/start", headers=guest).status_code == 403  # not host
    assert client.post(f"/api/rooms/{room['code']}/start", headers=host).json()["status"] == "live"


def test_host_leaving_ends_the_room(client, make_user, make_room):
    host, guest = make_user("Azima"), make_user("Kofi")
    room = make_room(host)
    join(client, room["code"], guest)
    client.post(f"/api/rooms/{room['code']}/leave", headers=host)
    assert view(client, room["code"], guest)["status"] == "ended"
    assert join(client, room["code"], make_user("Esi")).status_code == 409


def test_silent_members_are_removed_after_the_timeout(client, make_user, make_room):
    host, guest = make_user("Azima"), make_user("Kofi")
    room = make_room(host)
    join(client, room["code"], guest)

    with SessionLocal() as db:  # Kofi's browser stopped checking in two minutes ago
        kofi_id = db.query(User).filter_by(name="Kofi").one().id
        db.query(RoomMember).filter_by(user_id=kofi_id).update({"last_seen": utc_now() - timedelta(minutes=2)})
        db.commit()

    assert view(client, room["code"], host)["member_count"] == 1


# ---------- Formats and role cards ----------


def start_with(client, make_user, make_room, fmt, people=3, seats=None):
    host = make_user("Host")
    room = make_room(host, format=fmt, max_people=seats or people)
    others = [make_user(f"Guest{i}") for i in range(people - 1)]
    for guest in others:
        join(client, room["code"], guest)
    client.post(f"/api/rooms/{room['code']}/start", headers=host)
    return room["code"], host, [host, *others]


def test_roles_are_handed_out_at_start_not_before(client, make_user, make_room):
    host = make_user("Host")
    room = make_room(host, format="debate")
    assert room["role_card"] is None
    join(client, room["code"], make_user("Guest"))
    started = client.post(f"/api/rooms/{room['code']}/start", headers=host).json()
    assert started["role_card"]["title"].startswith("You argue")


def test_interview_questions_never_reach_the_candidate(client, make_user, make_room):
    code, _, everyone = start_with(client, make_user, make_room, "interview")
    views = [view(client, code, person) for person in everyone]
    candidate = [v for v in views if v["role_card"]["title"].startswith("You are the candidate")]
    panel = [v for v in views if v["role_card"]["title"].startswith("You are on the interview panel")]

    assert len(candidate) == 1 and len(panel) == 2
    assert candidate[0]["talking_points"] == []  # the room itself does not leak them either
    panel_questions = set(panel[0]["role_card"]["lines"])
    assert not panel_questions & set(candidate[0]["role_card"]["lines"])


def test_debate_sides_see_different_arguments(client, make_user, make_room):
    code, _, everyone = start_with(client, make_user, make_room, "debate", people=2)
    cards = [view(client, code, person)["role_card"] for person in everyone]
    assert {c["title"] for c in cards} == {"You argue FOR the motion", "You argue AGAINST the motion"}
    assert cards[0]["lines"] != cards[1]["lines"]


def test_late_joiner_gets_a_role(client, make_user, make_room):
    code, _, _ = start_with(client, make_user, make_room, "pitch", people=2, seats=3)
    late = make_user("Late")
    assert client.post(f"/api/rooms/{code}/join", headers=late).status_code == 200
    assert view(client, code, late)["role_card"]["title"] == "You pitch in position 3"


def test_rotating_roles(client, make_user, make_room):
    code, host, everyone = start_with(client, make_user, make_room, "debate", people=2)
    before = view(client, code, host)["role_card"]["title"]
    assert client.post(f"/api/rooms/{code}/roles/next", headers=everyone[1]).status_code == 403
    after = client.post(f"/api/rooms/{code}/roles/next", headers=host).json()["role_card"]["title"]
    assert before != after


def test_open_discussion_has_nothing_to_rotate(client, make_user, make_room):
    code, host, _ = start_with(client, make_user, make_room, "open", people=2)
    assert client.post(f"/api/rooms/{code}/roles/next", headers=host).status_code == 409


def test_host_can_swap_the_topic(client, make_user, make_room):
    host = make_user("Host")
    room = make_room(host, format="story")
    updated = client.post(f"/api/rooms/{room['code']}/topic", headers=host, json={}).json()
    assert updated["topic"] != room["topic"]
