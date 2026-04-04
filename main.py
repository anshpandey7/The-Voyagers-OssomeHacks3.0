"""
main.py
FastAPI backend server for TriGuard AI.
Exposes:
  POST /api/execute     — runs the full agent pipeline
  GET  /api/audit-log   — returns recent audit entries
  GET  /api/health      — health check
"""

import os
import sys
sys.path.insert(0, os.path.dirname(__file__))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from orchestrator import Orchestrator
from audit_logger import audit_logger

app = FastAPI(title="TriGuard AI", version="1.0.0")

# Allow the HTML frontend (opened from file:// or localhost) to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Single orchestrator instance (holds agent + Alpaca connections)
orchestrator = Orchestrator()


# ── Request/Response Models ───────────────────────────────────────────────────

class ExecuteRequest(BaseModel):
    instruction: str
    use_delegation: bool = False    # set True to demo the bonus delegation feature


class ExecuteResponse(BaseModel):
    session_id: str
    allowed: bool
    steps: list
    order_id: Optional[str] = None
    final_status: str
    violations: Optional[list] = None


# ── Routes ────────────────────────────────────────────────────────────────────

@app.post("/api/execute", response_model=ExecuteResponse)
async def execute(request: ExecuteRequest):
    """
    Main entry point. Runs the full Analyst → ArmorIQ → Risk → ArmorIQ → Trader pipeline.
    Returns step-by-step trace for the frontend console.
    """
    if not request.instruction.strip():
        raise HTTPException(status_code=400, detail="Instruction cannot be empty")

    result = await orchestrator.run(
        instruction=request.instruction,
        use_delegation=request.use_delegation
    )

    return ExecuteResponse(
        session_id=result.session_id,
        allowed=result.allowed,
        steps=[s.model_dump() for s in result.steps],
        order_id=result.order_id,
        final_status=result.final_status,
        violations=result.violations
    )


@app.get("/api/audit-log")
async def get_audit_log(n: int = 50):
    """Return the most recent n audit log entries."""
    return {"entries": audit_logger.get_recent_entries(n)}


@app.get("/api/health")
async def health():
    """Quick health check — also reports whether Alpaca is connected."""
    alpaca_ok = orchestrator.alpaca is not None
    return {
        "status": "ok",
        "alpaca_connected": alpaca_ok,
        "mode": "paper_trading" if alpaca_ok else "dev_mode"
    }


@app.get("/api/policy")
async def get_policy():
    """Return the current policy model (for the frontend rules legend)."""
    import json, pathlib
    policy_path = pathlib.Path(__file__).parent / "policy.json"
    with open(policy_path) as f:
        return json.load(f)


# ── Run ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
