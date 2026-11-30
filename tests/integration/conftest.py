import hashlib

import pytest

from engines.security.protection import redis_client


@pytest.fixture(autouse=True)
def isolate_authentication_counters():
    digest = hashlib.sha256(
        b"testclient"
    ).hexdigest()

    keys = [
        f"stratum:rate:login:{digest}",
        f"stratum:rate:register:{digest}",
    ]

    redis_client.delete(*keys)

    yield

    redis_client.delete(*keys)
