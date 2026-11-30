import json

import pytest

from fastapi.testclient import TestClient
from main import app

from engines.security.supply_chain import (
    parse_requirements,
    parse_npm_lock,
    create_sbom,
    advisory_finding,
)


def test_python_dependency_discovery():
    result = parse_requirements(
        "requests==2.31.0\n# comment\nFlask==3.0.0\n",
        "requirements.txt",
    )

    assert len(result) == 2
    assert result[1]["name"] == "flask"


def test_unpinned_dependency_rejected():
    with pytest.raises(ValueError):
        parse_requirements(
            "requests>=2.31.0",
            "requirements.txt",
        )


def test_external_requirement_rejected():
    with pytest.raises(ValueError):
        parse_requirements(
            "-r external.txt",
            "requirements.txt",
        )


def test_npm_dependency_discovery():
    lock = {
        "lockfileVersion": 3,
        "packages": {
            "": {"name": "test-project"},
            "node_modules/lodash": {
                "version": "4.17.21",
            },
            "node_modules/@scope/example": {
                "version": "1.0.0",
            },
        },
    }

    result = parse_npm_lock(
        json.dumps(lock),
        "package-lock.json",
    )

    assert len(result) == 2
    assert result[1]["name"] == "@scope/example"


def test_unsupported_lockfile():
    with pytest.raises(ValueError):
        parse_npm_lock(
            '{"lockfileVersion":1}',
            "package-lock.json",
        )


def test_cyclonedx_sbom():
    components = parse_requirements(
        "requests==2.31.0",
        "requirements.txt",
    )

    result = create_sbom(components)

    assert result["bomFormat"] == "CycloneDX"
    assert result["specVersion"] == "1.6"
    assert len(result["components"]) == 1

    assert result["components"][0]["purl"] == (
        "pkg:pypi/requests@2.31.0"
    )


def test_advisory_normalization():
    item = parse_requirements(
        "example==1.0.0",
        "requirements.txt",
    )[0]

    # Synthetic advisory fixture for parser testing only.
    advisory = {
        "id": "TEST-001",
        "summary": "Synthetic advisory",
        "database_specific": {
            "severity": "HIGH",
        },
        "affected": [{
            "package": {
                "name": "example",
                "ecosystem": "PyPI",
            },
            "ranges": [{
                "events": [
                    {"introduced": "0"},
                    {"fixed": "1.1.0"},
                ],
            }],
        }],
    }

    result = advisory_finding(item, advisory)

    assert result["severity"] == "high"
    assert result["reported_fixed_versions"] == [
        "1.1.0"
    ]


def test_unknown_severity_not_invented():
    item = parse_requirements(
        "example==1.0.0",
        "requirements.txt",
    )[0]

    result = advisory_finding(
        item,
        {"id": "TEST-002"},
    )

    assert result["severity"] == "unknown"


def test_supply_chain_authentication():
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/repositories/test/repo/supply-chain"
        )

        assert response.status_code == 401
