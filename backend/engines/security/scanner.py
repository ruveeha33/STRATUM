import re
import subprocess
import time

from psycopg.types.json import Jsonb
from auth.identity import connect


SCANNER_VERSION = "1.0.0"

MAX_FILE_SIZE = 2 * 1024 * 1024
MAX_TOTAL_SIZE = 64 * 1024 * 1024
MAX_FILES = 2000
MAX_FINDINGS = 500
SCAN_TIMEOUT = 90


RULES = [
    {
        "id": "STR-SEC-001",
        "title": "Private cryptographic key",
        "severity": "critical",
        "pattern": rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----",
        "remediation": (
            "Remove the private key, revoke or rotate it, "
            "and store replacement credentials securely."
        ),
    },
    {
        "id": "STR-SEC-002",
        "title": "AWS access key identifier",
        "severity": "high",
        "pattern": rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
        "remediation": (
            "Investigate the credential, disable it if exposed "
            "and rotate associated secrets."
        ),
    },
    {
        "id": "STR-SEC-003",
        "title": "GitHub access token pattern",
        "severity": "critical",
        "pattern": rb"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,255}\b",
        "remediation": (
            "Revoke the exposed token and replace it "
            "with a securely stored credential."
        ),
    },
    {
        "id": "STR-SEC-004",
        "title": "Credential assignment",
        "severity": "high",
        "pattern": (
            rb"(?i)\b(?:api[_-]?key|client[_-]?secret|"
            rb"access[_-]?token|password|secret[_-]?key)"
            rb"\s*[:=]\s*[\"'][A-Za-z0-9_./+@!#$%=-]{16,}[\"']"
        ),
        "remediation": (
            "Move the credential to a protected environment "
            "variable and rotate it if genuine."
        ),
    },
    {
        "id": "STR-SEC-005",
        "title": "Embedded connection credentials",
        "severity": "high",
        "pattern": (
            rb"(?i)\b(?:postgres(?:ql)?|mysql|mongodb"
            rb"(?:\+srv)?|redis)://[^/\s:@]+:"
            rb"[^@\s/]+@"
        ),
        "remediation": (
            "Remove embedded database credentials "
            "and use protected configuration."
        ),
    },
]

COMPILED_RULES = [
    (rule, re.compile(rule["pattern"]))
    for rule in RULES
]


def initialize_security_schema():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS security_scans (
                id BIGSERIAL PRIMARY KEY,
                run_id BIGINT NOT NULL UNIQUE
                    REFERENCES pipeline_runs(id)
                    ON DELETE CASCADE,
                scanner_version TEXT NOT NULL,
                status TEXT NOT NULL,
                files_scanned INTEGER NOT NULL,
                bytes_scanned BIGINT NOT NULL,
                finding_count INTEGER NOT NULL,
                findings JSONB NOT NULL DEFAULT '[]',
                error TEXT,
                created_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)


def scan_content(path, content):
    findings = []

    for line_number, line in enumerate(
        content.split(b"\n"), start=1
    ):
        for rule, pattern in COMPILED_RULES:
            if not pattern.search(line):
                continue

            findings.append({
                "rule_id": rule["id"],
                "title": rule["title"],
                "severity": rule["severity"],
                "path": path,
                "line": line_number,
                "remediation": rule["remediation"],
            })

            # Never include matched credential values.
            if len(findings) >= MAX_FINDINGS:
                return findings

    return findings


def git_read(path, deadline, *args):
    remaining = deadline - time.monotonic()

    if remaining <= 0:
        raise TimeoutError("Security scan timed out")

    return subprocess.run(
        ["git", "--git-dir", str(path), *args],
        capture_output=True,
        check=True,
        timeout=min(15, remaining),
    ).stdout


