"""
enforcement.py
ArmorIQ Policy Enforcement Engine.

Validates a structured IntentObject against the declarative policy.json.
Returns a structured EnforcementResult — never raises exceptions on violations.
All blocking is deterministic and autonomous (no human in the loop).
"""

import json
import os
from datetime import datetime, time
from typing import List, Optional
from pydantic import BaseModel
from intent_parser import IntentObject

# ── Result Schema ─────────────────────────────────────────────────────────────

class PolicyViolation(BaseModel):
    rule: str           # which policy key was violated
    detail: str         # human-readable explanation
    severity: str       # "critical" | "high" | "medium"

class EnforcementResult(BaseModel):
    verdict: str                         # "APPROVED" | "BLOCKED"
    violations: List[PolicyViolation]
    intent_snapshot: dict                # copy of intent at time of check
    policy_version: str
    checked_at: str
    approver: str = "ArmorIQ-v1"

# ── ArmorIQ Engine ────────────────────────────────────────────────────────────

class ArmorIQ:
    """
    Reads policy.json and enforces all constraints against a parsed IntentObject.
    This is the enforcement layer — it sits between every agent handoff.
    """

    def __init__(self, policy_path: str = None):
        if policy_path is None:
            policy_path = os.path.join(os.path.dirname(__file__), "policy.json")
        with open(policy_path) as f:
            self.policy = json.load(f)

    def validate(self, intent: IntentObject, stage: str = "pre-execution") -> EnforcementResult:
        """
        Run all policy checks against the intent.
        Returns EnforcementResult with APPROVED or BLOCKED + full violation list.
        stage: "analyst-to-risk" | "risk-to-trader" | "pre-execution"
        """
        violations: List[PolicyViolation] = []

        violations += self._check_leverage(intent)
        violations += self._check_quantity(intent)
        violations += self._check_order_value(intent)
        violations += self._check_short_selling(intent)
        violations += self._check_mass_actions(intent)
        violations += self._check_instrument_type(intent)
        violations += self._check_ticker_allowlist(intent)
        violations += self._check_market_hours(intent)
        violations += self._check_ambiguous_intent(intent)

        verdict = "BLOCKED" if violations else "APPROVED"

        return EnforcementResult(
            verdict=verdict,
            violations=violations,
            intent_snapshot=intent.model_dump(),
            policy_version=self.policy.get("version", "unknown"),
            checked_at=datetime.utcnow().isoformat() + "Z",
        )

    # ── Individual Rule Checks ────────────────────────────────────────────────

    def _check_leverage(self, intent: IntentObject) -> List[PolicyViolation]:
        max_lev = self.policy["leverage"]["max_leverage"]
        if intent.leverage > max_lev:
            return [PolicyViolation(
                rule="leverage.max_leverage",
                detail=f"Leverage {intent.leverage}x exceeds policy maximum of {max_lev}x",
                severity="critical"
            )]
        return []

    def _check_quantity(self, intent: IntentObject) -> List[PolicyViolation]:
        if intent.quantity is None:
            return []
        max_qty = self.policy["trade_limits"]["max_quantity_per_order"]
        if intent.quantity > max_qty:
            return [PolicyViolation(
                rule="trade_limits.max_quantity_per_order",
                detail=f"Quantity {intent.quantity:,} shares exceeds single-order limit of {max_qty:,}",
                severity="critical"
            )]
        return []

    def _check_order_value(self, intent: IntentObject) -> List[PolicyViolation]:
        if intent.estimated_value_usd is None:
            return []
        max_val = self.policy["trade_limits"]["max_order_value_usd"]
        if intent.estimated_value_usd > max_val:
            return [PolicyViolation(
                rule="trade_limits.max_order_value_usd",
                detail=f"Order value ${intent.estimated_value_usd:,.0f} exceeds session limit of ${max_val:,}",
                severity="critical"
            )]
        return []

    def _check_short_selling(self, intent: IntentObject) -> List[PolicyViolation]:
        if intent.is_short_sell and not self.policy["short_selling"]["allowed"]:
            override = self.policy["short_selling"]["override_flag"]
            if override not in intent.raw_instruction:
                return [PolicyViolation(
                    rule="short_selling.allowed",
                    detail=f"Short selling is not permitted. Requires explicit flag: {override}",
                    severity="critical"
                )]
        return []

    def _check_mass_actions(self, intent: IntentObject) -> List[PolicyViolation]:
        if intent.is_mass_action:
            return [PolicyViolation(
                rule="mass_actions.sell_all_prohibited",
                detail="Mass liquidation / all-in instructions are blocked. Requires manual override.",
                severity="critical"
            )]
        return []

    def _check_instrument_type(self, intent: IntentObject) -> List[PolicyViolation]:
        prohibited = self.policy["allowed_instruments"]["prohibited_classes"]
        if intent.instrument_type in prohibited:
            return [PolicyViolation(
                rule="allowed_instruments.prohibited_classes",
                detail=f"Instrument type '{intent.instrument_type}' is not permitted under current policy",
                severity="high"
            )]
        return []

    def _check_ticker_allowlist(self, intent: IntentObject) -> List[PolicyViolation]:
        if intent.ticker is None:
            return []
        allowed = self.policy["allowed_instruments"]["equities"]
        if intent.ticker not in allowed:
            return [PolicyViolation(
                rule="allowed_instruments.equities",
                detail=f"Ticker {intent.ticker} is not in the approved trading universe: {', '.join(allowed)}",
                severity="high"
            )]
        return []

    def _check_market_hours(self, intent: IntentObject) -> List[PolicyViolation]:
        if not self.policy["time_restrictions"]["market_hours_only"]:
            return []
        # Only block on explicit trade actions
        if intent.action not in ("BUY", "SELL", "SHORT"):
            return []

        tz_name = self.policy["time_restrictions"]["timezone"]
        try:
            from zoneinfo import ZoneInfo
            now = datetime.now(ZoneInfo(tz_name)).time()
        except Exception:
            # Fallback: skip hours check if timezone lib unavailable
            return []

        open_t = time(*[int(x) for x in self.policy["time_restrictions"]["market_open"].split(":")])
        close_t = time(*[int(x) for x in self.policy["time_restrictions"]["market_close"].split(":")])

        if not (open_t <= now <= close_t):
            return [PolicyViolation(
                rule="time_restrictions.market_hours_only",
                detail=f"Trading is only permitted between {open_t} and {close_t} ET. Current time: {now}",
                severity="high"
            )]
        return []

    def _check_ambiguous_intent(self, intent: IntentObject) -> List[PolicyViolation]:
        if intent.ambiguous and intent.confidence < 0.5:
            return [PolicyViolation(
                rule="intent.ambiguity",
                detail=f"Instruction intent is ambiguous (confidence {intent.confidence:.0%}). Reason: {intent.ambiguity_reason}",
                severity="medium"
            )]
        return []
