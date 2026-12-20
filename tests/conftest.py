import os
import tempfile

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["WALLET_MODE"] = "mock"
os.environ["SEED_DEMO"] = "1"
os.environ["BASE_URL"] = "http://testserver"

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def staff(client):
    c = TestClient(app)
    with c:
        r = c.post("/staff/demo-cafe/login", data={"pin": "1234"}, follow_redirects=False)
        assert r.status_code == 303
        yield c
