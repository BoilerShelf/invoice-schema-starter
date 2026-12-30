import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from main import create_app
from tests.fake_openai import FakeOpenAI

# A test must never pick up a real key or a developer's own settings.
ENVIRONMENT = (
    "MODEL_PROVIDER",
    "MODEL_NAME",
    "MODEL_API_KEY",
    "MODEL_FACTORY",
    "MODEL_TIMEOUT_SECONDS",
    "AMOUNT_TOLERANCE",
    "OPENAI_API_KEY",
    "GOOGLE_API_KEY",
    "ANTHROPIC_API_KEY",
    "GROQ_API_KEY",
    "OCR_PROVIDER",
    "OCR_MODEL_NAME",
    "OCR_TIMEOUT_SECONDS",
    "OPENAI_API_BASE",
    "OPENAI_BASE_URL",
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in ENVIRONMENT:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def settings() -> Settings:
    """No .env file and no key. A test may change a value."""
    return Settings(_env_file=None)


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    return app


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


@pytest.fixture
def fake_openai(monkeypatch):
    """The real provider libraries, pointed at a server on this machine."""
    server = FakeOpenAI()
    monkeypatch.setenv("OPENAI_BASE_URL", server.url)
    monkeypatch.setenv("OPENAI_API_BASE", server.url)
    yield server
    server.close()
