import json
import re
import subprocess
import time
import urllib.request

from uuid import uuid4
from datetime import datetime, timezone
from pathlib import PurePosixPath
from urllib.parse import quote

from psycopg.types.json import Jsonb
from auth.identity import connect


OSV_URL = "https://api.osv.dev/v1/query"

MAX_COMPONENTS = 300
MAX_MANIFESTS = 30
MAX_MANIFEST_SIZE = 2 * 1024 * 1024

ENGINE_VERSION = "1.0.0"


def initialize_supply_chain_schema():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS supply_chain_scans (
                id BIGSERIAL PRIMARY KEY,
                run_id BIGINT NOT NULL UNIQUE
                    REFERENCES pipeline_runs(id)
                    ON DELETE CASCADE,
                engine_version TEXT NOT NULL,
                status TEXT NOT NULL,
                component_count INTEGER NOT NULL,
                vulnerability_count INTEGER NOT NULL,
                components JSONB NOT NULL,
                findings JSONB NOT NULL,
                coverage JSONB NOT NULL,
                sbom JSONB NOT NULL,
                error TEXT,
                created_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)


def normalize_package(ecosystem, name):
    if ecosystem == "PyPI":
        return re.sub(
            r"[-_.]+", "-", name
        ).lower()

    return name.lower()


def component(ecosystem, name, version, source):
    if not isinstance(name, str):
        raise ValueError("Invalid dependency name")

    if not isinstance(version, str):
        raise ValueError("Invalid dependency version")

    name = normalize_package(ecosystem, name)

    if not re.fullmatch(
        r"(?:@[a-z0-9._-]+/)?[a-z0-9._-]+",
        name,
    ):
        raise ValueError("Unsupported dependency name")

    if not re.fullmatch(
        r"[0-9][A-Za-z0-9.+!_-]{0,127}",
        version,
    ):
        raise ValueError("Dependency version is not exact")

    return {
        "ecosystem": ecosystem,
        "name": name,
        "version": version,
        "source": source,
    }


def parse_requirements(content, source):
    dependencies = []

    for line in content.splitlines():
        line = line.strip()

        if not line or line.startswith("#"):
            continue

        line = re.split(r"\s+#", line, maxsplit=1)[0]

        match = re.fullmatch(
            r"([A-Za-z0-9_.-]+)"
            r"(?:\[[A-Za-z0-9_,.-]+\])?"
            r"\s*==\s*"
            r"([0-9][A-Za-z0-9.+!_-]*)",
            line,
        )

        if not match:
            raise ValueError(
                "Unsupported or unpinned Python requirement"
            )

        dependencies.append(component(
            "PyPI",
            match.group(1),
            match.group(2),
            source,
        ))

    return dependencies


def parse_npm_lock(content, source):
    data = json.loads(content)

    if not isinstance(data, dict):
        raise ValueError("Invalid npm lockfile")

    packages = data.get("packages")

    if (
        data.get("lockfileVersion") not in (2, 3)
        or not isinstance(packages, dict)
    ):
        raise ValueError(
            "Only npm lockfile versions 2 and 3 are supported"
        )

    dependencies = []

    for path, metadata in packages.items():
        if not path:
            continue

        if not isinstance(metadata, dict):
            raise ValueError("Invalid npm package metadata")

        if metadata.get("link"):
            raise ValueError(
                "Linked npm packages are unsupported"
            )

        if "node_modules/" not in path:
            raise ValueError(
                "Unsupported npm package location"
            )

        name = metadata.get(
            "name",
            path.rsplit("node_modules/", 1)[-1],
        )

        version = metadata.get("version")

        resolved = metadata.get("resolved", "")

        if not isinstance(resolved, str):
            raise ValueError("Invalid npm resolution")

        if resolved and not resolved.startswith(
            "https://registry.npmjs.org/"
        ):
            raise ValueError(
                "Nonstandard npm package source"
            )

        dependencies.append(component(
            "npm",
            name,
            version,
            source,
        ))

    return dependencies


def git_read(path, *args):
    return subprocess.run(
        ["git", "--git-dir", str(path), *args],
        capture_output=True,
        check=True,
        timeout=15,
    ).stdout


