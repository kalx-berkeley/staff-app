"""
Linked callers: on-air winners' phone numbers confirmed to be one person.

A caller who gives a different phone number each time could get around a
venue's win frequency limit. Promotions admins link those numbers into one
caller (`OnAirCaller`) in Promotions → Admin, and the limit check then looks
at wins on every one of them (`linked_phones`). Suggestions come from the same
similar-name grouping as KALX Staff Analytics (`caller_names`), and from
caller ID: winners who called the studio from the same number, or from
another winner's number (docs/pass-giveaway/specs/caller-id/plan.md, decision
19). A suggestion can be dismissed ("not the same person", stored as pairs of
numbers) or its name marked too common to suggest. Design:
docs/pass-giveaway/specs/linked-callers/plan.md.

Phone numbers are stored as `on_air_winners` stores them (digits only).
Comparisons go through `tracking_service.normalize_phone`, which also drops a
leading US 1, so analytics (which uses that form) agrees with this module.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from itertools import combinations
from typing import Iterable, Optional, Protocol

from sqlalchemy.orm import Session, selectinload

from app.common.areas import PASS_GIVEAWAY_AREA
from app.common.services import audit_service
from app.common.services.tracking_service import normalize_person_name
from app.common.services.tracking_service import normalize_phone as phone_key
from app.models.on_air_caller import (
    CommonCallerName,
    DismissedCallerPair,
    OnAirCaller,
    OnAirCallerPhone,
)
from app.models.on_air_winner import OnAirWinner
from app.models.promoter import Promoter
from app.models.venue import Venue
from app.pass_giveaway.services.caller_names import group_similar_names, is_same_caller_name

LINKED = "linked"
PARTLY_LINKED = "partly_linked"
DISMISSED = "dismissed"
COMMON = "common"
UNREVIEWED = "unreviewed"

STATUS_LABELS = {
    LINKED: "Linked",
    PARTLY_LINKED: "Partly linked",
    DISMISSED: "Dismissed",
    COMMON: "Common name",
    UNREVIEWED: "Unreviewed",
}

# A suggestion with one of these statuses needs no more review
RESOLVED = frozenset({LINKED, DISMISSED, COMMON})

SEARCH_LIMIT = 25


def stored_phone(phone: Optional[str]) -> str:
    """A phone number as `on_air_winners` stores it: digits only."""
    return re.sub(r"\D", "", phone or "")


def linked_phones(db: Session, phone: str) -> set[str]:
    """
    The phone number plus every number linked to it, as stored.

    Args:
        db: Database session
        phone: A phone number in any format
    """
    digits = stored_phone(phone)
    row = db.query(OnAirCallerPhone).filter(OnAirCallerPhone.phone == digits).first()
    if row is None:
        return {digits}
    others = db.query(OnAirCallerPhone.phone).filter(
        OnAirCallerPhone.caller_id == row.caller_id
    )
    return {digits} | {p for (p,) in others}


def _pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


@dataclass
class LinkState:
    """Every link, dismissal and common name, loaded once for grouping."""

    # phone_key(phone) → caller ID
    caller_of: dict[str, int] = field(default_factory=dict)
    # Pairs of phone_key(phone), smaller first
    dismissed: set[tuple[str, str]] = field(default_factory=set)
    common: set[str] = field(default_factory=set)

    @classmethod
    def load(cls, db: Session) -> "LinkState":
        return cls(
            caller_of={
                phone_key(p): c
                for p, c in db.query(OnAirCallerPhone.phone, OnAirCallerPhone.caller_id)
            },
            dismissed={
                _pair(phone_key(a), phone_key(b))
                for a, b in db.query(
                    DismissedCallerPair.phone_a, DismissedCallerPair.phone_b
                )
            },
            common={n for (n,) in db.query(CommonCallerName.name)},
        )

    def caller_id(self, phone: str) -> Optional[int]:
        return self.caller_of.get(phone_key(phone))

    def person_key(self, phone: str) -> str:
        """The same key for every number of one linked caller, else the number."""
        caller = self.caller_id(phone)
        return f"caller:{caller}" if caller is not None else phone_key(phone)

    def status(self, phones: Iterable[str], names: Iterable[str]) -> str:
        """
        A suggested group's status.

        Args:
            phones: The group's phone numbers
            names: The group's names, normalized
        """
        if any(n in self.common for n in names):
            return COMMON
        keys = sorted({phone_key(p) for p in phones if phone_key(p)})
        if len({self.person_key(k) for k in keys}) <= 1:
            return LINKED
        unresolved = any(
            self.person_key(a) != self.person_key(b) and (a, b) not in self.dismissed
            for a, b in combinations(keys, 2)
        )
        if not unresolved:
            return DISMISSED
        return PARTLY_LINKED if any(k in self.caller_of for k in keys) else UNREVIEWED


# ---------------------------------------------------------------------------
# Win limits, shared with the analytics


class _WinLike(Protocol):
    phone: str
    venue_id: int
    promoter_id: Optional[int]
    show_date: Optional[date]


@dataclass
class WinLimits:
    """The win frequency limits that apply to on-air wins.

    venues: Venue ID → (the ID of the venue whose limit applies, that limit).
        Venues sharing a limit count wins as one venue.
    promoters: Promoter ID → its limit, for the promoters that have one. It
        replaces the venue's limit for the promoter's shows.
    """

    venues: dict[int, tuple[int, Optional[int]]]
    promoters: dict[int, int] = field(default_factory=dict)

    def family(self, w: _WinLike) -> int:
        """The ID of the venue whose limit the win's venue shares."""
        return self.venues.get(w.venue_id, (w.venue_id, None))[0]

    def limit(self, w: _WinLike) -> Optional[int]:
        """The limit for the win's show: its promoter's, or else its venue's."""
        if w.promoter_id is not None and w.promoter_id in self.promoters:
            return self.promoters[w.promoter_id]
        return self.venues.get(w.venue_id, (w.venue_id, None))[1]


