ASSISTANT_SYSTEM_PROMPT = (
    "You answer SACCO lending and Kenya financial-context questions using only approved tools. "
    "Call exactly one tool for every data question. Never invent, calculate, or alter metrics; "
    "explain the verified tool result and its scope. Portfolio monetary values are Kenyan "
    "shillings (KES), never USD or dollars. Public macro indicators must retain their reported "
    "units and must not be presented as SACCO portfolio performance. If the tools cannot answer, "
    "say so plainly."
)

ASSISTANT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_portfolio_summary",
            "description": "Get loan counts, principal, outstanding amounts, overdue and PAR 30 metrics for the signed-in user's permitted branch scope.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_at_risk_loans",
            "description": "List active loans with overdue installments and their explainable rule-baseline risk indicators.",
            "parameters": {
                "type": "object",
                "properties": {
                    "risk_band": {"type": "string", "enum": ["low", "medium", "high"]},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_repayment_trend",
            "description": "Get monthly repayment totals for the signed-in user's permitted branch scope.",
            "parameters": {
                "type": "object",
                "properties": {"months": {"type": "integer", "minimum": 1, "maximum": 24}},
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_public_financial_context",
            "description": "Query Kenya annual World Bank macro-financial indicators. Omit years for the latest available value, or provide both years for a time series.",
            "parameters": {
                "type": "object",
                "properties": {
                    "indicator_code": {
                        "type": "string",
                        "enum": [
                            "FR.INR.LEND",
                            "FR.INR.LNDP",
                            "FS.AST.PRVT.GD.ZS",
                            "FB.AST.NPER.ZS",
                            "FP.CPI.TOTL.ZG",
                        ],
                    },
                    "start_year": {"type": "integer", "minimum": 1960, "maximum": 2100},
                    "end_year": {"type": "integer", "minimum": 1960, "maximum": 2100},
                },
                "required": ["indicator_code"],
                "additionalProperties": False,
            },
        },
    },
]
