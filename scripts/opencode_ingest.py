#!/usr/bin/env python3
"""Incremental ingest of opencode sessions into the session brain.

DSH sessions land via session_brain.py --update; opencode keeps its own
sessions in opencode.db (sqlite). Without this adapter the brain goes stale
whenever main work happens in opencode (audits, watchdog, auto_1hr) — the
"DEGRADED Nth run" pattern. Reuses SessionBrain's chunk/embed/store path so
both sources share one brain DB and vector index.
"""
import json
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from session_brain import SessionBrain, merge_and_chunk, extract_topic

OC_DB = Path("/root/.local/share/opencode/opencode.db")
ID_PREFIX = "oc-"
LOOKBACK_DAYS = 30
MAX_SESSIONS_PER_RUN = 20   # newest-first; cap bounds embed time per hourly run
MAX_CHUNKS_PER_RUN = 400
MAX_CHARS_PER_SESSION = 200_000
MIN_CHARS_PER_SESSION = 500
STALE_SEC = 300             # skip sessions still being written (mirror DSH STALE_SESSION_MIN)


def load_session_text(oc, oc_id):
    """Return [(text, role), ...] for user/assistant text parts, capped."""
    msgs = {}
    for mid, data in oc.execute(
        "SELECT id, data FROM message WHERE session_id = ?", (oc_id,)
    ):
        try:
            msgs[mid] = json.loads(data).get("role", "")
        except (ValueError, TypeError):
            continue
    out, total = [], 0
    for mid, data in oc.execute(
        "SELECT message_id, data FROM part WHERE session_id = ?", (oc_id,)
    ):
        role = msgs.get(mid)
        if role not in ("user", "assistant"):
            continue
        try:
            p = json.loads(data)
        except (ValueError, TypeError):
            continue
        if p.get("type") != "text":
            continue
        text = (p.get("text") or "").strip()
        if not text:
            continue
        out.append((text, role))
        total += len(text)
        if total >= MAX_CHARS_PER_SESSION:
            break
    return out


def main():
    now = time.time()
    cutoff_ms = int((now - LOOKBACK_DAYS * 86400) * 1000)
    brain = SessionBrain()
    known = {
        r[0]: r[1]
        for r in brain.db.execute(
            "SELECT id, last_modified FROM sessions WHERE id LIKE ?",
            (ID_PREFIX + "%",),
        )
    }
    oc = sqlite3.connect(f"file:{OC_DB}?mode=ro", uri=True)
    oc.row_factory = sqlite3.Row
    candidates = oc.execute(
        """SELECT id, title, time_created, time_updated FROM session
           WHERE parent_id IS NULL
             AND directory LIKE '/root/.hermes%'
             AND time_updated > ?
           ORDER BY time_updated DESC LIMIT ?""",
        (cutoff_ms, MAX_SESSIONS_PER_RUN),
    ).fetchall()

    sessions_done = chunks_done = 0
    for row in candidates:
        if sessions_done >= MAX_SESSIONS_PER_RUN or chunks_done >= MAX_CHUNKS_PER_RUN:
            break
        oc_id = row["id"]
        sid = ID_PREFIX + oc_id
        ut = row["time_updated"] / 1000.0
        if sid in known and known[sid] >= ut:
            continue
        if now - ut < STALE_SEC:
            continue

        parts = load_session_text(oc, oc_id)
        if sum(len(t) for t, _ in parts) < MIN_CHARS_PER_SESSION:
            continue

        raw_chunks = [{"text": t, "type": role} for t, role in parts]
        chunks = merge_and_chunk(raw_chunks)
        if not chunks:
            continue
        if chunks_done + len(chunks) > MAX_CHUNKS_PER_RUN and sessions_done > 0:
            break  # leave this session for the next run (do not half-ingest)

        print(f"{sid} ({row['title'] or ''}) -> {len(chunks)} chunks", flush=True)
        brain._ensure_embedder()
        brain._ensure_vector_store()
        texts = [c["text"] for c in chunks]
        embeddings = brain.embedder.embed(texts)

        old_ids = [
            r[0]
            for r in brain.db.execute(
                "SELECT id FROM chunks WHERE session_id = ?", (sid,)
            ).fetchall()
        ]
        if old_ids:
            brain.vector_store.delete(old_ids)

        max_id = brain.db.execute(
            "SELECT COALESCE(MAX(id), 0) FROM chunks"
        ).fetchone()[0]
        chunk_ids = list(range(max_id + 1, max_id + 1 + len(chunks)))
        brain.vector_store.add(embeddings, chunk_ids)

        created_iso = None
        try:
            from datetime import datetime, timezone
            created_iso = datetime.fromtimestamp(
                row["time_created"] / 1000, tz=timezone.utc
            ).isoformat()
        except (ValueError, OSError, TypeError):
            pass

        brain.db.execute(
            "INSERT OR REPLACE INTO sessions "
            "(id, title, created_at, file_size, last_modified, last_ingested, "
            " chunk_count, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                sid,
                row["title"] or oc_id,
                created_iso,
                0,
                ut,
                now,
                len(chunks),
                "indexed",
            ),
        )
        brain.db.execute("DELETE FROM chunks WHERE session_id = ?", (sid,))
        for j, chunk in enumerate(chunks):
            brain.db.execute(
                "INSERT OR IGNORE INTO chunks "
                "(id, session_id, chunk_index, text, topic, chunk_type, "
                " char_count, token_estimate) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    chunk_ids[j],
                    sid,
                    j,
                    chunk["text"],
                    extract_topic(chunk["text"], row["title"] or ""),
                    chunk["type"] if chunk["type"] in ("user", "assistant") else "assistant",
                    len(chunk["text"]),
                    len(chunk["text"]) // 4,
                ),
            )
        brain.db.commit()
        sessions_done += 1
        chunks_done += len(chunks)

    oc.close()
    print(
        f"opencode ingest done: {sessions_done} sessions, {chunks_done} chunks "
        f"(candidates={len(candidates)}, budget={MAX_CHUNKS_PER_RUN})"
    )


if __name__ == "__main__":
    main()
