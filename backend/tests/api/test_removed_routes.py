# openspec: t03-feature-modules 2.3
from fastapi.testclient import TestClient


def test_health_and_info_return_404(api_client: TestClient) -> None:
    assert api_client.get("/health").status_code == 404
    assert api_client.get("/info").status_code == 404