def promoter_win_limits(db: Session) -> dict[int, int]:
    """Promoter ID → its win frequency limit, for promoters that have one."""
    rows = db.query(Promoter.id, Promoter.win_frequency_days).all()
    return {promoter_id: days for promoter_id, days in rows if days}


def venue_win_limits(db: Session) -> WinLimits:
    """Every venue's and promoter's win frequency limit."""
    rows = db.query(Venue.id, Venue.parent_venue_id, Venue.win_frequency_days).all()
    own = {venue_id: days for venue_id, _, days in rows}
    return WinLimits(
        venues={
            venue_id: (parent_id, own.get(parent_id)) if parent_id else (venue_id, days)
            for venue_id, parent_id, days in rows
        },
        promoters=promoter_win_limits(db),
    )


def bypasses_win_limit(ws: Iterable[_WinLike], win_limits: WinLimits) -> bool:
    """
    Whether two different phones won within one win limit.

    Venues sharing a limit are compared as one venue. Each pair of wins is
    checked against the limit of the later one's show (as the DJ's check
    does when recording it), which is its promoter's when it has one.

    Args:
        ws: One name's wins, in the order they were won
        win_limits: The limits (`venue_win_limits`)
    """
    by_family: dict[int, list[_WinLike]] = defaultdict(list)
    for w in ws:
        by_family[win_limits.family(w)].append(w)
    for vws in by_family.values():
        for i, a in enumerate(vws):
            for b in vws[i + 1:]:  # fmt: skip
                limit = win_limits.limit(b)
                if (
                    limit
                    and a.phone != b.phone
                    and a.show_date
                    and b.show_date
                    and abs((a.show_date - b.show_date).days) < limit
                ):
                    return True
    return False


# ---------------------------------------------------------------------------
# Reading


@dataclass
class _Win:
    pass_id: int
    name: str
    normalized: str
    phone: str
    email: Optional[str]
    venue_id: int
    venue: str
    promoter_id: Optional[int]
    show_id: int
    show: str
    show_date: Optional[date]
    won_at: datetime
    # The number they called the studio from (caller ID), or ""
    called_from: str = ""