def discover_dependencies(path, sha):
    records = git_read(
        path,
        "ls-tree", "-r", "-z", sha,
    ).split(b"\x00")

    manifest_objects = {}
    manifests = []
    components = []

    unsupported = {
        "poetry.lock",
        "Pipfile",
        "Pipfile.lock",
        "uv.lock",
        "pdm.lock",
        "yarn.lock",
        "pnpm-lock.yaml",
        "bun.lock",
        "bun.lockb",
        "go.mod",
        "Cargo.toml",
        "pom.xml",
        "Gemfile",
        "composer.json",
        "setup.py",
        "setup.cfg",
    }

    for record in records:
        if not record:
            continue

        metadata, filename = record.split(b"\t", 1)
        mode, kind, object_id = metadata.decode().split()

        name = filename.decode("utf-8", errors="strict")
        basename = PurePosixPath(name).name

        if basename in unsupported:
            raise ValueError(
                "Unsupported dependency manifest detected"
            )

        if basename == "pyproject.toml":
            raise ValueError(
                "pyproject.toml dependency analysis unsupported"
            )

        recognized = (
            basename == "package.json"
            or basename == "package-lock.json"
            or basename == "requirements.txt"
            or (
                basename.startswith("requirements-")
                and basename.endswith(".txt")
            )
        )

        if not recognized:
            continue

        if kind != "blob" or mode not in {"100644", "100755"}:
            raise ValueError("Unsafe dependency manifest")

        manifest_objects[name] = object_id

    if len(manifest_objects) > MAX_MANIFESTS:
        raise ValueError("Manifest limit exceeded")

    for name, object_id in manifest_objects.items():
        basename = PurePosixPath(name).name

        if basename == "package.json":
            lock = str(
                PurePosixPath(name).with_name(
                    "package-lock.json"
                )
            )

            if lock not in manifest_objects:
                raise ValueError(
                    "npm project requires package-lock.json"
                )

            continue

        size = int(git_read(
            path, "cat-file", "-s", object_id
        ))

        if size > MAX_MANIFEST_SIZE:
            raise ValueError("Manifest exceeds size limit")

        content = git_read(
            path, "cat-file", "blob", object_id
        ).decode("utf-8")

        if basename == "package-lock.json":
            found = parse_npm_lock(content, name)

        else:
            found = parse_requirements(content, name)

        components.extend(found)
        manifests.append(name)

        if len(components) > MAX_COMPONENTS:
            raise ValueError("Component limit exceeded")

    unique = {}

    for item in components:
        key = (
            item["ecosystem"],
            item["name"],
            item["version"],
        )

        if key not in unique:
            unique[key] = {
                **item,
                "sources": [],
            }

        unique[key]["sources"].append(
            item["source"]
        )

    return list(unique.values()), {
        "manifests": manifests,
        "scope": "supported committed dependency manifests",
        "complete_runtime_inventory": False,
        "transitive_python_dependencies_resolved": False,
    }


def package_url(item):
    ecosystem = {
        "PyPI": "pypi",
        "npm": "npm",
    }[item["ecosystem"]]

    return (
        "pkg:"
        + ecosystem
        + "/"
        + quote(item["name"], safe="/")
        + "@"
        + quote(item["version"], safe="")
    )


def create_sbom(components):
    return {
        "$schema": (
            "http://cyclonedx.org/schema/bom-1.6.schema.json"
        ),
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": "urn:uuid:" + str(uuid4()),
        "version": 1,
        "metadata": {
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat(),
            "tools": {
                "components": [{
                    "type": "application",
                    "name": "STRATUM Supply Chain Engine",
                    "version": ENGINE_VERSION,
                }],
            },
        },
        "components": [
            {
                "type": "library",
                "bom-ref": package_url(item),
                "name": item["name"],
                "version": item["version"],
                "purl": package_url(item),
                "properties": [
                    {
                        "name": "stratum:manifest",
                        "value": source,
                    }
                    for source in item.get(
                        "sources",
                        [item["source"]],
                    )
                ],
            }
            for item in components
        ],
    }


def query_osv(item, deadline):
    vulnerabilities = []
    page_token = None
    seen = set()

    for _ in range(10):
        remaining = deadline - time.monotonic()

        if remaining <= 0:
            raise TimeoutError(
                "Vulnerability inspection timed out"
            )

        payload = {
            "package": {
                "name": item["name"],
                "ecosystem": item["ecosystem"],
            },
            "version": item["version"],
        }

        if page_token:
            payload["page_token"] = page_token

        request = urllib.request.Request(
            OSV_URL,
            data=json.dumps(payload).encode(),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )

        with urllib.request.urlopen(
            request,
            timeout=min(15, remaining),
        ) as response:
            raw = response.read(
                4 * 1024 * 1024 + 1
            )

        if len(raw) > 4 * 1024 * 1024:
            raise ValueError("OSV response exceeds limit")

        data = json.loads(raw)

        if not isinstance(data, dict):
            raise ValueError("Invalid OSV response")

        records = data.get("vulns", [])

        if not isinstance(records, list):
            raise ValueError("Invalid advisory records")

        for record in records:
            if not isinstance(record, dict) or not record.get("id"):
                raise ValueError("Invalid advisory record")

            if record.get("withdrawn"):
                continue

            if record["id"] in seen:
                continue

            seen.add(record["id"])
            vulnerabilities.append(record)

        page_token = data.get("next_page_token")

        if not page_token:
            return vulnerabilities

    raise ValueError("OSV pagination limit exceeded")


