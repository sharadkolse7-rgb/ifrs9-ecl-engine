"""FastAPI scoring service. Run: PYTHONPATH=src uvicorn api.main:app --reload

Example:
  POST /ecl {"pd_12m": 0.03, "lgd": 0.55, "ead": 50000, "stage": 2,
             "remaining_months": 36, "eir": 0.10}
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ecl_engine.methods import single_loan_ecl  # noqa: E402

try:
    from fastapi import FastAPI
    from pydantic import BaseModel, Field
except ImportError:  # API is optional; core engine has no web dependency
    FastAPI = None

if FastAPI is not None:
    app = FastAPI(title="IFRS 9 ECL Engine", version="0.1.0")

    class EclRequest(BaseModel):
        pd_12m: float = Field(ge=0, le=1)
        lgd: float = Field(ge=0, le=1)
        ead: float = Field(ge=0)
        stage: int = Field(ge=1, le=3)
        remaining_months: int = Field(default=36, ge=1, le=120)
        eir: float = Field(default=0.10, ge=0, le=1)
        revolving: bool = False

    @app.get("/health")
    def health():
        return {"status": "ok", "data": "synthetic demonstration"}

    @app.post("/ecl")
    def ecl(req: EclRequest):
        return single_loan_ecl(req.pd_12m, req.lgd, req.ead, req.stage,
                               req.remaining_months, req.eir, req.revolving)
