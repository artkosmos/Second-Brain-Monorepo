# openspec: t03-feature-modules 2.3
# openspec: t21-async-sqlalchemy 4.1
from httpx2 import AsyncClient


async def test_health_and_info_return_404(api_client: AsyncClient) -> None:
    assert (await api_client.get("/health")).status_code == 404
    assert (await api_client.get("/info")).status_code == 404
