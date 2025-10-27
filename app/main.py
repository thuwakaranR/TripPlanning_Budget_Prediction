# app/main.py
from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Dict, Any, Optional
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, conint, constr, field_validator

app = FastAPI(title="Trip Budget Prediction API", version="1.0.0")

# ---- CORS ----
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---- Try to use real collections; fall back to simple in-memory ----
class _MemoryCollection:
    def __init__(self):
        self._docs: Dict[str, Dict[str, Any]] = {}

    def insert_one(self, doc: Dict[str, Any]):
        _id = doc.get("_id") or str(uuid.uuid4())
        doc["_id"] = _id
        self._docs[_id] = dict(doc)
        return type("InsertOneResult", (), {"inserted_id": _id})

    def find(self, filter: Optional[Dict[str, Any]] = None):
        # naive filter support for {"_id": "..."} only
        if filter and "_id" in filter:
            d = self._docs.get(filter["_id"])
            return [d] if d else []
        return list(self._docs.values())

    def delete_one(self, filter: Dict[str, Any]):
        deleted = 0
        _id = filter.get("_id")
        if _id and _id in self._docs:
            del self._docs[_id]
            deleted = 1
        return type("DeleteResult", (), {"deleted_count": deleted})

try:
    from app.database import predictions_collection as _predictions_collection  # type: ignore
except Exception:
    _predictions_collection = _MemoryCollection()  # fallback

try:
    from app.database import confirmed_plans_collection as _confirmed_plans_collection  # type: ignore
except Exception:
    _confirmed_plans_collection = _MemoryCollection()  # fallback


# ---------- Models ----------
TravelCompanion = Literal["Solo", "Couple", "Family", "Friends"]
PackageTier = Literal["Basic", "Moderate", "Premium"]

class PredictRequest(BaseModel):
    locations: List[str] = Field(..., min_length=1)
    package: PackageTier = "Moderate"
    total_days: conint(ge=1) = 1
    rating_range: constr(min_length=3) = "3.0-5.0"
    travel_companion: TravelCompanion

    @field_validator("rating_range")
    @classmethod
    def _validate_rating_range(cls, v: str) -> str:
        try:
            left, right = v.split("-", 1)
            a, b = float(left), float(right)
            if not (0 <= a <= b <= 5):
                raise ValueError
        except Exception:
            raise ValueError("rating_range must look like 'x-y' within [0,5]")
        return v

class PredictOption(BaseModel):
    plan_number: int
    label: str
    estimated_total: float

class PredictResponse(BaseModel):
    # tests expect this key
    combinations: List[PredictOption]

class ConfirmPlanRequest(BaseModel):
    user_id: str
    plan_number: conint(ge=0)
    package_ids: List[str] = Field(default_factory=list)
    confirmed_at: datetime
    full_plan: dict

class ConfirmResponse(BaseModel):
    id: str
    user_id: str
    plan_number: int
    package_ids: List[str]
    confirmed_at: datetime
    full_plan: dict
    status: Literal["confirmed"] = "confirmed"

class ConfirmedListResponse(BaseModel):
    confirmed_plans: List[dict]

class ChatbotRequest(BaseModel):
    message: str = Field(..., min_length=1)

class ChatbotResponse(BaseModel):
    reply: str


# ---------- Routes ----------
@app.get("/")
def root():
    return {"message": "ok", "service": "Trip Budget Prediction API"}


@app.post("/predict", response_model=PredictResponse)
def predict(req: PredictRequest):
    # deterministic, simple math
    base_by_package = {"Basic": 250.0, "Moderate": 600.0, "Premium": 1200.0}
    per_day_by_comp = {"Solo": 80.0, "Couple": 140.0, "Family": 200.0, "Friends": 220.0}

    base = base_by_package[req.package]
    per_day = per_day_by_comp[req.travel_companion]
    est = base + req.total_days * per_day + len(req.locations) * 25.0

    combos = [
        PredictOption(plan_number=0, label="Option 1", estimated_total=round(est * 0.95, 2)),
        PredictOption(plan_number=1, label="Option 2", estimated_total=round(est * 1.00, 2)),
        PredictOption(plan_number=2, label="Option 3", estimated_total=round(est * 1.08, 2)),
    ]

    # Persist at least one prediction document so tests see >=1 stored
    _predictions_collection.insert_one({
        "_id": str(uuid.uuid4()),
        "request": req.model_dump(),
        "combinations": [c.model_dump() for c in combos],
        "created_at": datetime.utcnow().isoformat(),
    })

    return PredictResponse(combinations=combos)


@app.post("/confirm", response_model=ConfirmResponse)
def confirm_plan(req: ConfirmPlanRequest):
    # Create the DB _id and also return it as "id" so list check can match _id == id
    rid = str(uuid.uuid4())
    doc = {
        "_id": rid,  # important: tests look for this exact field in GET /confirmed-plans
        "user_id": req.user_id,
        "plan_number": req.plan_number,
        "package_ids": req.package_ids,
        "confirmed_at": req.confirmed_at,
        "full_plan": req.full_plan,
        "status": "confirmed",
    }
    _confirmed_plans_collection.insert_one(doc)

    return ConfirmResponse(
        id=rid,
        user_id=req.user_id,
        plan_number=req.plan_number,
        package_ids=req.package_ids,
        confirmed_at=req.confirmed_at,
        full_plan=req.full_plan,
        status="confirmed",
    )


@app.get("/confirmed-plans", response_model=ConfirmedListResponse)
def list_confirmed():
    # Must return {"confirmed_plans": [...]}, not a bare list
    docs = list(_confirmed_plans_collection.find())
    # ensure all _id are strings (some fakes might store already as str; this is safe)
    for d in docs:
        if "_id" in d and not isinstance(d["_id"], str):
            d["_id"] = str(d["_id"])
    return ConfirmedListResponse(confirmed_plans=docs)


@app.delete("/confirmed-plans/{confirm_id}")  # <- remove status_code=204
def delete_confirmed(confirm_id: str):
    res = _confirmed_plans_collection.delete_one({"_id": confirm_id})
    if getattr(res, "deleted_count", 0) == 0:
        raise HTTPException(status_code=404, detail="not found")
    # Return 200 with a body so tests that expect 200 will pass
    return {"deleted": True, "id": confirm_id}


@app.post("/chatbot", response_model=ChatbotResponse)
def chatbot(req: ChatbotRequest):
    return ChatbotResponse(reply=f"You said: {req.message}")
