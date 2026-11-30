import hashlib
import hmac
import json

from datetime import datetime, timezone
from psycopg.types.json import Jsonb
from auth.identity import connect


GENESIS = "0" * 64


def initialize_audit_schema():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS audit_events (
                id BIGSERIAL PRIMARY KEY,
                actor_id BIGINT,
                scope_id BIGINT NOT NULL,
                event_type TEXT NOT NULL,
                payload JSONB NOT NULL,
                previous_hash VARCHAR(64) NOT NULL,
                event_hash VARCHAR(64) NOT NULL,
                created_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS audit_scope_index
            ON audit_events(scope_id, id)
        """)


def fingerprint(previous, payload):
    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode()

    return hashlib.sha256(
        previous.encode() + b"\n" + canonical
    ).hexdigest()


def record_event(
    actor_id,
    event_type,
    method,
    route,
    status_code,
):
    scope = actor_id or 0

    payload = {
        "actor_id": actor_id,
        "event_type": event_type,
        "method": method,
        "route": route,
        "status_code": status_code,
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
    }

    with connect() as db:
        # Serialize appends within each audit chain.
        db.execute(
            "SELECT pg_advisory_xact_lock(%s)",
            (scope,),
        )

        latest = db.execute(
            """
            SELECT event_hash
            FROM audit_events
            WHERE scope_id = %s
            ORDER BY id DESC
            LIMIT 1
            """,
            (scope,),
        ).fetchone()

        previous = (
            latest["event_hash"]
            if latest else GENESIS
        )

        checksum = fingerprint(
            previous, payload
        )

        db.execute(
            """
            INSERT INTO audit_events (
                actor_id,
                scope_id,
                event_type,
                payload,
                previous_hash,
                event_hash
            )
            VALUES (%s,%s,%s,%s,%s,%s)
            """,
            (
                actor_id,
                scope,
                event_type,
                Jsonb(payload),
                previous,
                checksum,
            ),
        )

    return checksum


def list_events(actor_id, limit=100):
    with connect() as db:
        return db.execute(
            """
            SELECT id,
                   event_type,
                   payload,
                   previous_hash,
                   event_hash,
                   created_at
            FROM audit_events
            WHERE scope_id = %s
            ORDER BY id DESC
            LIMIT %s
            """,
            (actor_id, limit),
        ).fetchall()


def verify_chain(actor_id):
    previous = GENESIS
    verified = 0

    with connect() as db:
        rows = db.execute(
            """
            SELECT id, actor_id, scope_id,
                   event_type, payload,
                   previous_hash, event_hash
            FROM audit_events
            WHERE scope_id = %s
            ORDER BY id
            LIMIT 10001
            """,
            (actor_id,),
        ).fetchall()

    for event in rows[:10000]:
        expected = fingerprint(
            previous,
            event["payload"],
        )

        valid = (
            event["previous_hash"] == previous
            and hmac.compare_digest(
                expected,
                event["event_hash"],
            )
            and event["actor_id"]
                == event["payload"]["actor_id"]
            and event["event_type"]
                == event["payload"]["event_type"]
            and event["scope_id"] == actor_id
        )

        if not valid:
            return {
                "integrity": "failed",
                "verified_events": verified,
                "failed_event_id": event["id"],
            }

        verified += 1
        previous = event["event_hash"]

    return {
        "integrity": (
            "incomplete" if len(rows) > 10000
            else "verified" if rows
            else "empty"
        ),
        "verified_events": verified,
        "head_hash": previous,
    }
