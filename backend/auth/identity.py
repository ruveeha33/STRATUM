import hashlib
import hmac
import os
import re
import secrets

import psycopg

from fastapi import HTTPException
from psycopg.rows import dict_row


def connect():
    return psycopg.connect(
        os.environ["DATABASE_URL"],
        row_factory=dict_row,
        connect_timeout=5,
    )


def initialize_schema():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id BIGSERIAL PRIMARY KEY,
                username VARCHAR(40) UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS access_tokens (
                id BIGSERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL
                    REFERENCES users(id) ON DELETE CASCADE,
                token_hash TEXT UNIQUE NOT NULL,
                created_at TIMESTAMPTZ DEFAULT NOW(),
                expires_at TIMESTAMPTZ NOT NULL
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS repositories (
                id BIGSERIAL PRIMARY KEY,
                owner_id BIGINT NOT NULL
                    REFERENCES users(id) ON DELETE CASCADE,
                name VARCHAR(80) NOT NULL,
                description TEXT DEFAULT '',
                disk_path TEXT NOT NULL UNIQUE,
                created_at TIMESTAMPTZ DEFAULT NOW(),
                UNIQUE(owner_id, name)
            )
        """)


def hash_password(password):
    salt = secrets.token_bytes(16)

    digest = hashlib.scrypt(
        password.encode(),
        salt=salt,
        n=32768,
        r=8,
        p=1,
        maxmem=67108864,
        dklen=32,
    )

    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password, stored):
    salt, expected = stored.split(":", 1)

    digest = hashlib.scrypt(
        password.encode(),
        salt=bytes.fromhex(salt),
        n=32768,
        r=8,
        p=1,
        maxmem=67108864,
        dklen=32,
    )

    return hmac.compare_digest(
        digest.hex(), expected
    )


def register(username, password):
    username = username.strip().lower()

    if not re.fullmatch(
        r"[a-z0-9][a-z0-9_-]{2,39}", username
    ):
        raise HTTPException(
            400, "Invalid username"
        )

    if not 12 <= len(password) <= 128:
        raise HTTPException(
            400, "Password must contain 12-128 characters"
        )

    try:
        with connect() as db:
            user = db.execute(
                """
                INSERT INTO users
                    (username, password_hash)
                VALUES (%s, %s)
                RETURNING id, username, created_at
                """,
                (username, hash_password(password)),
            ).fetchone()

            return user

    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            409, "Username already exists"
        )


def login(username, password):
    with connect() as db:
        user = db.execute(
            "SELECT * FROM users WHERE username = %s",
            (username.lower(),),
        ).fetchone()

        if not user or not verify_password(
            password, user["password_hash"]
        ):
            raise HTTPException(
                401, "Invalid credentials"
            )

        token = secrets.token_urlsafe(48)
        token_hash = hashlib.sha256(
            token.encode()
        ).hexdigest()

        db.execute(
            """
            INSERT INTO access_tokens
                (user_id, token_hash, expires_at)
            VALUES (%s, %s, NOW() + INTERVAL '24 hours')
            """,
            (user["id"], token_hash),
        )

        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_in": 86400,
        }


def authenticate(token):
    digest = hashlib.sha256(
        token.encode()
    ).hexdigest()

    with connect() as db:
        user = db.execute(
            """
            SELECT users.id, users.username
            FROM access_tokens
            JOIN users ON users.id = access_tokens.user_id
            WHERE token_hash = %s
              AND expires_at > NOW()
            """,
            (digest,),
        ).fetchone()

    if not user:
        raise HTTPException(
            401, "Invalid or expired token"
        )

    return user


def revoke(token):
    digest = hashlib.sha256(
        token.encode()
    ).hexdigest()

    with connect() as db:
        db.execute(
            "DELETE FROM access_tokens WHERE token_hash = %s",
            (digest,),
        )
