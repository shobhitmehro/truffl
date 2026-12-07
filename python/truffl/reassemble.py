"""Reassemble carved Fragments into ordered per-session conversations.

Carving (truffl._core.scan_bytes/scan_path) finds individual candidate
records anywhere in a buffer -- it has no notion of "session" or "order".
This module turns a flat list of Fragments into Sessions: deduplicated,
grouped by sessionId, and ordered using whatever evidence survived
(uuid/parentUuid chains, timestamps, and physical offset as a last resort).

None of these orderings are guaranteed correct on heavily damaged evidence.
Every Record keeps enough of its provenance (truncation flags, offset) that
a reviewer can judge how much to trust the final order.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from truffl._core import Fragment


@dataclass(frozen=True)
class Record:
    """A cleaned-up, typed view of one carved Fragment."""

    offset: int
    length: int
    raw: str
    record_type: str | None
    session_id: str | None
    uuid: str | None
    parent_uuid: str | None
    timestamp: datetime | None
    truncated_head: bool
    truncated_tail: bool
    braces_balanced: bool

    @classmethod
    def from_fragment(cls, frag: Fragment) -> Record:
        return cls(
            offset=frag.offset,
            length=frag.length,
            raw=frag.raw,
            record_type=frag.record_type,
            session_id=frag.session_id,
            uuid=frag.uuid,
            parent_uuid=frag.parent_uuid,
            timestamp=_parse_timestamp(frag.timestamp),
            truncated_head=frag.truncated_head,
            truncated_tail=frag.truncated_tail,
            braces_balanced=frag.braces_balanced,
        )

    @property
    def is_complete(self) -> bool:
        """True if nothing about this record's boundaries is in doubt."""
        return not self.truncated_head and not self.truncated_tail and self.braces_balanced


def _parse_timestamp(raw: str | None) -> datetime | None:
    if raw is None:
        return None
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None  # corrupted/truncated timestamp value -- not fatal, just unordered


# Sentinel grouping key for records that carried no sessionId at all (should
# be rare in practice since sessionId is the carving anchor, but a record
# whose sessionId value itself got corrupted/truncated can still match).
UNASSIGNED_SESSION = "__unassigned__"


@dataclass
class Session:
    """One reassembled conversation: all records sharing a sessionId, in
    best-effort chronological/causal order."""

    session_id: str
    records: list[Record] = field(default_factory=list)

    @property
    def complete_count(self) -> int:
        return sum(1 for r in self.records if r.is_complete)

    @property
    def completeness(self) -> float:
        """Fraction of records in this session with no truncation/imbalance
        flags set. 1.0 means every record carved cleanly; it says nothing
        about how many records are *missing* entirely."""
        if not self.records:
            return 0.0
        return self.complete_count / len(self.records)


def dedupe(records: list[Record]) -> list[Record]:
    """Drops exact duplicates.

    Carving the same bytes twice (e.g. the live file plus a leftover copy
    in unallocated space, or overlapping scan windows) produces identical
    Fragments. Two records are considered the same if they share a uuid and
    raw text, or -- for uuid-less record types -- identical raw text.
    Records at different disk offsets are kept distinct in that key only
    via the raw text match, which is intentional: the same logical record
    surviving in two places on disk is one fact, not two.
    """
    seen: set[tuple[str, str]] = set()
    out: list[Record] = []
    for r in records:
        key = (r.uuid or "", r.raw)
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def group_by_session(records: list[Record]) -> dict[str, list[Record]]:
    groups: dict[str, list[Record]] = {}
    for r in records:
        key = r.session_id or UNASSIGNED_SESSION
        groups.setdefault(key, []).append(r)
    return groups


def order_session(records: list[Record]) -> list[Record]:
    """Best-effort ordering within one session.

    1. Primary order: timestamp when present, falling back to physical
       offset for records with no (or unparseable) timestamp -- offset is a
       weak signal (disk layout need not match write order) but better than
       an arbitrary one.
    2. Correction pass: a record must not precede its parent (by uuid) if
       the parent is also present in this session. Carving noise, clock
       skew, or compaction rewrites can otherwise put a child before its
       parent even when timestamps are used; this pass repairs that by
       moving any out-of-order child to immediately after its parent.
    """
    indexed = list(enumerate(records))

    def sort_key(item: tuple[int, Record]) -> tuple[int, datetime | int]:
        r = item[1]
        if r.timestamp is not None:
            return (0, r.timestamp)
        return (1, r.offset)

    ordered = [r for _, r in sorted(indexed, key=sort_key)]

    by_uuid = {r.uuid: i for i, r in enumerate(ordered) if r.uuid is not None}

    changed = True
    guard = 0
    while changed and guard < len(ordered) + 1:
        changed = False
        guard += 1
        for i, r in enumerate(ordered):
            if r.parent_uuid is None:
                continue
            parent_idx = by_uuid.get(r.parent_uuid)
            if parent_idx is not None and parent_idx > i:
                # Move r to just after its parent.
                ordered.pop(i)
                # parent_idx shifts left by one since we removed an element
                # before it.
                new_parent_idx = parent_idx - 1
                ordered.insert(new_parent_idx + 1, r)
                by_uuid = {rec.uuid: j for j, rec in enumerate(ordered) if rec.uuid is not None}
                changed = True
                break  # restart the scan against the mutated list

    return ordered


def reassemble(fragments: list[Fragment]) -> list[Session]:
    """Full pipeline: Fragment -> Record -> dedupe -> group -> order."""
    records = dedupe([Record.from_fragment(f) for f in fragments])
    sessions = [
        Session(session_id=sid, records=order_session(recs))
        for sid, recs in group_by_session(records).items()
    ]
    sessions.sort(key=lambda s: (s.session_id == UNASSIGNED_SESSION, s.session_id))
    return sessions