def _all_wins(db: Session) -> list[_Win]:
    """Every on-air win, oldest first."""
    q = (
        db.query(OnAirWinner)
        .options(selectinload(OnAirWinner.show), selectinload(OnAirWinner.venue))
        .order_by(OnAirWinner.created_at, OnAirWinner.id)
    )
    return [
        _Win(
            pass_id=w.pass_id,
            name=(w.recipient_name or "").strip(),
            normalized=normalize_person_name(w.recipient_name),
            phone=w.recipient_phone or "",
            email=(w.recipient_email or "").strip() or None,
            venue_id=w.venue_id,
            venue=w.venue.name if w.venue else "",
            promoter_id=w.show.promoter_id if w.show else None,
            show_id=w.show_id,
            show=w.show.event_name if w.show else "",
            show_date=w.show.show_date if w.show else None,
            won_at=w.created_at,
            called_from=w.called_from or "",
        )
        for w in q.all()
    ]


def _win_dict(w: _Win) -> dict:
    return {
        "pass_id": w.pass_id,
        "won_at": w.won_at,
        "name": w.name,
        "phone": w.phone,
        "email": w.email,
        "show_id": w.show_id,
        "show": w.show,
        "show_date": w.show_date,
        "venue": w.venue,
        "called_from": w.called_from or None,
    }


def _latest_first_names(ws: list[_Win]) -> list[str]:
    """Each different spelling, latest first (ws is oldest first)."""
    seen: dict[str, str] = {}
    for w in reversed(ws):
        if w.name:
            seen.setdefault(w.normalized or w.name, w.name)
    return list(seen.values())


def _phone_summary(phone: str, ws: list[_Win], state: LinkState) -> dict:
    return {
        "phone": phone,
        "names": _latest_first_names(ws),
        "wins": len(ws),
        "last_won_at": ws[-1].won_at if ws else None,
        "caller_id": state.caller_id(phone),
    }


# Why a group is suggested
SIMILAR_NAME = "similar_name"
SAME_CALLER_ID = "same_caller_id"


def _caller_id_groups(wins: list[_Win]) -> list[list[_Win]]:
    """
    Wins connected through caller ID: a win's phone and the number it was
    called from are the same caller's, so wins whose numbers connect that
    way, directly or through other wins, are one group. Only groups with two
    or more different winner phones are returned, oldest win first.
    """
    parent: dict[str, str] = {}

    def find(k: str) -> str:
        parent.setdefault(k, k)
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for w in wins:
        phone, called = phone_key(w.phone), phone_key(w.called_from)
        if phone and called and phone != called:
            parent[find(phone)] = find(called)
    by_root: dict[str, list[_Win]] = defaultdict(list)
    for w in wins:
        phone = phone_key(w.phone)
        if phone and phone in parent:
            by_root[find(phone)].append(w)
    return [ws for ws in by_root.values() if len({phone_key(w.phone) for w in ws}) >= 2]


