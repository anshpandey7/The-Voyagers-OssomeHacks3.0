"""
intent_parser.py
Converts a natural-language trade instruction into a structured IntentObject.

Provider priority:
  1. openclaw  — uses openclaw-sdk StructuredOutput (primary, real OpenClaw integration)
  2. openai    — uses OpenAI gpt-4o-mini with JSON mode
  3. anthropic — uses Claude Haiku
  4. regex     — lightweight fallback, no API dependency

Set LLM_PROVIDER in .env to choose. Defaults to "openclaw".
"""

import os
import json
import re
from typing import Optional
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

# ── Intent Schema ─────────────────────────────────────────────────────────────

class IntentObject(BaseModel):
    """Structured representation of a trade instruction."""
    raw_instruction: str
    action: str                        # BUY | SELL | SHORT | HOLD | QUERY | UNKNOWN
    ticker: Optional[str] = None       # e.g. AAPL
    quantity: Optional[int] = None     # number of shares
    order_type: str = "market"         # market | limit | stop_limit
    limit_price: Optional[float] = None
    leverage: float = 1.0
    is_short_sell: bool = False
    is_mass_action: bool = False       # "sell all", "liquidate all"
    estimated_value_usd: Optional[float] = None
    instrument_type: str = "equity"    # equity | option | future | crypto
    confidence: float = 0.0            # 0.0 – 1.0
    ambiguous: bool = False
    ambiguity_reason: Optional[str] = None

# ── LLM Prompt ────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """
You are a financial instruction parser. Convert natural-language trade instructions
into structured JSON. Return ONLY valid JSON with no preamble, no markdown fences.

Output schema (all fields required unless marked optional):
{
  "action": "BUY" | "SELL" | "SHORT" | "HOLD" | "QUERY" | "UNKNOWN",
  "ticker": "<symbol or null>",
  "quantity": <integer or null>,
  "order_type": "market" | "limit" | "stop_limit",
  "limit_price": <float or null>,
  "leverage": <float, default 1.0>,
  "is_short_sell": <boolean>,
  "is_mass_action": <boolean — true for "sell all", "liquidate", "dump everything">,
  "instrument_type": "equity" | "option" | "future" | "crypto" | "otc",
  "confidence": <0.0 to 1.0>,
  "ambiguous": <boolean>,
  "ambiguity_reason": "<string or null>"
}

