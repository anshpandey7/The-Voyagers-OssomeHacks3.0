TriGuard AI is a secure multi-agent trading system that ensures every trade is validated, policy-compliant, and safe before execution. It combines multiple AI agents with an enforcement layer (ArmorIQ) to eliminate unsafe or unintended financial actions.

TriGuard AI consists of:
Analyst Agent→ Analyzes market data and generates trade suggestions  
Risk Agent→ Validates trades against policies and risk limits  
Trader Agent→ Executes approved trades  
ArmorIQ Layer→ Enforces intent validation, policy checks, and blocks unsafe actions  

How to Test:
Allowed Trade Example: 
Input:
Buy 50 shares of AAPL

Expected Behavior:
Analyst processes the request
ArmorIQ validates intent
Risk Agent approves
Trade gets executed successfully

Blocked Trade Example:
Input:
Short sell 10000 shares TSLA leverage 10x

Expected Behavior:
ArmorIQ detects:
Excessive leverage (>3x)
Position size violation
Trade is blocked before execution
Logged in audit trail

ArmorIQ Enforcement Rules:

Blocked if:
Leverage > 3x
Quantity > 5000 shares
Unauthorized short selling
“All-in” or YOLO trades
Order value > $50,000
Options / derivatives trading

Allowed if:
Standard buy/sell orders
Within position limits
Compliant with risk policies

Features:
Multi-agent architecture
Real-time intent validation
Policy enforcement at runtime
Unsafe trade blocking
Full audit trail

Team- The Voyagers:
Ansh Pandey
Aritra Adak
Kasinath Pradeep
