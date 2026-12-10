"""
Practice rooms: create, list, view, join, leave, start, rotate roles, new topic, end.

The rules, in one place:
    - A room moves one way only: waiting -> live -> ended.
    - Public rooms are listed for everyone. Private rooms are found only by their code.
    - A room can't hold more than max_people (2 to 6).
    - You are in at most one room at a time. Joining a new one takes you out of the old one.
    - If the host leaves, the room ends.
    - Browsers check in every few seconds. Anyone silent for 90 seconds is taken out.
    - Roles (debate sides, interview candidate, speaking order) are handed out when the call starts.
      Each person sees only their own role card; secret content never leaves the server.
"""

import json
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from src.auth import require_user
from src.config import CODE_LENGTH, MAX_ROOM_SIZE, MIN_ROOM_SIZE, PRESENCE_TIMEOUT_SECONDS
from src.database import Room, RoomMember, User, get_db, utc_now
from src.formats import (
    DEFAULT_FORMAT,
    FORMATS,
    assign_roles,
    format_json,
    next_roles,
    role_card,
    role_for_newcomer,
    role_label,
    speaker_number,
)
from src.topics import clean_list, suggest

router = APIRouter(prefix="/api/rooms", tags=["rooms"])

# No 0/O or 1/I/L, so codes are easy to read out loud and type
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


# ---------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------


def new_room_code(db: Session) -> str:
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if not db.query(Room).filter(Room.code == code).first():
            return code


def find_room(db: Session, code: str, lock: bool = False) -> Room:
    query = db.query(Room).filter(Room.code == code.strip().upper())
    if lock:
        # PostgreSQL locks this row until we commit, so two people can't take the last seat at once.
        # (SQLite ignores this; it only allows one writer at a time anyway.)
        query = query.with_for_update()
    room = query.first()
    if not room:
        raise HTTPException(404, "No room with that code. Check it and try again.")
    return room


def active_memberships(db: Session, room: Room) -> list[RoomMember]:
    return (
        db.query(RoomMember)
        .filter(RoomMember.room_id == room.id, RoomMember.left_at.is_(None))
        .order_by(RoomMember.joined_at, RoomMember.id)
        .all()
    )


def my_membership(db: Session, room: Room, user: User) -> RoomMember | None:
    return (
        db.query(RoomMember)
        .filter(RoomMember.room_id == room.id, RoomMember.user_id == user.id, RoomMember.left_at.is_(None))
        .first()
    )


def end_room(db: Session, room: Room):
    now = utc_now()
    room.status = "ended"
    room.ended_at = now
    for member in active_memberships(db, room):
        member.left_at = now


def leave_room(db: Session, room: Room, membership: RoomMember):
    if room.host_id == membership.user_id:
        end_room(db, room)
    else:
        membership.left_at = utc_now()


def leave_other_rooms(db: Session, user: User, keep_room_id: int | None = None):
    """You are in one room at a time: take the user out of every other room they're in."""
    others = (
        db.query(RoomMember)
        .filter(RoomMember.user_id == user.id, RoomMember.left_at.is_(None), RoomMember.room_id != keep_room_id)
        .all()
    )
    for membership in others:
        leave_room(db, db.get(Room, membership.room_id), membership)


def sweep_inactive(db: Session):
    """Take out anyone whose browser stopped checking in (closed tab, lost connection)."""
    cutoff = utc_now() - timedelta(seconds=PRESENCE_TIMEOUT_SECONDS)
    stale = db.query(RoomMember).filter(RoomMember.left_at.is_(None), RoomMember.last_seen < cutoff).all()
    for membership in stale:
        if membership.left_at is None:  # may already be out, if their host left earlier in this loop
            leave_room(db, db.get(Room, membership.room_id), membership)
    db.commit()


def require_host(room: Room, user: User):
    if room.host_id != user.id:
        raise HTTPException(403, "Only the host can do that.")