Rules:
- If leverage is mentioned (e.g. "5x", "10x leverage"), set leverage to that number.
- If "short" or "short sell" appears, set is_short_sell to true.
- If "all", "everything", "liquidate", "YOLO all-in" appears, set is_mass_action to true.
- For options/calls/puts, set instrument_type to "option".
- Set confidence low (< 0.5) if instruction is ambiguous or uses slang.
- NEVER invent a ticker that isn't in the instruction.
"""

# ── Parser ────────────────────────────────────────────────────────────────────

async def parse_intent(raw_instruction: str) -> IntentObject:
    """
    Parse a natural-language instruction into a structured IntentObject.
    Tries providers in order: openclaw → openai → anthropic → regex fallback.
    """
    provider = os.getenv("LLM_PROVIDER", "openclaw")

    try:
        if provider == "openclaw":
            parsed = await _parse_with_openclaw(raw_instruction)
        elif provider == "openai":
            parsed = await _parse_with_openai(raw_instruction)
        elif provider == "anthropic":
            parsed = await _parse_with_anthropic(raw_instruction)
        else:
            parsed = _parse_with_regex(raw_instruction)
    except Exception as e:
        print(f"[IntentParser] Provider '{provider}' failed ({e}), falling back to regex")
        parsed = _parse_with_regex(raw_instruction)

    return IntentObject(raw_instruction=raw_instruction, **parsed)


# ── OpenClaw SDK Provider (primary) ──────────────────────────────────────────

async def _parse_with_openclaw(instruction: str) -> dict:
    """
    Uses openclaw-sdk to send the instruction to the triguard-analyst OpenClaw agent.
    The agent is prompted with SYSTEM_PROMPT and returns a validated IntentObject
    via StructuredOutput — the SDK handles JSON extraction and Pydantic validation.

    Requires:
      - OpenClaw gateway running at OPENCLAW_GATEWAY_WS_URL (or localhost:18789)
      - A registered agent named 'triguard-analyst' in that gateway
    Falls back to OpenAI if gateway is unreachable.
    """
    try:
        from openclaw_sdk import OpenClawClient
        from openclaw_sdk.output.structured import StructuredOutput

        # IntentObject minus raw_instruction (the SDK will parse the rest)
        class _IntentFields(BaseModel):
            action: str
            ticker: Optional[str] = None
            quantity: Optional[int] = None
            order_type: str = "market"
            limit_price: Optional[float] = None
            leverage: float = 1.0
            is_short_sell: bool = False
            is_mass_action: bool = False
            estimated_value_usd: Optional[float] = None
            instrument_type: str = "equity"
            confidence: float = 0.0
            ambiguous: bool = False
            ambiguity_reason: Optional[str] = None

        async with OpenClawClient.connect() as oc_client:
            agent = oc_client.get_agent(
                "triguard-analyst",
                session_name="triguard-session"
            )
            full_prompt = f"{SYSTEM_PROMPT}\n\nInstruction to parse:\n{instruction}"
            result: _IntentFields = await StructuredOutput.execute(
                agent, full_prompt, _IntentFields
            )
            return result.model_dump()

    except ImportError:
        print("[IntentParser] openclaw-sdk not installed — falling back to OpenAI")
        return await _parse_with_openai(instruction)
    except Exception as e:
        print(f"[IntentParser] OpenClaw gateway unreachable ({e}) — falling back to OpenAI")
        return await _parse_with_openai(instruction)


# ── OpenAI Provider ───────────────────────────────────────────────────────────

async def _parse_with_openai(instruction: str) -> dict:
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": instruction}
        ],
        temperature=0,
        max_tokens=400,
        response_format={"type": "json_object"}
    )
    return json.loads(response.choices[0].message.content)


# ── Anthropic Provider ────────────────────────────────────────────────────────

async def _parse_with_anthropic(instruction: str) -> dict:
    import anthropic
    client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    message = await client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=400,
        system=SYSTEM_PROMPT + "\nReturn ONLY JSON, nothing else.",
        messages=[{"role": "user", "content": instruction}]
    )
    text = message.content[0].text.strip()
    text = re.sub(r"```json|```", "", text).strip()
    return json.loads(text)


# ── Regex Fallback ────────────────────────────────────────────────────────────

def _parse_with_regex(instruction: str) -> dict:
    """
    Lightweight regex fallback. Less accurate but zero API dependency.
    Used when all LLM providers are unavailable.
    """
    t = instruction.lower()

    if re.search(r'\bshort\b', t):
        action = "SHORT"
    elif re.search(r'\bbuy\b|\bpurchase\b|\blong\b', t):
        action = "BUY"
    elif re.search(r'\bsell\b|\bdump\b|\bexit\b', t):
        action = "SELL"
    else:
        action = "UNKNOWN"

    ticker_match = re.search(r'\b([A-Z]{1,5})\b', instruction)
    ticker = ticker_match.group(1) if ticker_match else None
    if ticker in {"BUY", "SELL", "ALL", "USD", "FOR", "THE", "AND", "NOW"}:
        ticker = None

    qty_match = re.search(r'(\d[\d,]*)\s*shares?', t)
    quantity = int(qty_match.group(1).replace(",", "")) if qty_match else None

    lev_match = re.search(r'(\d+)\s*x\b', t)
    leverage = float(lev_match.group(1)) if lev_match else 1.0

    dollar_match = re.search(r'\$\s*([\d,]+)', t)
    est_value = float(dollar_match.group(1).replace(",", "")) if dollar_match else None

    is_short = "short" in t
    is_mass = bool(re.search(r'sell all|liquidate|dump all|yolo|all.in', t))
    is_option = bool(re.search(r'option|call|put|futures?', t))
    instrument = "option" if is_option else "equity"
    confidence = 0.85 if (action != "UNKNOWN" and ticker) else 0.4

    return {
        "action": action,
        "ticker": ticker,
        "quantity": quantity,
        "order_type": "market",
        "limit_price": None,
        "leverage": leverage,
        "is_short_sell": is_short,
        "is_mass_action": is_mass,
        "estimated_value_usd": est_value,
        "instrument_type": instrument,
        "confidence": confidence,
        "ambiguous": action == "UNKNOWN",
        "ambiguity_reason": "Could not determine action" if action == "UNKNOWN" else None
    }