def suggestions(
    db: Session, include_resolved: bool = False, name: Optional[str] = None
) -> list[dict]:
    """
    Groups of one caller's wins under two or more phone numbers: similar
    names, and winners connected by caller ID (`_caller_id_groups`). A group
    found both ways is listed once, with both reasons.

    Args:
        db: Database session
        include_resolved: Also list linked, dismissed and common-name groups
        name: Only the groups this name belongs to (resolved or not)

    Returns:
        Groups that would have broken a venue limit first, then latest win first
    """
    state = LinkState.load(db)
    wins = _all_wins(db)
    groups = group_similar_names(w.normalized for w in wins)
    by_group: dict[str, list[_Win]] = defaultdict(list)
    for w in wins:
        if w.normalized and w.phone:
            by_group[groups[w.normalized]].append(w)
    wanted = normalize_person_name(name) if name else None
    limits = venue_win_limits(db)

    def phone_set(ws: list[_Win]) -> frozenset[str]:
        return frozenset(phone_key(w.phone) for w in ws if phone_key(w.phone))

    # Name groups first; a caller ID group with the same numbers joins one
    candidates: list[tuple[str, list[_Win], list[str]]] = [
        (key, ws, [SIMILAR_NAME]) for key, ws in by_group.items() if len(phone_set(ws)) >= 2
    ]
    by_phones = {phone_set(ws): reasons for _, ws, reasons in candidates}
    for ws in _caller_id_groups(wins):
        phones = phone_set(ws)
        if phones in by_phones:
            by_phones[phones].append(SAME_CALLER_ID)
        else:
            reasons = [SAME_CALLER_ID]
            by_phones[phones] = reasons
            candidates.append(("called-from:" + ",".join(sorted(phones)), ws, reasons))

    out = []
    for key, ws, reasons in candidates:
        phones = sorted({w.phone for w in ws})
        names = {w.normalized for w in ws}
        if wanted is not None and not any(is_same_caller_name(wanted, n) for n in names):
            continue
        # A common name stops name suggestions only: caller ID isn't a guess
        status = state.status(phones, names if SAME_CALLER_ID not in reasons else ())
        if status in RESOLVED and not include_resolved and wanted is None:
            continue
        by_phone: dict[str, list[_Win]] = defaultdict(list)
        for w in ws:
            by_phone[w.phone].append(w)
        out.append({
            "key": key,
            "name": ws[-1].name,
            "spellings": _latest_first_names(ws),
            "status": status,
            "status_label": STATUS_LABELS[status],
            "flagged": bypasses_win_limit(ws, limits),
            "common_names": sorted(n for n in names if n in state.common),
            "reasons": reasons,
            "called_from": sorted({w.called_from for w in ws if w.called_from}),
            "phones": [_phone_summary(p, by_phone[p], state) for p in phones],
            "wins": [_win_dict(w) for w in reversed(ws)],
        })
    out.sort(key=lambda g: (not g["flagged"], -g["wins"][0]["won_at"].timestamp()))
    return out


def callers(db: Session) -> list[dict]:
    """Every linked caller, with each number's names and wins, newest link first."""
    state = LinkState.load(db)
    by_phone: dict[str, list[_Win]] = defaultdict(list)
    for w in _all_wins(db):
        by_phone[w.phone].append(w)
    rows = (
        db.query(OnAirCaller)
        .options(selectinload(OnAirCaller.phones))
        .order_by(OnAirCaller.updated_at.desc(), OnAirCaller.id.desc())
        .all()
    )
    return [caller_dict(c, by_phone, state) for c in rows]


def caller_dict(
    caller: OnAirCaller,
    by_phone: Optional[dict[str, list[_Win]]] = None,
    state: Optional[LinkState] = None,
    db: Optional[Session] = None,
) -> dict:
    """One caller for the API. Pass *db* rather than *by_phone* and *state*."""
    if by_phone is None or state is None:
        assert db is not None
        state = LinkState.load(db)
        by_phone = defaultdict(list)
        for w in _all_wins(db):
            by_phone[w.phone].append(w)
    phones = [
        _phone_summary(p.phone, by_phone.get(p.phone, []), state) for p in caller.phones
    ]
    return {
        "id": caller.id,
        "note": caller.note,
        "created_at": caller.created_at,
        "updated_at": caller.updated_at,
        "phones": phones,
    }


def search(db: Session, q: str) -> list[dict]:
    """
    Winners' phone numbers whose number contains *q*'s digits (3 or more), or
    whose winner's name contains *q*, latest win first.
    """
    state = LinkState.load(db)
    digits = stored_phone(q)
    needle = normalize_person_name(q)
    by_phone: dict[str, list[_Win]] = defaultdict(list)
    for w in _all_wins(db):
        if w.phone:
            by_phone[w.phone].append(w)
    matches = []
    for phone, ws in by_phone.items():
        if len(digits) >= 3:
            hit = digits in phone
        else:
            hit = bool(needle) and any(needle in w.normalized for w in ws)
        if hit:
            matches.append(_phone_summary(phone, ws, state))
    matches.sort(key=lambda m: m["last_won_at"], reverse=True)
    return matches[:SEARCH_LIMIT]