def room_json(db: Session, room: Room, user: User) -> dict:
    fmt = FORMATS[room.format]
    members = active_memberships(db, room)
    if room.format in ("pitch", "story") and room.status == "live":
        members.sort(key=lambda m: speaker_number(m.role) or 99)  # show the speaking order

    names = dict(db.query(User.id, User.name).filter(User.id.in_([m.user_id for m in members] + [room.host_id])))
    points = json.loads(room.talking_points or "[]")
    mine = next((m for m in members if m.user_id == user.id), None)
    my_role = mine.role if mine else ""

    return {
        "code": room.code,
        "title": room.title,
        "format": format_json(fmt),
        "topic": room.topic,
        # Interview questions are for the panel only, so they come through the role card instead
        "talking_points": points if fmt.points_public else [],
        "topic_mode": room.topic_mode,
        "visibility": room.visibility,
        "max_people": room.max_people,
        "status": room.status,
        "host": {"id": room.host_id, "name": names[room.host_id]},
        "members": [
            {
                "id": m.user_id,
                "name": names[m.user_id],
                "is_host": m.user_id == room.host_id,
                "role": role_label(room.format, m.role),
            }
            for m in members
        ],
        "member_count": len(members),
        "is_full": len(members) >= room.max_people,
        "is_host": room.host_id == user.id,
        "is_member": mine is not None,
        "role_card": role_card(room.format, my_role, room.topic, points, json.loads(room.plan or "{}")),
    }


def set_content(room: Room, content: dict):
    room.topic = content["topic"]
    room.talking_points = json.dumps(content["talking_points"])
    room.plan = json.dumps(content["plan"])


# ---------------------------------------------------------------
# Routes
# ---------------------------------------------------------------


class CreateRoomBody(BaseModel):
    title: str
    format: str = DEFAULT_FORMAT  # open, debate, interview, pitch, story
    visibility: str  # "public" or "private"
    max_people: int  # 2 to 6
    topic_mode: str  # "ai" (we suggest) or "host" (host writes the prompt)
    topic: str = ""
    talking_points: list[str] = []
    plan: dict[str, list[str]] = {}  # from a previewed suggestion: {"for", "against", "tips"}
    category: str | None = None  # used when topic_mode is "ai" and nothing was previewed


@router.post("")
def create_room(body: CreateRoomBody, user: User = Depends(require_user), db: Session = Depends(get_db)):
    title = body.title.strip()
    content = {
        "topic": body.topic.strip(),
        "talking_points": clean_list(body.talking_points),
        "plan": {key: clean_list(body.plan.get(key)) for key in ("for", "against", "tips")},
    }

    if not 3 <= len(title) <= 80:
        raise HTTPException(400, "Give your call a title of 3 to 80 characters.")
    if body.format not in FORMATS:
        raise HTTPException(400, "Choose a practice format.")
    if body.visibility not in ("public", "private"):
        raise HTTPException(400, "Choose public or private.")
    if not MIN_ROOM_SIZE <= body.max_people <= MAX_ROOM_SIZE:
        raise HTTPException(400, f"A call can have {MIN_ROOM_SIZE} to {MAX_ROOM_SIZE} people.")
    if body.topic_mode not in ("ai", "host"):
        raise HTTPException(400, "Choose who sets the topic.")
    if body.topic_mode == "ai" and not content["topic"]:
        content = suggest(body.format, body.category)  # the host didn't preview one: make it now
    if not 3 <= len(content["topic"]) <= 300:
        raise HTTPException(400, f"Add a {FORMATS[body.format].topic_label.lower()} for the group.")

    leave_other_rooms(db, user)

    room = Room(
        code=new_room_code(db),
        title=title,
        format=body.format,
        topic_mode=body.topic_mode,
        visibility=body.visibility,
        max_people=body.max_people,
        host_id=user.id,
    )
    set_content(room, content)
    db.add(room)
    db.flush()  # gives the room its id, so the host can be added as the first member
    db.add(RoomMember(room_id=room.id, user_id=user.id))
    db.commit()
    return room_json(db, room, user)


