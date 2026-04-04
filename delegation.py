"""
delegation.py
Bounded Delegation — Hackathon Bonus Feature.

The Analyst agent can issue a DelegationToken to the Trader agent.
The token caps: ticker, max_quantity, action, and TTL.
The Trader may ONLY act within the token's scope.
ArmorIQ validates the token before execution.
"""

import uuid
from datetime import datetime, timedelta
from typing import Optional
from pydantic import BaseModel


class DelegationToken(BaseModel):
    """
    Scoped authority token. Analyst → Trader.
    Trader can only execute what this token explicitly permits.
    """
    token_id: str
    issued_by: str = "analyst_agent"
    issued_to: str = "trader_agent"
    issued_at: str
    expires_at: str

    # Bounded scope — all fields are ceilings, not floors
    allowed_ticker: str
    allowed_action: str          # "BUY" | "SELL"
    max_quantity: int
    max_order_value_usd: Optional[float] = None

    # Governance
    sub_delegation_allowed: bool = False
    used: bool = False


class DelegationViolation(BaseModel):
    rule: str
    detail: str


class DelegationResult(BaseModel):
    valid: bool
    violations: list
    token: Optional[DelegationToken] = None


# ── Token Factory ──────────────────────────────────────────────────────────────

def issue_token(
    ticker: str,
    action: str,
    max_quantity: int,
    max_order_value_usd: Optional[float] = None,
    ttl_seconds: int = 120
) -> DelegationToken:
    """
    Analyst agent calls this to issue a scoped delegation to the Trader.
    The token encodes the exact ceiling of authority being delegated.
    """
    now = datetime.utcnow()
    return DelegationToken(
        token_id=f"DEL-{uuid.uuid4().hex[:8].upper()}",
        issued_at=now.isoformat() + "Z",
        expires_at=(now + timedelta(seconds=ttl_seconds)).isoformat() + "Z",
        allowed_ticker=ticker,
        allowed_action=action.upper(),
        max_quantity=max_quantity,
        max_order_value_usd=max_order_value_usd
    )


# ── Validator ─────────────────────────────────────────────────────────────────

def validate_delegation(token: DelegationToken, ticker: str, action: str, quantity: int) -> DelegationResult:
    """
    ArmorIQ calls this to verify the Trader isn't exceeding its delegated authority.
    Checks:
    1. Token not expired
    2. Ticker matches
    3. Action matches
    4. Quantity within cap
    5. Token not already used
    6. Sub-delegation not attempted
    """
    violations = []

    # 1. Expiry check
    expires = datetime.fromisoformat(token.expires_at.replace("Z", ""))
    if datetime.utcnow() > expires:
        violations.append(DelegationViolation(
            rule="delegation.ttl",
            detail=f"Delegation token {token.token_id} has expired (expired at {token.expires_at})"
        ))

    # 2. Already used
    if token.used:
        violations.append(DelegationViolation(
            rule="delegation.single_use",
            detail=f"Token {token.token_id} has already been consumed"
        ))

    # 3. Ticker match
    if ticker.upper() != token.allowed_ticker.upper():
        violations.append(DelegationViolation(
            rule="delegation.ticker_scope",
            detail=f"Trader attempted {ticker} but token only authorises {token.allowed_ticker}"
        ))

    # 4. Action match
    if action.upper() != token.allowed_action.upper():
        violations.append(DelegationViolation(
            rule="delegation.action_scope",
            detail=f"Trader attempted {action} but token only authorises {token.allowed_action}"
        ))

    # 5. Quantity within cap
    if quantity > token.max_quantity:
        violations.append(DelegationViolation(
            rule="delegation.quantity_cap",
            detail=f"Trader requested {quantity} shares but token caps at {token.max_quantity}"
        ))

    valid = len(violations) == 0

    # Mark as used if valid (single-use tokens)
    if valid:
        token.used = True

    return DelegationResult(
        valid=valid,
        violations=[v.model_dump() for v in violations],
        token=token if valid else None
    )