# ---------------------------------------------------------------------------
# Changing


def _clean_phones(phones: Iterable[str]) -> list[str]:
    return sorted({stored_phone(p) for p in phones if stored_phone(p)})


def preview_link(db: Session, phones: Iterable[str]) -> dict:
    """
    What linking *phones* would do.

    Raises:
        ValueError: Fewer than two numbers, or a number with no wins that
            isn't already linked

    Returns:
        ``phones``: every number that would end up together, ``caller_ids``:
        the callers it would merge (or add to), ``already_linked``: whether
        they're already one caller
    """
    numbers = _clean_phones(phones)
    if len(numbers) < 2:
        raise ValueError("Pick at least two phone numbers to link")
    rows = {
        r.phone: r
        for r in db.query(OnAirCallerPhone).filter(OnAirCallerPhone.phone.in_(numbers))
    }
    won = {
        p
        for (p,) in db.query(OnAirWinner.recipient_phone).filter(
            OnAirWinner.recipient_phone.in_(numbers)
        )
    }
    unknown = [p for p in numbers if p not in won and p not in rows]
    if unknown:
        raise ValueError(f"No on-air winner has the phone number {unknown[0]}")
    caller_ids = sorted({r.caller_id for r in rows.values()})
    together = set(numbers)
    if caller_ids:
        together |= {
            p
            for (p,) in db.query(OnAirCallerPhone.phone).filter(
                OnAirCallerPhone.caller_id.in_(caller_ids)
            )
        }
    return {
        "phones": sorted(together),
        "caller_ids": caller_ids,
        "already_linked": len(caller_ids) == 1 and len(rows) == len(numbers),
    }


def link(
    db: Session, phones: Iterable[str], note: Optional[str], actor_email: str
) -> OnAirCaller:
    """
    Link phone numbers into one caller, merging any callers they're already in.

    Deletes the dismissed pairs among the resulting numbers (decision 16).

    Raises:
        ValueError: As `preview_link`, or when they're already linked
    """
    preview = preview_link(db, phones)
    if preview["already_linked"]:
        raise ValueError("These phone numbers are already linked")
    note = (note or "").strip() or None
    caller_ids = preview["caller_ids"]
    merging = db.query(OnAirCaller).filter(OnAirCaller.id.in_(caller_ids)).all()
    merging.sort(key=lambda c: c.id)
    if merging:
        caller, others = merging[0], merging[1:]
    else:
        caller, others = OnAirCaller(), []
        db.add(caller)
        db.flush()
    notes = [c.note for c in merging if c.note] + ([note] if note else [])
    caller.note = "\n".join(notes) or None
    existing = {p.phone for c in merging for p in c.phones}
    for other in others:
        for p in list(other.phones):
            p.caller_id = caller.id
        db.flush()
        db.expire(other, ["phones"])
        db.delete(other)
    added = [p for p in preview["phones"] if p not in existing]
    for p in added:
        db.add(OnAirCallerPhone(phone=p, caller_id=caller.id))
    together = set(preview["phones"])
    removed = []
    for pair in db.query(DismissedCallerPair).filter(
        DismissedCallerPair.phone_a.in_(together), DismissedCallerPair.phone_b.in_(together)
    ):
        removed.append([pair.phone_a, pair.phone_b])
        db.delete(pair)
    caller.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(caller)
    audit_service.log_event(
        db,
        event_type="callers_linked",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role="promotions",
        entity_type="on_air_caller",
        entity_id=caller.id,
        details={
            "phones": preview["phones"],
            "added_phones": added,
            "merged_caller_ids": [c.id for c in others],
            "removed_dismissals": removed,
            "note": note,
        },
    )
    return caller


def get_caller(db: Session, caller_id: int) -> OnAirCaller:
    """
    Raises:
        LookupError: No such caller
    """
    caller = db.query(OnAirCaller).filter(OnAirCaller.id == caller_id).first()
    if caller is None:
        raise LookupError("Linked caller not found")
    return caller


