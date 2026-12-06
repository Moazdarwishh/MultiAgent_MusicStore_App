"""Customer verification: pull identity details with the LLM, map to a CustomerId.

Phone matching compares digits only, so country codes and formatting don't matter.
"""
from __future__ import annotations

import logging
from typing import Optional

from pydantic import BaseModel, Field

from database.db import run_query
from utils.config import (
    PHONE_MIN_DIGITS,
    PHONE_SUFFIX_MATCH,
    LLMBusyError,
    run_structured_with_retry,
)

log = logging.getLogger("uvicorn.error")

class CustomerIdentifiers(BaseModel):
    customer_id: Optional[int] = Field(
        default=None,
        description="A numeric customer/account ID if the user explicitly stated one.",
    )
    email: Optional[str] = Field(
        default=None,
        description="An email address if the user provided one.",
    )
    phone: Optional[str] = Field(
        default=None,
        description="A phone number if the user provided one, kept verbatim.",
    )

_EXTRACTION_SYSTEM = (
    "You extract customer identity details from a support message. "
    "Return only what is explicitly present. If the user gives a customer ID "
    "(an account number), put it in customer_id. If they give an email address, "
    "put it in email. If they give a phone number, put it verbatim in phone. "
    "Leave fields null when absent. Do not guess or invent values.\n"
    "Examples:\n"
    "- 'my email is frantisekw@jetbrains.com' -> email='frantisekw@jetbrains.com'\n"
    "- 'hello, my id is 3' -> customer_id=3\n"
    "- 'you can reach me at +55 (12) 3923-5555' -> phone='+55 (12) 3923-5555'\n"
    "- 'I want to see my purchases' -> all fields null"
)

def extract_identifiers(text: str) -> CustomerIdentifiers:
    try:
        result = run_structured_with_retry(
            CustomerIdentifiers, [("system", _EXTRACTION_SYSTEM), ("human", text)]
        )
        if result is not None:
            return result
    except LLMBusyError:
        raise  # every model is rate limited: the visitor sees "the demo is busy"
    except Exception:
        log.exception("Verifier: extracting identifiers failed")
    return CustomerIdentifiers()

def _digits_only(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())

def lookup_customer_id(ident: CustomerIdentifiers) -> Optional[int]:
    if ident.customer_id is not None:
        row = run_query(
            "SELECT CustomerId FROM Customer WHERE CustomerId = ?",
            (ident.customer_id,),
        )
        if row:
            return int(row[0]["CustomerId"])

    if ident.email:
        row = run_query(
            "SELECT CustomerId FROM Customer WHERE lower(Email) = lower(?)",
            (ident.email.strip(),),
        )
        if row:
            return int(row[0]["CustomerId"])

    if ident.phone:
        target = _digits_only(ident.phone)
        if len(target) >= PHONE_MIN_DIGITS:
            for row in run_query("SELECT CustomerId, Phone FROM Customer"):
                stored = _digits_only(row["Phone"] or "")
                if not stored:
                    continue
                tail = min(len(target), len(stored), PHONE_SUFFIX_MATCH)
                if target[-tail:] == stored[-tail:]:
                    return int(row["CustomerId"])

    return None

def verify_customer(text: str) -> tuple[Optional[int], CustomerIdentifiers]:
    ident = extract_identifiers(text)
    return lookup_customer_id(ident), ident
