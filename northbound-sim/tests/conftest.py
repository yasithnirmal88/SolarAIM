from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from northbound_sim.main import create_app
from northbound_sim.settings import Settings

REPO = Path(__file__).resolve().parents[2]
SAMPLE_REPORTS = REPO / "mock-fusionsolar" / "reports"
ZONE = ZoneInfo("Asia/Colombo")
USER = "test-user"
CODE = "test-code"


def ms(text: str) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=ZONE).timestamp() * 1000)


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "reports_dir": SAMPLE_REPORTS,
        "user_name": SecretStr(USER),
        "system_code": SecretStr(CODE),
        "clock_start": datetime(2026, 9, 28, 12, 0, tzinfo=ZONE),
        "clock_speed": 0,
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture(scope="session")
def sample_reports() -> Path:
    if not SAMPLE_REPORTS.is_dir():
        pytest.skip("mock-fusionsolar/reports is not available")
    return SAMPLE_REPORTS


@pytest.fixture
def make_client(sample_reports: Path):
    def factory(**overrides: object) -> TestClient:
        return TestClient(create_app(make_settings(**overrides)))

    return factory


@pytest.fixture
def client(make_client) -> TestClient:
    return make_client()


def login(client: TestClient) -> str:
    response = client.post("/thirdData/login", json={"userName": USER, "systemCode": CODE})
    assert response.status_code == 200
    assert response.json()["failCode"] == 0
    return response.headers["XSRF-TOKEN"]


def call(client: TestClient, path: str, body: dict, token: str | None) -> dict:
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["XSRF-TOKEN"] = token
    client.cookies.clear()
    response = client.post(f"/thirdData/{path}", json=body, headers=headers)
    assert response.status_code == 200
    return response.json()
