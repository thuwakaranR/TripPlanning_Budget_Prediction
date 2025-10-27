# --------------------- PATH FIX: KEEP THESE LINES FIRST ---------------------
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
# ---------------------------------------------------------------------------

import os, types, importlib, pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from bson import ObjectId
import pandas as pd

# --- predictable env (so app.main won't crash) ---
os.environ.setdefault("COHERE_API_KEY", "test-key")
os.environ.setdefault("MONGO_URI", "mongodb://fake")

# --- in-memory mongodb-like collections ---
class _InsertResult:
    def __init__(self, inserted_id):
        self.inserted_id = inserted_id

class _DeleteResult:
    def __init__(self, deleted_count):
        self.deleted_count = deleted_count

class InMemoryCollection:
    def __init__(self):
        self._docs = {}

    def insert_one(self, doc):
        _id = doc.get("_id") or ObjectId()
        doc = {**doc, "_id": _id}
        self._docs[str(_id)] = doc
        return _InsertResult(_id)

    def find(self, query=None):
        query = query or {}
        out = []
        for doc in self._docs.values():
            if all(doc.get(k) == v for k, v in query.items()):
                out.append(doc.copy())
        return out

    def delete_one(self, filt):
        _id = str(filt.get("_id"))
        if _id in self._docs:
            del self._docs[_id]
            return _DeleteResult(1)
        return _DeleteResult(0)

_FAKE_PREDICTIONS = InMemoryCollection()
_FAKE_CONFIRMED = InMemoryCollection()

# --- fake app.database (before import) ---
fake_database = types.ModuleType("app.database")
fake_database.predictions_collection = _FAKE_PREDICTIONS
fake_database.confirmed_plans_collection = _FAKE_CONFIRMED
sys.modules["app.database"] = fake_database

# --- fake app.utils (skip xgboost/joblib/excel) ---
def _fake_load_dataset():
    return pd.DataFrame({"dummy": [1, 2, 3]})

def _fake_predict_budget_multiple_options(
    *, locations, package, total_days, rating_range, travel_companion, max_options=3
):
    combos = []
    for i in range(min(max_options, 2)):
        combos.append({
            "plan": [{
                "Location": (locations[0] if locations else "LOC_X"),
                "Package_ID": f"PKG_{i}",
                "Package_Type": package,
                "Days": min(total_days, 2),
                "Accommodation": 1000.0,
                "Food & Transport": 500.0,
                "Avg_Rating": 4.2,
                "Activities": ["Hiking", "Museum"],
                "Predicted_Budget": "1500.00",
            }],
            "total_days": min(total_days, 2),
            "total_budget": 1500.0,
            "travel_companion": travel_companion,
        })
    return combos

fake_utils = types.ModuleType("app.utils")
fake_utils.load_dataset = _fake_load_dataset
fake_utils.predict_budget_multiple_options = _fake_predict_budget_multiple_options
sys.modules["app.utils"] = fake_utils

# --- fake cohere client ---
class _FakeCohereResponse:
    def __init__(self, text):
        self.text = text

class _FakeCohereClient:
    def __init__(self, api_key):
        self.api_key = api_key
    def chat(self, *, message, model, temperature):
        return _FakeCohereResponse(text=f"Echo: {message}")

fake_cohere = types.ModuleType("cohere")
fake_cohere.Client = _FakeCohereClient
sys.modules["cohere"] = fake_cohere

# --- fixtures using pytest-asyncio + httpx ASGITransport ---
@pytest_asyncio.fixture
async def fastapi_app():
    """
    Imports your FastAPI instance from app.main and returns it.
    Works with asyncio strict mode.
    """
    mod = importlib.import_module("app.main")
    return mod.app

@pytest_asyncio.fixture
async def async_client(fastapi_app):
    """
    httpx async test client for FastAPI with ASGITransport (httpx >= 0.24).
    """
    transport = ASGITransport(app=fastapi_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

# expose the fake collections if you want to assert inserts
@pytest.fixture(scope="session")
def fake_predictions():
    return _FAKE_PREDICTIONS

@pytest.fixture(scope="session")
def fake_confirmed():
    return _FAKE_CONFIRMED