def advisory_finding(item, advisory):
    fixed_versions = set()

    for affected in advisory.get("affected", []):
        package = affected.get("package", {})

        if package.get("ecosystem") != item["ecosystem"]:
            continue

        if normalize_package(
            item["ecosystem"],
            package.get("name", ""),
        ) != item["name"]:
            continue

        for affected_range in affected.get("ranges", []):
            for event in affected_range.get("events", []):
                if event.get("fixed"):
                    fixed_versions.add(event["fixed"])

    severity = str(
        advisory.get(
            "database_specific", {}
        ).get("severity", "UNKNOWN")
    ).lower()

    if severity == "moderate":
        severity = "medium"

    if severity not in {
        "critical", "high", "medium", "low"
    }:
        severity = "unknown"

    return {
        "id": advisory["id"],
        "aliases": advisory.get("aliases", []),
        "package": item["name"],
        "version": item["version"],
        "ecosystem": item["ecosystem"],
        "severity": severity,
        "severity_vectors": advisory.get("severity", []),
        "summary": advisory.get(
            "summary", "Published vulnerability advisory"
        )[:1000],
        "reported_fixed_versions": sorted(fixed_versions),
        "reference": (
            "https://osv.dev/vulnerability/"
            + quote(advisory["id"], safe="")
        ),
        "remediation": (
            "Review the advisory and select a compatible "
            "non-vulnerable version before releasing."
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
            WHERE r.id = %s
              AND r.status = 'running'
            """,
            (run_id,),
        ).fetchone()

    if not run:
        raise RuntimeError("Active pipeline not found")

    components = []
    findings = []
    coverage = {}
    error = None

    try:
        components, coverage = discover_dependencies(
            run["disk_path"],
            run["commit_sha"],
        )

        deadline = time.monotonic() + 120

        for item in components:
            advisories = query_osv(item, deadline)

            findings.extend(
                advisory_finding(item, advisory)
                for advisory in advisories
            )

        status = "blocked" if findings else "passed"

        coverage["advisory_queries_completed"] = True

    except Exception as exc:
        status = "error"
        coverage["advisory_queries_completed"] = False

        error = (
            str(exc)[:500]
            if isinstance(exc, ValueError)
            else type(exc).__name__
            + ": Supply chain inspection incomplete"
        )

    sbom = create_sbom(components)

    with connect() as db:
        db.execute(
            """
            INSERT INTO supply_chain_scans (
                run_id,
                engine_version,
                status,
                component_count,
                vulnerability_count,
                components,
                findings,
                coverage,
                sbom,
                error
            )
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (run_id)
            DO UPDATE SET
                status = EXCLUDED.status,
                component_count = EXCLUDED.component_count,
                vulnerability_count =
                    EXCLUDED.vulnerability_count,
                components = EXCLUDED.components,
                findings = EXCLUDED.findings,
                coverage = EXCLUDED.coverage,
                sbom = EXCLUDED.sbom,
                error = EXCLUDED.error
            """,
            (
                run_id,
                ENGINE_VERSION,
                status,
                len(components),
                len(findings),
                Jsonb(components),
                Jsonb(findings),
                Jsonb(coverage),
                Jsonb(sbom),
                error,
            ),
        )

    return {
        "status": status,
        "component_count": len(components),
        "vulnerability_count": len(findings),
        "error": error,
    }


def history(repository_id):
    with connect() as db:
        return db.execute(
            """
            SELECT s.id,
                   s.run_id,
                   s.status,
                   s.component_count,
                   s.vulnerability_count,
                   s.engine_version,
                   s.error,
                   s.created_at,
                   r.commit_sha
            FROM supply_chain_scans s
            JOIN pipeline_runs r ON r.id = s.run_id
            WHERE r.repository_id = %s
            ORDER BY s.id DESC
            LIMIT 100
            """,
            (repository_id,),
        ).fetchall()


def details(repository_id, run_id):
    with connect() as db:
        return db.execute(
            """
            SELECT s.*, r.commit_sha
            FROM supply_chain_scans s
            JOIN pipeline_runs r ON r.id = s.run_id
            WHERE r.repository_id = %s
              AND s.run_id = %s
            """,
            (repository_id, run_id),
        ).fetchone()