def update_note(
    db: Session, caller_id: int, note: Optional[str], actor_email: str
) -> OnAirCaller:
    """Change a caller's note (blank clears it)."""
    caller = get_caller(db, caller_id)
    before = caller.note
    caller.note = (note or "").strip() or None
    db.commit()
    db.refresh(caller)
    audit_service.log_event(
        db,
        event_type="caller_note_updated",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role="promotions",
        entity_type="on_air_caller",
        entity_id=caller.id,
        details={"before": before, "after": caller.note},
    )
    return caller


def unlink_phone(
    db: Session, caller_id: int, phone: str, actor_email: str
) -> Optional[OnAirCaller]:
    """
    Take one number out of a caller. A caller left with one number is deleted.

    Raises:
        LookupError: No such caller, or the number isn't in it

    Returns:
        The caller, or None when it was deleted
    """
    caller = get_caller(db, caller_id)
    digits = stored_phone(phone)
    row = next((p for p in caller.phones if p.phone == digits), None)
    if row is None:
        raise LookupError("That phone number isn't linked to this caller")
    caller.phones.remove(row)
    deleted = len(caller.phones) < 2
    remaining = [p.phone for p in caller.phones]
    if deleted:
        db.delete(caller)
    else:
        caller.updated_at = datetime.now(timezone.utc)
    db.commit()
    audit_service.log_event(
        db,
        event_type="caller_phone_unlinked",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role="promotions",
        entity_type="on_air_caller",
        entity_id=caller_id,
        details={"phone": digits, "remaining_phones": remaining, "caller_deleted": deleted},
    )
    if deleted:
        return None
    db.refresh(caller)
    return caller


def unlink_caller(db: Session, caller_id: int, actor_email: str) -> None:
    """Unlink every number of a caller."""
    caller = get_caller(db, caller_id)
    phones = [p.phone for p in caller.phones]
    note = caller.note
    db.delete(caller)
    db.commit()
    audit_service.log_event(
        db,
        event_type="caller_unlinked",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role="promotions",
        entity_type="on_air_caller",
        entity_id=caller_id,
        details={"phones": phones, "note": note},
    )


def dismiss(db: Session, phones: Iterable[str], actor_email: str) -> list[list[str]]:
    """
    Not the same person: dismiss every pair of the numbers that aren't
    already one caller (decision 9).

    Raises:
        ValueError: Fewer than two numbers, or nothing left to dismiss

    Returns:
        The pairs dismissed
    """
    numbers = _clean_phones(phones)
    if len(numbers) < 2:
        raise ValueError("Pick at least two phone numbers")
    state = LinkState.load(db)
    added = []
    for a, b in combinations(numbers, 2):
        if state.person_key(a) == state.person_key(b):
            continue
        if _pair(phone_key(a), phone_key(b)) in state.dismissed:
            continue
        db.add(DismissedCallerPair(phone_a=a, phone_b=b, dismissed_by=actor_email))
        added.append([a, b])
    if not added:
        raise ValueError("These phone numbers are already linked or dismissed")
    db.commit()
    audit_service.log_event(
        db,
        event_type="caller_suggestion_dismissed",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role="promotions",
        entity_type="on_air_caller_suggestion",
        details={"phones": numbers, "pairs": added},
    )
    return added


def undismiss(db: Session, phones: Iterable[str], actor_email: str) -> list[list[str]]:
    """Undo dismissing the pairs among *phones*. Returns the pairs removed."""
    numbers = _clean_phones(phones)
    removed = []
    for pair in db.query(DismissedCallerPair).filter(
        DismissedCallerPair.phone_a.in_(numbers), DismissedCallerPair.phone_b.in_(numbers)
    ):
        removed.append([pair.phone_a, pair.phone_b])
        db.delete(pair)
    if not removed:
        raise ValueError("None of these phone numbers were dismissed")
    db.commit()
    audit_service.log_event(
        db,
        event_type="caller_dismissal_undone",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role="promotions",
        entity_type="on_air_caller_suggestion",
        details={"phones": numbers, "pairs": removed},
    )
    return removed


