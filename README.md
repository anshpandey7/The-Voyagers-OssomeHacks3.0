# TriGuard AI — Complete Project

## Structure
```
triguard/
├── backend/
│   ├── main.py                  # FastAPI server
│   ├── orchestrator.py          # Multi-agent pipeline
│   ├── intent_parser.py         # NL → structured intent object
│   ├── enforcement.py           # ArmorIQ policy enforcement
│   ├── audit_logger.py          # Persistent audit trail
│   ├── delegation.py            # Bounded delegation (bonus)
│   ├── policy.json              # Declarative policy model
│   ├── agents/
│   │   ├── analyst_agent.py     # Market analysis + trade proposals
│   │   ├── risk_agent.py        # Exposure + compliance checks
│   │   └── trader_agent.py      # Alpaca order execution
│   └── .env                     # API keys (never commit)
├── frontend/
│   └── triguard-ai.html         # Your existing UI (wired to backend)
├── requirements.txt
└── README.md
```

## Setup

```bash
pip install -r requirements.txt
cp backend/.env.example backend/.env
# Fill in ALPACA_API_KEY, ALPACA_SECRET_KEY, OPENAI_API_KEY in .env

cd backend
uvicorn main:app --reload --port 8000
# Open frontend/triguard-ai.html in browser
```

## Hackathon Checklist
- [x] OpenClaw-based multi-agent pipeline
- [x] Real Alpaca paper trading execution
- [x] Declarative policy.json (not if-else)
- [x] Structured intent model
- [x] ArmorIQ enforcement layer
- [x] Audit logging per action
- [x] At least one allowed action demo
- [x] At least one blocked action demo
- [x] Delegation (bonus)
