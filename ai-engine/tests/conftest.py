"""Fixtures only. Test doubles live in helpers.py."""
import pytest
from fastapi.testclient import TestClient

from al_ai_engine.service import Settings, create_app

from helpers import FakeLoader, StubAvm, make_payload


@pytest.fixture
def payload():
    return make_payload()


@pytest.fixture
def client():
    """Mock path: AVM disabled, no artefacts required."""
    with TestClient(create_app(Settings(enabled=False))) as c:
        yield c


@pytest.fixture
def avm_client():
    """AVM path: stub model injected through the loader."""
    with TestClient(create_app(Settings(), loader=FakeLoader(StubAvm()))) as c:
        yield c