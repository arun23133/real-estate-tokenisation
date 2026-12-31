"""Append-only, hash-chained audit trail.

Each entry commits to the previous entry's hash, so deleting or editing a
historical entry breaks verification of every later entry. This gives
tamper-*evidence* for a local platform; it is not a substitute for an
external anchor (e.g. periodically publishing the head hash on-chain).
"""
from __future__ import annotations
import hashlib, json, threading
from dataclasses import dataclass, asdict
from datetime import datetime, timezone

GENESIS = "0" * 64

@dataclass(frozen=True)
class AuditEntry:
    seq: int; timestamp: str; actor: str; action: str; subject: str
    details: str; prev_hash: str; entry_hash: str
    def to_dict(self): return asdict(self)

def _hash(seq, ts, actor, action, subject, details, prev):
    payload = json.dumps([seq, ts, actor, action, subject, details, prev],
                         separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()

class AuditTrail:
    def __init__(self):
        self._entries: list[AuditEntry] = []; self._lock = threading.Lock()
    def append(self, actor: str, action: str, subject: str, details: str = "") -> AuditEntry:
        with self._lock:
            seq = len(self._entries)
            prev = self._entries[-1].entry_hash if self._entries else GENESIS
            ts = datetime.now(timezone.utc).isoformat()
            entry = AuditEntry(seq, ts, actor, action, subject, details, prev,
                               _hash(seq, ts, actor, action, subject, details, prev))
            self._entries.append(entry); return entry
    @property
    def entries(self): return list(self._entries)
    @property
    def head_hash(self): return self._entries[-1].entry_hash if self._entries else GENESIS
    def verify(self) -> bool:
        prev = GENESIS
        for i, e in enumerate(self._entries):
            if e.seq != i or e.prev_hash != prev: return False
            if e.entry_hash != _hash(e.seq, e.timestamp, e.actor, e.action, e.subject, e.details, e.prev_hash):
                return False
            prev = e.entry_hash
        return True
    def for_subject(self, subject: str):
        return [e for e in self._entries if e.subject == subject]