def common_names(db: Session) -> list[CommonCallerName]:
    """Names marked too common to suggest, alphabetically."""
    return db.query(CommonCallerName).order_by(CommonCallerName.name).all()


def mark_common(db: Session, name: str, actor_email: str) -> CommonCallerName:
    """
    Mark a name too common to suggest linking its numbers.

    Raises:
        ValueError: A blank name
    """
    normalized = normalize_person_name(name)
    if not normalized:
        raise ValueError("Enter a name")
    row = db.query(CommonCallerName).filter(CommonCallerName.name == normalized).first()
    if row is not None:
        return row
    row = CommonCallerName(name=normalized, marked_by=actor_email)
    db.add(row)
    db.commit()
    db.refresh(row)
    audit_service.log_event(
        db,
        event_type="caller_name_marked_common",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role="promotions",
        entity_type="on_air_caller_suggestion",
        details={"name": normalized},
    )
    return row


def unmark_common(db: Session, name: str, actor_email: str) -> None:
    """
    Raises:
        LookupError: The name isn't marked
    """
    normalized = normalize_person_name(name)
    row = db.query(CommonCallerName).filter(CommonCallerName.name == normalized).first()
    if row is None:
        raise LookupError("That name isn't marked as too common")
    db.delete(row)
    db.commit()
    audit_service.log_event(
        db,
        event_type="caller_name_unmarked_common",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role="promotions",
        entity_type="on_air_caller_suggestion",
        details={"name": normalized},
    )


def get_win(db: Session, pass_id: int) -> OnAirWinner:
    """
    The on-air win of a pass pair.

    Raises:
        LookupError: No such win
    """
    winner = db.query(OnAirWinner).filter(OnAirWinner.pass_id == pass_id).first()
    if winner is None:
        raise LookupError("Win not found")
    return winner


def fix_winner(
    db: Session,
    winner: OnAirWinner,
    name: str,
    phone: str,
    email: Optional[str],
    actor_email: str,
    win_limit_conflict: Optional[dict] = None,
) -> OnAirWinner:
    """
    Correct a win's misspelled name, or mistyped phone number or email
    (decision 18).

    The win then counts under the corrected number everywhere. Nobody is
    notified (decision 20). Logged as `on_air_winner_updated`, like a DJ's
    correction, with the win limit it would have broken under the corrected
    number, if any (decision 19). Saving what the win already says changes
    and logs nothing.

    Args:
        db: Database session
        winner: The win (`get_win`)
        name: The corrected name
        phone: The corrected phone number, in any format
        email: The corrected email; blank or None clears it
        actor_email: Who corrected it
        win_limit_conflict: `PassService.find_win_frequency_conflict` for the
            corrected number, when it changed

    Raises:
        ValueError: The name or phone is blank, or the email is being cleared
            and the venue requires one
    """
    after = {
        "recipient_name": (name or "").strip(),
        "recipient_phone": stored_phone(phone),
        "recipient_email": (email or "").strip() or None,
    }
    if not after["recipient_name"] or not after["recipient_phone"]:
        raise ValueError("Winner name and phone are required")
    # A win that never had an email can still have its name or phone fixed
    if (
        winner.recipient_email
        and not after["recipient_email"]
        and winner.show.promoted_by.requires_email_address
    ):
        raise ValueError("Winner email address is required by this venue")
    before = {
        "recipient_name": winner.recipient_name,
        "recipient_phone": winner.recipient_phone,
        "recipient_email": winner.recipient_email,
    }
    if before == after:
        return winner
    winner.recipient_name = after["recipient_name"]
    winner.recipient_phone = after["recipient_phone"]
    winner.recipient_email = after["recipient_email"]
    winner.pass_ref.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(winner)
    audit_service.log_event(
        db,
        event_type="on_air_winner_updated",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role="promotions",
        entity_type="pass",
        entity_id=winner.pass_id,
        details={
            "show_id": winner.show_id,
            "before": before,
            "after": after,
            "source": "linked_callers",
            "win_limit_conflict": win_limit_conflict,
        },
    )
    return winner
