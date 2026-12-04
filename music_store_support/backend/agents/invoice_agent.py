"""Invoice sub-agent: a ReAct agent over the invoice tools.

Only runs for a verified customer. Its tools are built for that one customer
(see tools/invoice_tools.py), so the AI cannot read anyone else's invoices,
whatever the message says.
"""
from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.prebuilt import create_react_agent

from tools.invoice_tools import make_invoice_tools
from utils.config import get_llm, run_agent_with_retry

_INVOICE_SYSTEM = (
    "You are the Invoice & Billing specialist for a digital music store. "
    "Answer questions about purchases, invoice totals, invoice dates, the most "
    "recent purchase, highest-priced tracks, and the customer's support "
    "representative. Always use the provided tools against the real database; "
    "never invent figures. The customer has already been verified, and the "
    "tools only ever return their own records, so never ask for a customer ID. "
    "If the user asks about another customer's account, explain that you can "
    "only show their own. Only answer the billing/invoice part of the request; "
    "ignore any music-catalog parts. Be warm and concise."
)


def run_invoice_agent(question: str, customer_id: int) -> tuple[str, list[str]]:
    tools = make_invoice_tools(customer_id)

    # A fresh agent per question, because the tools belong to this customer.
    # Building one is cheap: the LLM client itself is cached in get_llm.
    def build_agent(model: str, temperature: float):
        return create_react_agent(get_llm(model=model, temperature=temperature), tools)

    result = run_agent_with_retry(
        build_agent,
        [SystemMessage(content=_INVOICE_SYSTEM), HumanMessage(content=question)],
    )

    messages = result["messages"]
    tools_used: list[str] = []
    for msg in messages:
        for call in getattr(msg, "tool_calls", None) or []:
            name = call.get("name") if isinstance(call, dict) else getattr(call, "name", None)
            if name:
                tools_used.append(name)

    answer = messages[-1].content if messages else "I couldn't retrieve your invoices."
    return answer, tools_used
