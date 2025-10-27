import pytest
from datetime import datetime

@pytest.mark.asyncio
async def test_confirm_list_delete(async_client):
    # confirm
    payload = {
        "user_id": "u123",
        "plan_number": 0,
        "package_ids": ["PKG_1","PKG_2"],
        "confirmed_at": datetime.utcnow().isoformat(),
        "full_plan": {"foo":"bar"}
    }
    r1 = await async_client.post("/confirm", json=payload)
    assert r1.status_code == 200
    rid = r1.json().get("id")
    assert rid

    # list all
    r2 = await async_client.get("/confirmed-plans")
    assert r2.status_code == 200
    all_plans = r2.json()["confirmed_plans"]
    assert any(p["_id"] == rid for p in all_plans)

    # list by user
    r3 = await async_client.get("/confirmed-plans", params={"user_id":"u123"})
    assert r3.status_code == 200
    only_user = r3.json()["confirmed_plans"]
    assert all(p.get("user_id") == "u123" for p in only_user)

    # delete
    r4 = await async_client.delete(f"/confirmed-plans/{rid}")
    assert r4.status_code == 200

    # delete again → not found or server branch
    r5 = await async_client.delete(f"/confirmed-plans/{rid}")
    assert r5.status_code in (404, 500)
