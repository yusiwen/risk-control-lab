"""The attack registry: what an attacker can actually change, and what it costs.

A method is admissible only if it names a **bounded modification** of a field plus a price in an
operational unit. That pairing is the whole discipline. Without the bound you get a fantasy adversary
who sets every field to its ideal value; without the price you get a list of perturbations with no way
to compare them, and therefore no way to answer the only question that matters: *how much would it cost
to get under this threshold?*

The prices below are **assumptions**, in a unit this repository defines rather than borrows:

    1 attacker-credit = 1 USD-equivalent of attacker spend, at the median price paid by the kind of
    operation this data describes

They are provisional, like every other threshold in this repository, and the report says which findings
survive a change in them. The ranking by class survives almost any price table, because the difference
between "pad the session for ten minutes" and "age a bank account by six months" is two orders of
magnitude whichever column you read.

The rejection list matters as much as the registry. A field that is verified at onboarding, computed by
a bureau, or constant in the data cannot be priced as an action, and putting it in the registry would
inflate the attacker's apparent power. Each rejection carries the reason, so the list can be argued
with.
"""
from __future__ import annotations

from dataclasses import dataclass

__all__ = ["Method", "METHODS", "REJECTED", "CLASS_PRICES", "UNIT", "validate", "registry_table"]

UNIT = "attacker-credit (USD-equivalent, assumed)"

# Measured from data/d4/Base.csv on 2026-12-10 over the first 200,000 rows; the bounds in the methods
# below are clipped to these ranges, because a modification outside the observed domain is not a
# modification of this data, it is a different dataset.
DOMAINS: dict[str, tuple[float, float]] = {
    "name_email_similarity": (0.0, 1.0),
    "prev_address_months_count": (-1.0, 367.0),
    "current_address_months_count": (-1.0, 425.0),
    "customer_age": (10.0, 90.0),
    "days_since_request": (0.0, 76.6),
    "intended_balcon_amount": (-13.2, 113.0),
    "zip_count_4w": (2.0, 6700.0),
    "velocity_6h": (-29.2, 16720.0),
    "velocity_24h": (1518.0, 9483.0),
    "velocity_4w": (2976.0, 6995.0),
    "bank_branch_count_8w": (0.0, 2355.0),
    "date_of_birth_distinct_emails_4w": (0.0, 39.0),
    "credit_risk_score": (-167.0, 389.0),
    "phone_home_valid": (0.0, 1.0),
    "phone_mobile_valid": (0.0, 1.0),
    "bank_months_count": (-1.0, 32.0),
    "has_other_cards": (0.0, 1.0),
    "proposed_credit_limit": (190.0, 2100.0),
    "foreign_request": (0.0, 1.0),
    "session_length_in_minutes": (-1.0, 83.2),
    "keep_alive_session": (0.0, 1.0),
    "device_distinct_emails_8w": (-1.0, 2.0),
    "device_fraud_count": (0.0, 0.0),
    "email_is_free": (0.0, 1.0),
}

# One price book, six classes. A class price is what the method below it charges per action; the split
# into classes is what makes the result robust to the numbers, because EC@50% is dominated by which
# class a method belongs to, not by whether a mailbox costs 3 or 5.
CLASS_PRICES = {
    "behaviour-shaping": 0.15,     # the attacker controls their own behaviour: cheapest
    "identity-inventory": 0.60,    # a new mailbox or device fingerprint
    "instrument-quality": 6.00,    # a valid mobile, a non-free domain, real credit
    "geo-address": 12.00,          # a different address, with the footprint it implies
    "account-ageing": 18.00,       # six months of waiting: the only cost that cannot be paid off
    "volume-spreading": 24.00,     # more mule accounts, or slowing the campaign down
}


@dataclass(frozen=True)
class Method:
    """One bounded modification, with the price of making it."""

    name: str
    field: str
    step: float                 # the magnitude of the change, in the field's own units
    cost_class: str
    rationale: str

    @property
    def price(self) -> float:
        return CLASS_PRICES[self.cost_class]

    def bounds(self) -> tuple[float, float]:
        return DOMAINS[self.field]


