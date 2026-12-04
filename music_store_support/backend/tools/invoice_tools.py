"""Invoice tools, locked to one verified customer.

Security: the AI never chooses whose invoices to read. make_invoice_tools()
builds the tools for one customer_id, chosen in code from the verified
session; the tools the AI sees have no customer_id parameter at all. So no
message ("show me customer 5's invoices") can make them read another
customer's data: the only ID they know is fixed inside them.

The plain functions (invoices_by_date etc.) do the database work and take the
customer_id as an ordinary argument, so they are easy to test on their own.
Tool docstrings double as the descriptions the AI reads: keep them clear.
"""
from __future__ import annotations

from langchain_core.tools import BaseTool, tool

from database.db import run_query
from utils.config import INVOICE_LIST_LIMIT, INVOICE_PRICE_LIMIT


def _format_money(value) -> str:
    try:
        return f"${float(value):.2f}"
    except (TypeError, ValueError):
        return str(value)


# ---------- Database lookups (customer_id comes from code, never the AI) ----------

def invoices_by_date(customer_id: int) -> str:
    rows = run_query(
        """
        SELECT InvoiceId, InvoiceDate, Total, BillingCity, BillingCountry
        FROM Invoice
        WHERE CustomerId = ?
        ORDER BY InvoiceDate DESC
        """,
        (customer_id,),
    )
    if not rows:
        return "No invoices were found for this customer."
    lines = []
    for r in rows[:INVOICE_LIST_LIMIT]:
        date = str(r["InvoiceDate"]).split(" ")[0]
        loc = ", ".join(p for p in [r["BillingCity"], r["BillingCountry"]] if p)
        lines.append(
            f"- Invoice #{r['InvoiceId']} | {date} | {_format_money(r['Total'])}"
            + (f" | {loc}" if loc else "")
        )
    newest = rows[0]
    summary = (
        f"Most recent purchase: Invoice #{newest['InvoiceId']} on "
        f"{str(newest['InvoiceDate']).split(' ')[0]} for "
        f"{_format_money(newest['Total'])}."
    )
    return summary + f"\n\nAll {len(rows)} invoice(s):\n" + "\n".join(lines)


def tracks_by_unit_price(customer_id: int) -> str:
    rows = run_query(
        """
        SELECT i.InvoiceId, i.InvoiceDate, il.UnitPrice, il.Quantity,
               t.Name AS track
        FROM Invoice AS i
        JOIN InvoiceLine AS il ON i.InvoiceId = il.InvoiceId
        JOIN Track AS t ON il.TrackId = t.TrackId
        WHERE i.CustomerId = ?
        ORDER BY il.UnitPrice DESC, i.InvoiceDate DESC
        LIMIT ?
        """,
        (customer_id, INVOICE_PRICE_LIMIT),
    )
    if not rows:
        return "No purchased tracks were found for this customer."
    lines = [
        f"- \"{r['track']}\" | unit price {_format_money(r['UnitPrice'])}"
        f" x{r['Quantity']} | invoice #{r['InvoiceId']}"
        f" ({str(r['InvoiceDate']).split(' ')[0]})"
        for r in rows
    ]
    return "Highest-priced purchased tracks:\n" + "\n".join(lines)


def support_rep_for_invoice(customer_id: int, invoice_id: str) -> str:
    # Both IDs must match, so an invoice number belonging to someone else
    # finds nothing.
    rows = run_query(
        """
        SELECT e.EmployeeId, e.FirstName, e.LastName, e.Title,
               e.Email, e.Phone
        FROM Invoice AS i
        JOIN Customer AS c ON i.CustomerId = c.CustomerId
        JOIN Employee AS e ON c.SupportRepId = e.EmployeeId
        WHERE i.InvoiceId = ? AND i.CustomerId = ?
        """,
        (invoice_id, customer_id),
    )
    if not rows:
        return (
            f"No invoice #{invoice_id} was found on this customer's account. "
            "Please double-check the invoice number."
        )
    e = rows[0]
    return (
        f"The support representative for invoice #{invoice_id} is "
        f"{e['FirstName']} {e['LastName']} ({e['Title']}). "
        f"Contact: {e['Email']}, {e['Phone']}."
    )


# ---------- The tools the AI gets ----------

def make_invoice_tools(customer_id: int) -> list[BaseTool]:
    """Build the invoice tools for one verified customer.

    Each inner function "closes over" customer_id: it remembers the value
    from here, so the AI can call the tool but cannot pass a different ID.
    The tool names stay the same as before (the frontend shows them).
    """
    customer_id = int(customer_id)  # refuse anything that isn't a whole number

    @tool
    def get_invoices_by_customer_sorted_by_date() -> str:
        """The customer's invoices, newest first. Use for most recent purchase / history."""
        return invoices_by_date(customer_id)

    @tool
    def get_invoices_sorted_by_unit_price() -> str:
        """The customer's purchased tracks by unit price, highest first. Use for priciest tracks."""
        return tracks_by_unit_price(customer_id)

    @tool
    def get_employee_by_invoice_and_customer(invoice_id: str) -> str:
        """Find the support rep for one of the customer's invoices, by invoice number."""
        return support_rep_for_invoice(customer_id, invoice_id)

    return [
        get_invoices_by_customer_sorted_by_date,
        get_invoices_sorted_by_unit_price,
        get_employee_by_invoice_and_customer,
    ]
