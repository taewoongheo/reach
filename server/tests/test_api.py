from app.config import settings


async def test_other_sites_cannot_call_the_api(client):
    assert (await client.get("/health")).status_code == 200
    for ours in (settings.web_url, settings.api_url):
        assert (await client.get("/health", headers={"origin": ours})).status_code == 200
    blocked = await client.get("/health", headers={"origin": "https://example.com"})
    assert blocked.status_code == 403
    renamed = await client.get("/health", headers={"host": "example.com"})
    assert renamed.status_code == 400
