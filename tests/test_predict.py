import pytest

@pytest.mark.asyncio
async def test_predict_happy(async_client, fake_predictions):
    payload = {
        "locations": ["LOC_11","LOC_42"],
        "package": "Moderate",
        "total_days": 3,
        "rating_range": "3.0-5.0",
        "travel_companion": "Family"
    }
    r = await async_client.post("/predict", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert "combinations" in body and isinstance(body["combinations"], list)
    # ensured persisted:
    assert len(fake_predictions._docs) >= 1

@pytest.mark.asyncio
async def test_predict_validation(async_client):
    bad = {
        "locations": ["LOC_11"],
        "package": "Moderate",
        "total_days": 3,
        "rating_range": "3.0-5.0",
        "travel_companion": "Alien"  # invalid → 422
    }
    r = await async_client.post("/predict", json=bad)
    assert r.status_code == 422
