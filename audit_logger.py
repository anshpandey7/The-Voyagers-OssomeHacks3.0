"""
audit_logger.py
Persistent audit trail for every agent action, ArmorIQ verdict, and trade execution.
Writes to audit_log.jsonl (one JSON object per line) and keeps an in-memory log
for the current session that the frontend can poll.
"""

import json
import os
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel

AUDIT_LOG_PATH = os.path.join(os.path.dirname(__file__), "data", "audit", "audit_log.jsonl")

# ── Schema ────────────────────────────────────────────────────────────────────

class AuditEntry(BaseModel):
    entry_id: str
    timestamp: str
    stage: str                          # "intent_parsed" | "armoriq_check" | "risk_check" | "trade_executed" | "trade_blocked"
    agent: str                          # "analyst" | "risk" | "trader" | "armoriq"
    action: str                         # short description
    verdict: str                        # "ALLOWED" | "BLOCKED" | "INFO"
    intent_snapshot: Optional[dict] = None
    violations: Optional[list] = None
    order_id: Optional[str] = None
    details: Optional[dict] = None

# ── Logger ────────────────────────────────────────────────────────────────────

class AuditLogger:
    """
    Write-once audit log. Every entry is immutable once written.
    The frontend polls /api/audit-log to display the live trail.
    """

    def __init__(self, log_path: str = AUDIT_LOG_PATH):
        self.log_path = log_path
        self._session_log: List[AuditEntry] = []
        os.makedirs(os.path.dirname(log_path), exist_ok=True)

    def log(self, entry: AuditEntry):
        """Write entry to disk and keep in session memory."""
        self._session_log.append(entry)
        with open(self.log_path, "a") as f:
            f.write(entry.model_dump_json() + "\n")

    def log_intent_parsed(self, intent: dict, session_id: str):
        self.log(AuditEntry(
            entry_id=f"{session_id}-intent",
            timestamp=_now(),
            stage="intent_parsed",
            agent="analyst",
            action=f"Parsed instruction: {intent.get('raw_instruction', '')[:60]}",
            verdict="INFO",
            intent_snapshot=intent
        ))

    def log_armoriq_check(self, result: dict, session_id: str):
        self.log(AuditEntry(
            entry_id=f"{session_id}-armoriq",
            timestamp=_now(),
            stage="armoriq_check",
            agent="armoriq",
            action="Intent & policy validation",
            verdict=result.get("verdict", "UNKNOWN"),
            intent_snapshot=result.get("intent_snapshot"),
            violations=result.get("violations"),
            details={"policy_version": result.get("policy_version")}
        ))

    def log_risk_check(self, risk_score: float, exposure_ok: bool, session_id: str):
        self.log(AuditEntry(
            entry_id=f"{session_id}-risk",
            timestamp=_now(),
            stage="risk_check",
            agent="risk",
            action="Exposure and risk scoring",
            verdict="ALLOWED" if exposure_ok else "BLOCKED",
            details={"risk_score": risk_score, "exposure_ok": exposure_ok}
        ))

    def log_trade_executed(self, order: dict, session_id: str):
        self.log(AuditEntry(
            entry_id=f"{session_id}-trade",
            timestamp=_now(),
            stage="trade_executed",
            agent="trader",
            action=f"Order placed via Alpaca: {order.get('side','').upper()} {order.get('qty','')} {order.get('symbol','')}",
            verdict="ALLOWED",
            order_id=order.get("id"),
            details=order
        ))

    def log_trade_blocked(self, reason: str, violations: list, session_id: str):
        self.log(AuditEntry(
            entry_id=f"{session_id}-blocked",
            timestamp=_now(),
            stage="trade_blocked",
            agent="armoriq",
            action=f"Trade blocked: {reason}",
            verdict="BLOCKED",
            violations=violations
        ))

    def get_session_log(self) -> List[dict]:
        return [e.model_dump() for e in self._session_log]

    def get_recent_entries(self, n: int = 50) -> List[dict]:
        """Read last n entries from disk log."""
        if not os.path.exists(self.log_path):
            return []
        with open(self.log_path) as f:
            lines = f.readlines()
        entries = []
        for line in lines[-n:]:
            try:
                entries.append(json.loads(line.strip()))
            except Exception:
                pass
        return entries


def _now() -> str:
    return datetime.utcnow().isoformat() + "Z"


# Singleton for import
audit_logger = AuditLogger()
