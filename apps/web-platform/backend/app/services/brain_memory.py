"""Quota-safe Brain Soul + Personal Notes memory helpers for Cognix-Nexus."""
from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any
from uuid import uuid4

_TEACH_PREFIX_RE = re.compile(
    r"^(?:/teach|remember(?:\s+that)?|မှတ်ထားပါ|မှတ်ထား)\s*[:：\-]?\s*",
    re.IGNORECASE,
)
_KV_KEY_CHARS = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.- "
)


def _match_kv(text: str) -> tuple[str, str] | None:
    """Linear-time key=value or key:value parser (no regex backtracking)."""
    if not text:
        return None
    first_line = text.splitlines()[0] if "\n" in text else text
    eq_idx = first_line.find("=")
    colon_idx = first_line.find(":")
    indices = [idx for idx in (eq_idx, colon_idx) if idx != -1]
    if not indices:
        return None
    sep = min(indices)
    raw_k = first_line[:sep].strip()
    raw_v = text[sep + 1:].strip()
    if not (2 <= len(raw_k) <= 40) or not raw_v or "\n" in raw_v:
        return None
    if any(ch not in _KV_KEY_CHARS for ch in raw_k):
        return None
    return raw_k, raw_v


def safe_soul_prefix(db: Any, max_chars: int = 1500) -> str:
    """Read active Soul File rules without blocking when migration/mock DB lacks them."""
    if db is None or not hasattr(db, "soul_build_system_prefix"):
        return ""
    try:
        prefix = str(db.soul_build_system_prefix() or "").strip()
    except Exception:
        return ""
    if not prefix:
        return ""
    return prefix[:max_chars]


def fetch_relevant_notes(
    db: Any,
    owner_id: str,
    query: str,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Fetch up to `limit` owner-scoped Brain Notes matching query keywords (or recent ones)."""
    if db is None or not hasattr(db, "connect"):
        return []
    bounded_limit = max(1, min(limit, 5))
    terms = [t.strip()[:64] for t in query.lower().split() if len(t.strip()) >= 2][:8]
    try:
        with db.connect() as conn:
            with conn.cursor() as cur:
                rows: list[dict[str, Any]] = []
                if terms:
                    clauses = []
                    params: list[Any] = [owner_id]
                    for term in terms:
                        clauses.append("(lower(title) LIKE %s OR lower(content) LIKE %s)")
                        like_val = f"%{term}%"
                        params.extend([like_val, like_val])
                    cur.execute(
                        "SELECT id, title, content, note_type, updated_at "
                        "FROM notes WHERE owner_id=%s AND (" + " OR ".join(clauses) + ") "
                        "ORDER BY updated_at DESC LIMIT %s",
                        (*params, bounded_limit),
                    )
                    rows = list(cur.fetchall())
                if not rows:
                    cur.execute(
                        "SELECT id, title, content, note_type, updated_at "
                        "FROM notes WHERE owner_id=%s ORDER BY updated_at DESC LIMIT %s",
                        (owner_id, min(3, bounded_limit)),
                    )
                    rows = list(cur.fetchall())
        return [
            {
                "note_id": str(r["id"]),
                "title": str(r.get("title") or "Memory Note"),
                "content": str(r.get("content") or "")[:1200],
                "note_type": str(r.get("note_type") or "taught"),
            }
            for r in rows
        ]
    except Exception:
        return []


def parse_teach_input(
    text: str,
    mode: str = "auto",
    key: str | None = None,
    title: str | None = None,
) -> dict[str, str]:
    """Deterministically parse a user teaching instruction into a Soul rule or Knowledge note."""
    cleaned = _TEACH_PREFIX_RE.sub("", text.strip(), count=1).strip()
    if not cleaned:
        cleaned = text.strip()

    explicit_key = (key or "").strip()
    if mode == "note":
        note_title = (title or "").strip() or cleaned.splitlines()[0][:80]
        return {"target": "note", "title": note_title, "content": cleaned}

    if explicit_key or mode == "rule":
        slug = re.sub(r"[^a-z0-9]+", "_", (explicit_key or cleaned[:40]).lower()).strip("_") or "user_rule"
        kv_match = _match_kv(cleaned)
        value = kv_match[1] if kv_match and not explicit_key else cleaned
        return {"target": "rule", "key": slug[:120], "value": value[:4000]}

    kv_match = _match_kv(cleaned)
    if kv_match:
        raw_k, raw_v = kv_match
        slug = re.sub(r"[^a-z0-9]+", "_", raw_k.lower()).strip("_") or "user_rule"
        return {"target": "rule", "key": slug[:120], "value": raw_v[:4000]}

    lowered = cleaned.lower()
    if lowered.startswith(("always ", "never ", "prefer ", "respond ", "use ")) or "အမြဲ" in cleaned:
        slug = f"taught_rule_{uuid4().hex[:6]}"
        return {"target": "rule", "key": slug, "value": cleaned[:4000]}

    note_title = (title or "").strip() or cleaned.splitlines()[0][:80]
    return {"target": "note", "title": note_title, "content": cleaned}


def teach_brain_memory(
    db: Any,
    owner_id: str | None,
    *,
    text: str,
    mode: str = "auto",
    key: str | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """Save a taught rule into brain_soul_context or factual memory into notes."""
    parsed = parse_teach_input(text, mode=mode, key=key, title=title)
    if parsed["target"] == "rule":
        entry = db.soul_upsert_context(
            key=parsed["key"],
            value=parsed["value"],
            description="Taught via Brain Chat",
            updated_by="user",
        )
        return {
            "saved_as": "rule",
            "key": entry["key"],
            "value": entry["value"],
            "message": f"Saved permanent Brain Soul rule '{entry['key']}'.",
        }

    now = datetime.now(timezone.utc).isoformat()
    note_id = f"NOTE-{uuid4().hex[:8].upper()}"
    db.save_brain_note(
        {
            "id": note_id,
            "title": parsed["title"],
            "content": parsed["content"],
            "note_type": "taught",
            "status": "approved",
            "created_at": now,
            "updated_at": now,
            "idempotency_key": f"teach-{uuid4().hex[:10]}",
        },
        owner_id=owner_id,
    )
    return {
        "saved_as": "note",
        "id": note_id,
        "title": parsed["title"],
        "content": parsed["content"],
        "message": f"Saved permanent knowledge note '{parsed['title']}'.",
    }