@router.get("/public")
def public_rooms(user: User = Depends(require_user), db: Session = Depends(get_db)):
    """Public rooms you can join right now, newest first."""
    sweep_inactive(db)
    rooms = (
        db.query(Room)
        .filter(Room.visibility == "public", Room.status != "ended")
        .order_by(Room.created_at.desc())
        .limit(30)
        .all()
    )
    listing = []
    for room in rooms:
        info = room_json(db, room, user)
        listing.append(
            {
                key: info[key]
                for key in (
                    "code",
                    "title",
                    "format",
                    "topic",
                    "status",
                    "max_people",
                    "member_count",
                    "is_full",
                    "host",
                )
            }
        )
    return {"rooms": listing}


@router.get("/current")
def current_room(user: User = Depends(require_user), db: Session = Depends(get_db)):
    """The room you're in, if any (so the page can bring you back after a refresh)."""
    sweep_inactive(db)
    membership = db.query(RoomMember).filter(RoomMember.user_id == user.id, RoomMember.left_at.is_(None)).first()
    return {"code": db.get(Room, membership.room_id).code if membership else None}


@router.get("/{code}")
def view_room(code: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """Room details. The page calls this every few seconds; for members it also counts as checking in."""
    sweep_inactive(db)
    room = find_room(db, code)
    membership = my_membership(db, room, user)
    if membership:
        membership.last_seen = utc_now()
        db.commit()
    return room_json(db, room, user)


@router.post("/{code}/join")
def join_room(code: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    sweep_inactive(db)
    room = find_room(db, code, lock=True)

    if room.status == "ended":
        raise HTTPException(409, "This call has ended.")
    if my_membership(db, room, user):
        return room_json(db, room, user)  # already in: joining twice is harmless
    members = active_memberships(db, room)
    if len(members) >= room.max_people:
        raise HTTPException(409, "This call is full.")

    leave_other_rooms(db, user, keep_room_id=room.id)
    role = role_for_newcomer(room.format, [m.role for m in members]) if room.status == "live" else ""
    db.add(RoomMember(room_id=room.id, user_id=user.id, role=role))
    db.commit()
    return room_json(db, room, user)


@router.post("/{code}/leave")
def leave(code: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    room = find_room(db, code)
    membership = my_membership(db, room, user)
    if membership:
        leave_room(db, room, membership)
        db.commit()
    return {"ok": True}


@router.post("/{code}/start")
def start_room(code: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    sweep_inactive(db)
    room = find_room(db, code)
    require_host(room, user)

    if room.status != "waiting":
        raise HTTPException(409, "This call has already started or ended.")
    members = active_memberships(db, room)
    if len(members) < MIN_ROOM_SIZE:
        raise HTTPException(409, "Wait for at least one more person to join.")

    roles = assign_roles(room.format, [m.user_id for m in members])
    for member in members:
        member.role = roles[member.user_id]
    room.status = "live"
    room.started_at = utc_now()
    db.commit()
    return room_json(db, room, user)


@router.post("/{code}/roles/next")
def rotate_roles(code: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """Host only: swap debate sides, pass the interview to the next candidate, or reshuffle speakers."""
    room = find_room(db, code)
    require_host(room, user)
    if room.status != "live":
        raise HTTPException(409, "Roles can only change while the call is live.")
    if not FORMATS[room.format].next_label:
        raise HTTPException(409, "This format has no roles.")

    members = active_memberships(db, room)
    roles = next_roles(room.format, {m.user_id: m.role for m in members}, [m.user_id for m in members])
    for member in members:
        member.role = roles[member.user_id]
    db.commit()
    return room_json(db, room, user)


class NewTopicBody(BaseModel):
    category: str | None = None


@router.post("/{code}/topic")
def new_topic(code: str, body: NewTopicBody, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """Host only: swap in a fresh suggestion (everyone sees it on their next check-in)."""
    room = find_room(db, code)
    require_host(room, user)
    if room.status == "ended":
        raise HTTPException(409, "This call has ended.")

    set_content(room, suggest(room.format, body.category, avoid=room.topic))
    room.topic_mode = "ai"
    db.commit()
    return room_json(db, room, user)


@router.post("/{code}/end")
def end(code: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    room = find_room(db, code)
    require_host(room, user)
    if room.status != "ended":
        end_room(db, room)
        db.commit()
    return room_json(db, room, user)
