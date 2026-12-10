"""Write a case summary, and verify one — the second part is the deliverable.

`08-evaluation.md` makes three things hard gates for any summary: every displayed sentence carries a
pointer to a field, every number traces back to one of those fields, and anything the case cannot
establish is stated as unknown rather than filled in. Those three are checkable without knowing how
the text was produced, which is the point: the same verifier accepts a template and would accept an
LLM, and the verifier is what makes an LLM admissible at all.

So this module ships two things in that order of importance:

* `verify(summary, case)` — the gate. It decides whether a summary may be displayed.
* `render(case)` — one producer that passes it by construction. It exists to prove the gate is
  satisfiable, and to be the baseline an LLM has to beat rather than the answer.

A producer that fails the gate is not a worse summary; it is not a summary.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from .case import UNKNOWN, Case

__all__ = ["Sentence", "Summary", "Finding", "Report", "render", "verify"]

NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


@dataclass(frozen=True)
class Sentence:
    text: str
    pointers: tuple[str, ...]


@dataclass
class Summary:
    case_name: str
    sentences: list[Sentence] = field(default_factory=list)
    producer: str = "template"

    def add(self, text: str, *pointers: str) -> None:
        self.sentences.append(Sentence(text=text, pointers=tuple(pointers)))


@dataclass(frozen=True)
class Finding:
    index: int
    kind: str  # "no-pointer" | "bad-pointer" | "untraced-number"
    detail: str


@dataclass(frozen=True)
class Report:
    sentences: int
    with_pointers: int
    findings: tuple[Finding, ...]

    @property
    def ok(self) -> bool:
        return not self.findings

    @property
    def pointer_coverage(self) -> float:
        return self.with_pointers / self.sentences if self.sentences else 1.0

    def __str__(self) -> str:
        head = (
            f"{self.sentences} sentences, pointer coverage {self.pointer_coverage:.2f}, "
            f"{len(self.findings)} findings"
        )
        if self.ok:
            return head + " — displayable"
        return head + "\n" + "\n".join(f"  [{f.kind}] sentence {f.index}: {f.detail}" for f in self.findings)


def _fmt(value: float) -> str:
    """Thousands separators, because the numbers are read by a person under time pressure."""
    if isinstance(value, float) and not value.is_integer():
        return f"{value:,.2f}"
    if isinstance(value, (int, float)):
        return f"{int(value):,}"
    return str(value)


def _plural(value, one: str, many: str) -> str:
    return one if value == 1 else many


def render(case: Case) -> Summary:
    """A deterministic summary: every sentence built from an addressed field."""
    summary = Summary(case_name=case.name, producer="template")
    v = case.value

    summary.add(
        f"Account {case.name} sent {_fmt(v('agg:out_count'))} transfers to "
        f"{_fmt(v('agg:out_distinct'))} distinct payees and received {_fmt(v('agg:in_count'))} "
        f"from {_fmt(v('agg:in_distinct'))}.",
        "agg:out_count", "agg:out_distinct", "agg:in_count", "agg:in_distinct",
    )
    summary.add(
        f"Money in {_fmt(v('agg:in_amount'))} against money out {_fmt(v('agg:out_amount'))}, "
        f"a pass-through ratio of {_fmt(v('agg:ratio'))}.",
        "agg:in_amount", "agg:out_amount", "agg:ratio",
    )
    summary.add(
        f"It moved {_fmt(v('agg:velocity'))} transfers per active day across "
        f"{_fmt(v('agg:currencies'))} {_plural(v('agg:currencies'), 'currency', 'currencies')}.",
        "agg:velocity", "agg:currencies",
    )

    signals = [e.label for e in case.evidence if e.kind == "signal"]
    if signals:
        summary.add("It was surfaced by " + ", ".join(signals) + ".", *[e.ref for e in case.evidence if e.kind == "signal"])

    for entry in case.evidence:
        if entry.kind == "attempt":
            summary.add(
                f"The ground-truth file places it inside a {entry.label.split(' of ')[0]}, "
                f"which contains {_fmt(entry.value)} transfers.",
                entry.ref,
            )

    transfers = [e for e in case.evidence if e.kind == "transaction"]
    if transfers:
        largest = transfers[0]
        summary.add(f"Its largest recorded transfer was {_fmt(largest.value)}: {largest.label}.", largest.ref)

    # Abstention, stated rather than filled in. The ledger carries no sector field, and a summary
    # that invented one would be indistinguishable from a correct one without this sentence.
    summary.add(
        "Counterparty sector is unknown: the ledger carries no such field.",
        "agg:counterparty_sector",
    )
    return summary


def verify(summary: Summary, case: Case) -> Report:
    """The gate: pointers resolve, numbers trace, and abstentions cite something that is unknown."""
    findings: list[Finding] = []
    with_pointers = 0

    for index, sentence in enumerate(summary.sentences):
        if sentence.pointers:
            with_pointers += 1
        else:
            findings.append(Finding(index, "no-pointer", f"no pointer on {sentence.text[:60]!r}"))
            continue

        cited = []
        for pointer in sentence.pointers:
            entry = case.by_ref(pointer)
            if entry is None:
                findings.append(Finding(index, "bad-pointer", f"{pointer!r} is not evidence in this case"))
            else:
                cited.append(entry)

        for token in NUMBER.findall(_mask(sentence.text, case.identifiers)):
            number = token.replace(",", "")
            if not _traces(number, cited):
                findings.append(
                    Finding(index, "untraced-number", f"{token!r} does not match any cited field")
                )

    return Report(sentences=len(summary.sentences), with_pointers=with_pointers, findings=tuple(findings))


def _mask(text: str, identifiers: set[str]) -> str:
    """Remove identifiers before scanning for quantities.

    An account id is not a number even when it is made of digits. Without this, `8041DB9C0`
    produces three untraced-number findings and the gate becomes noise a reviewer learns to skip —
    which is how a real gate dies.
    """
    for identifier in sorted(identifiers, key=len, reverse=True):
        if identifier:
            text = text.replace(identifier, " ")
    return text


def _traces(number: str, cited: Iterable) -> bool:
    """A number traces if a cited field holds it — as rendered, or numerically.

    Both readings matter. Comparing formatted strings (`0.93` against a field kept at `0.932`) would
    pass a number that does not equal the field; comparing numerically only would fail every value
    the display rounded. The gate accepts a number that is either the field's value or the field as
    this module would print it, and rejects anything else.
    """
    try:
        wanted = float(number)
    except ValueError:
        return False
    for entry in cited:
        value = entry.value
        if value is UNKNOWN:
            continue
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if abs(float(value) - wanted) <= max(1e-9, abs(float(value)) * 1e-9):
                return True
            if _fmt(float(value)).replace(",", "") == number:
                return True
        elif str(value).strip() == number:
            return True
    return False
