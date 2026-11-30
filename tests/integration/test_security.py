import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from main import app
from engines.security.scanner import (
    scan_content,
    scan_commit,
)


def test_clean_source():
    assert scan_content(
        "app.py",
        b"def add(a, b):\n    return a + b\n",
    ) == []


def test_private_key_detection():
    findings = scan_content(
        "private.pem",
        b"-----BEGIN PRIVATE KEY-----",
    )

    assert len(findings) == 1
    assert findings[0]["severity"] == "critical"


def test_token_detection_and_redaction():
    token = b"ghp_" + b"A" * 36

    findings = scan_content(
        "config.txt",
        b"token = " + token,
    )

    assert len(findings) == 1
    assert findings[0]["rule_id"] == "STR-SEC-003"
    assert token.decode() not in str(findings)


def test_aws_identifier_detection():
    key = b"AKIA" + b"A" * 16

    findings = scan_content(
        "credentials",
        key,
    )

    assert findings[0]["rule_id"] == "STR-SEC-002"


def test_connection_credential_detection():
    findings = scan_content(
        "database.conf",
        b"postgresql://user:syntheticpassword@localhost/db",
    )

    assert findings[0]["rule_id"] == "STR-SEC-005"


def test_line_number():
    findings = scan_content(
        "example.txt",
        b"first line\nsecond line\n-----BEGIN PRIVATE KEY-----",
    )

    assert findings[0]["line"] == 3


def test_export_ignore_does_not_hide_findings():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)

        def git(*args):
            return subprocess.check_output(
                ["git", *args],
                cwd=root,
                stderr=subprocess.PIPE,
                text=True,
                timeout=15,
            ).strip()

        git("init", "-b", "main")
        git("config", "user.name", "STRATUM Test")
        git("config", "user.email", "test@stratum.local")

        (root / ".gitattributes").write_text(
            "hidden.txt export-ignore\n"
        )

        (root / "hidden.txt").write_bytes(
            b"ghp_" + b"A" * 36
        )

        git("add", ".")
        git("commit", "-m", "Synthetic security fixture")

        result = scan_commit(
            root / ".git",
            git("rev-parse", "HEAD"),
        )

        assert result["status"] == "blocked"
        assert result["findings"][0]["path"] == "hidden.txt"


def test_invalid_commit_fails_closed():
    result = scan_commit(
        "/nonexistent",
        "0" * 40,
    )

    assert result["status"] == "error"


def test_security_requires_authentication():
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/repositories/test/repo/security"
        )

        assert response.status_code == 401