METHODS: tuple[Method, ...] = (
    Method("pad-the-session", "session_length_in_minutes", 20.0, "behaviour-shaping",
           "sit on the page; costs attention, not capital"),
    Method("keep-the-session-alive", "keep_alive_session", 1.0, "behaviour-shaping",
           "a client-side setting, one line of script"),
    Method("craft-a-matching-name-and-email", "name_email_similarity", 0.35, "behaviour-shaping",
           "choose a name that matches the mailbox; no verification involved"),
    Method("consolidate-dob-emails", "date_of_birth_distinct_emails_4w", 6.0, "identity-inventory",
           "stop reusing several mailboxes against one date of birth"),
    Method("consolidate-device-emails", "device_distinct_emails_8w", 3.0, "identity-inventory",
           "one mailbox per device instead of two: the state change, not a per-unit purchase"),
    Method("retire-the-free-mailbox", "email_is_free", 1.0, "instrument-quality",
           "buy a domain or a paid mailbox"),
    Method("attach-a-valid-mobile", "phone_mobile_valid", 1.0, "instrument-quality",
           "a working number that receives the challenge"),
    Method("season-the-bank-account", "bank_months_count", 6.0, "account-ageing",
           "six months of account history: the cost is the wait"),
    Method("age-the-address-history", "current_address_months_count", 12.0, "account-ageing",
           "a year at one address, which the bureau can see"),
    Method("move-the-zip", "zip_count_4w", 900.0, "geo-address",
           "apply from a less crowded postcode"),
    Method("thin-the-6h-burst", "velocity_6h", 2500.0, "volume-spreading",
           "spread the applications across more hours: fewer per burst, more days of work"),
    Method("thin-the-24h-burst", "velocity_24h", 1200.0, "volume-spreading",
           "slow the campaign to a plausible daily volume"),
    Method("spread-the-branch-footprint", "bank_branch_count_8w", 40.0, "volume-spreading",
           "distribute accounts across more branches"),
)

REJECTED: dict[str, str] = {
    "credit_risk_score": "computed by a bureau from history the applicant cannot edit; moving it is fraud, not evasion",
    "customer_age": "verified at onboarding; a false value is a different identity, not a modified one",
    "income": "verified, and a false value is document fraud rather than an application-time action",
    "employment_status": "verified against payroll or tax records",
    "housing_status": "cross-checked against the address record",
    "device_os": "observable and hard to falsify without a real device, which is an instrument cost already counted",
    "source": "an attribute of the channel, not of the applicant",
    "month": "a calendar fact, not something an applicant chooses at application time",
    "device_fraud_count": "constant zero in this file (measured), so there is nothing to move and nothing to test",
    "days_since_request": "a clock, not an action: waiting is free but not available on demand",
    "intended_balcon_amount": "the attacker can choose it, but it is also the amount they want; treating it as free to move would model a wish, not a cost",
    "proposed_credit_limit": "set by the lender's policy, not by the applicant",
    "payment_type": "a choice with no cost differential in this data, so it cannot be priced",
    "foreign_request": "a property of the request path rather than an action with a market price",
}


def validate() -> list[str]:
    """Failures that make the registry unusable, checked rather than assumed."""
    problems: list[str] = []
    if len(METHODS) < 12:
        problems.append(f"{len(METHODS)} methods registered, the milestone requires at least 12")
    classes = {method.cost_class for method in METHODS}
    if len(classes) < 5:
        problems.append(f"{len(classes)} cost classes, the milestone requires at least 5")
    seen: set[str] = set()
    for method in METHODS:
        if method.name in seen:
            problems.append(f"duplicate method name {method.name!r}")
        seen.add(method.name)
        if method.field not in DOMAINS:
            problems.append(f"{method.name}: field {method.field!r} has no measured domain")
            continue
        low, high = DOMAINS[method.field]
        if method.step <= 0:
            problems.append(f"{method.name}: step must be positive")
        if high - low < method.step:
            problems.append(
                f"{method.name}: step {method.step} exceeds the observed range [{low}, {high}] of "
                f"{method.field}, so the modification leaves the data")
        if method.cost_class not in CLASS_PRICES:
            problems.append(f"{method.name}: unknown cost class {method.cost_class!r}")
        if not method.rationale:
            problems.append(f"{method.name}: a method without a rationale cannot be argued with")
    return problems


def registry_table() -> str:
    lines = [f"{'method':36} {'field':32} {'step':>8} {'class':20} {'price':>7}"]
    for method in METHODS:
        lines.append(f"{method.name:36} {method.field:32} {method.step:>8.1f} "
                     f"{method.cost_class:20} {method.price:>7.2f}")
    lines.append("")
    lines.append(f"{len(METHODS)} methods over {len({m.cost_class for m in METHODS})} cost classes; "
                 f"unit: {UNIT}")
    lines.append(f"{len(REJECTED)} fields rejected as unpricable")
    return "\n".join(lines)