def scan_commit(path, sha):
    deadline = time.monotonic() + SCAN_TIMEOUT

    findings = []
    scanned = 0
    total_bytes = 0

    try:
        # Inspect the Git tree directly, not a git archive.
        # This prevents export-ignore from hiding files.
        entries = git_read(
            path,
            deadline,
            "ls-tree", "-r", "-z", sha,
        ).split(b"\x00")

        entries = [entry for entry in entries if entry]

        if len(entries) > MAX_FILES:
            raise ValueError(
                "Repository exceeds security scan file limit"
            )

        for entry in entries:
            metadata, raw_name = entry.split(b"\t", 1)
            mode, kind, object_id = metadata.decode().split()

            filename = raw_name.decode(
                "utf-8", errors="replace"
            )

            if kind != "blob":
                raise ValueError(
                    "Unsupported Git object in security scan"
                )

            size = int(git_read(
                path, deadline,
                "cat-file", "-s", object_id,
            ))

            if size > MAX_FILE_SIZE:
                raise ValueError(
                    "File exceeds security scan size limit"
                )

            if total_bytes + size > MAX_TOTAL_SIZE:
                raise ValueError(
                    "Repository exceeds security scan byte limit"
                )

            content = git_read(
                path, deadline,
                "cat-file", "blob", object_id,
            )

            if len(content) != size:
                raise ValueError("Git object size mismatch")

            scanned += 1
            total_bytes += size

            findings.extend(
                scan_content(filename, content)
            )

            if len(findings) >= MAX_FINDINGS:
                raise ValueError("Finding limit reached")

        return {
            "status": "blocked" if findings else "passed",
            "files_scanned": scanned,
            "bytes_scanned": total_bytes,
            "findings": findings,
            "error": None,
        }

    except Exception as error:
        # Fail closed: incomplete inspection is not a pass.
        return {
            "status": "error",
            "files_scanned": scanned,
            "bytes_scanned": total_bytes,
            "findings": findings[:MAX_FINDINGS],
            "error": type(error).__name__ + (
                ": " + str(error)
                if isinstance(error, ValueError)
                else ": Security inspection incomplete"
            ),
        }


def scan_run(run_id):
    with connect() as db:
        run = db.execute(
            """
            SELECT r.commit_sha, p.disk_path
            FROM pipeline_runs r
            JOIN repositories p
                ON p.id = r.repository_id
            WHERE r.id = %s AND r.status = 'running'
            """,
            (run_id,),
        ).fetchone()

    if not run:
        raise RuntimeError("Active pipeline not found")

    result = scan_commit(
        run["disk_path"],
        run["commit_sha"],
    )

    with connect() as db:
        db.execute(
            """
            INSERT INTO security_scans (
                run_id,
                scanner_version,
                status,
                files_scanned,
                bytes_scanned,
                finding_count,
                findings,
                error
            )
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (run_id)
            DO UPDATE SET
                scanner_version = EXCLUDED.scanner_version,
                status = EXCLUDED.status,
                files_scanned = EXCLUDED.files_scanned,
                bytes_scanned = EXCLUDED.bytes_scanned,
                finding_count = EXCLUDED.finding_count,
                findings = EXCLUDED.findings,
                error = EXCLUDED.error
            """,
            (
                run_id,
                SCANNER_VERSION,
                result["status"],
                result["files_scanned"],
                result["bytes_scanned"],
                len(result["findings"]),
                Jsonb(result["findings"]),
                result["error"],
            ),
        )

    return {
        "status": result["status"],
        "files_scanned": result["files_scanned"],
        "finding_count": len(result["findings"]),
        "error": result["error"],
    }


def security_history(repository_id):
    with connect() as db:
        return db.execute(
            """
            SELECT s.id,
                   s.run_id,
                   s.scanner_version,
                   s.status,
                   s.files_scanned,
                   s.bytes_scanned,
                   s.finding_count,
                   s.error,
                   s.created_at,
                   r.commit_sha,
                   r.branch
            FROM security_scans s
            JOIN pipeline_runs r ON r.id = s.run_id
            WHERE r.repository_id = %s
            ORDER BY s.id DESC
            LIMIT 100
            """,
            (repository_id,),
        ).fetchall()


def security_details(repository_id, run_id):
    with connect() as db:
        return db.execute(
            """
            SELECT s.*, r.commit_sha, r.branch
            FROM security_scans s
            JOIN pipeline_runs r ON r.id = s.run_id
            WHERE r.repository_id = %s
              AND s.run_id = %s
            """,
            (repository_id, run_id),
        ).fetchone()
