import pytest

@pytest.mark.asyncio
async def test_chatbot(async_client):
    r = await async_client.post("/chatbot", json={"message":"Hello bot"})
    assert r.status_code == 200
    body = r.json()
    assert "reply" in body
    assert "Hello bot" in body["reply"]  # fake echoes input
