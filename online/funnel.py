"""The funnel: four declared outcomes, three layers, and one declared degradation.

The shape is the one a 40 ms budget forces, and every part of it is there to *avoid* work:

1. **Rules first.** An amount outside the acquirer's auto band is a review, decided without a model.
2. **A light model** on eight features. Most traffic is decided here: clearly safe, or clearly not.
3. **A heavy model** on thirty-two, reached only by the band where the light model is uninformative.

Four outcomes, and `challenge` is the one that matters commercially: a step-up authentication costs a
conversion, so declining instead is a decision with a price, and pretending the funnel only has two
outcomes is how a risk system ends up optimising the wrong loss.

Degradation is declared, not improvised. When the feature store cannot answer, the velocity features
take their declared fill, the light model runs alone, and the approve threshold drops — so the funnel
approves less, not more, and every such decision is marked. When the heavy model cannot answer, the
band it would have decided goes to `review` instead of falling through to `approve`. Both directions
are chosen so that a broken dependency costs conversions rather than losses.

`policy()` is a thin adapter onto `(outcome, score)`, which is all `rcf.decisions.replay` asks for. The
reasons, the layer and the degraded flag do not travel through that interface, so the online run checks
them separately — replay agrees on the outcome and the score, and this surface additionally checks that
the reasons agree, because it can.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from rcf.events import Event

from .model import HEAVY_FEATURES, LIGHT_FEATURES, Logistic
from .velocity import features_from

__all__ = ["Assess", "Funnel", "OUTCOMES", "FunnelError", "validate_document", "describe_settings"]


OUTCOMES = ("approve", "challenge", "decline", "review")


class FunnelError(ValueError):
    """The configuration does not describe a funnel that can decide."""


@dataclass(frozen=True)
class Assess:
    outcome: str
    score: float
    reasons: tuple[str, ...]
    layer: str
    degraded: str | None = None


class Funnel:
    def __init__(
        self,
        light: Logistic,
        heavy: Logistic,
        *,
        amount_cap: float = 5000.0,
        light_low: float = 0.004,
        light_high: float = 0.20,
        heavy_approve: float = 0.03,
        heavy_challenge: float = 0.12,
        degraded_low: float = 0.001,
        name: str = "unnamed",
        version: str = "unversioned",
    ) -> None:
        self.light = light
        self.heavy = heavy
        self.name = name
        self.version = version
        self.amount_cap = amount_cap
        self.light_low = light_low
        self.light_high = light_high
        self.heavy_approve = heavy_approve
        self.heavy_challenge = heavy_challenge
        self.degraded_low = degraded_low

    def assess(self, event: Event, features: Mapping[str, float], *,
               store_ok: bool = True, model_ok: bool = True) -> Assess:
        # Normalised on entry: the online path passes filled floats, `rcf.decisions.replay` passes the
        # raw snapshot with `<missing>` sentinels in it. Both have to reach the same arithmetic, or the
        # replay disagrees with production for a reason that has nothing to do with the decision.
        features = features_from(features)

        if event.amount <= 0 or event.amount > self.amount_cap:
            return Assess(
                outcome="review",
                score=1.0,
                reasons=(f"amount {event.amount:.2f} is outside the auto band (0, {self.amount_cap:.0f}]",),
                layer="rule",
            )

        components = event.raw.get("v") or ()
        if len(components) != 28:
            raise ValueError(f"{event.event_id}: the payload must carry 28 components")

        vector = {f"v{i + 1}": float(value) for i, value in enumerate(components)}
        vector.update({name: float(features[name]) for name in LIGHT_FEATURES if name in features})
        vector.update({name: float(features[name]) for name in HEAVY_FEATURES if name in features})

        if not store_ok:
            # Velocity is filled with zeros, so the score is computed on components alone. The threshold
            # drops so that the same score approves fewer transactions than it would with velocity.
            p = self.light.score(vector)
            threshold = self.degraded_low
            if p <= threshold:
                return Assess("approve", p, (f"light model {p:.4f} <= {threshold} with velocity missing",),
                              "light", "feature-store")
            return Assess("review", p, (f"velocity unavailable and light model {p:.4f} > {threshold}",),
                          "light", "feature-store")

        p_light = self.light.score(vector)
        if p_light <= self.light_low:
            return Assess("approve", p_light, (f"light model {p_light:.4f} <= {self.light_low}",), "light")
        if p_light >= self.light_high:
            return Assess("decline", p_light, (f"light model {p_light:.4f} >= {self.light_high}",), "light")

        if not model_ok:
            return Assess("review", p_light,
                          (f"heavy model unavailable in the band [{self.light_low}, {self.light_high})",),
                          "light", "heavy-model")

        p_heavy = self.heavy.score(vector)
        if p_heavy <= self.heavy_approve:
            return Assess("approve", p_heavy,
                          (f"heavy model {p_heavy:.4f} <= {self.heavy_approve}",), "heavy")
        if p_heavy <= self.heavy_challenge:
            return Assess("challenge", p_heavy,
                          (f"heavy model {p_heavy:.4f} in the step-up band",), "heavy")
        return Assess("decline", p_heavy,
                      (f"heavy model {p_heavy:.4f} > {self.heavy_challenge}",), "heavy")

    def policy(self, event: Event, features: Mapping[str, float]) -> tuple[str, float]:
        """The adapter `rcf.decisions.replay` calls. Same object, same answers."""
        assess = self.assess(event, features)
        return assess.outcome, assess.score


    @classmethod
    def load(cls, path: str | Path, light: Logistic, heavy: Logistic) -> "Funnel":
        return cls.from_document(json.loads(Path(path).read_text()), light, heavy)

    @classmethod
    def from_document(cls, document: Mapping[str, Any], light: Logistic, heavy: Logistic) -> "Funnel":
        """Bind a validated document to two fitted models."""
        return cls(light, heavy, **validate_document(document))

    def describe(self) -> str:
        return describe_settings({
            "name": self.name, "version": self.version, "amount_cap": self.amount_cap,
            "light_low": self.light_low, "light_high": self.light_high,
            "heavy_approve": self.heavy_approve, "heavy_challenge": self.heavy_challenge,
            "degraded_low": self.degraded_low,
        })


def validate_document(document: Mapping[str, Any]) -> dict[str, Any]:
    """Check a funnel document without needing the models, so a bad file fails before the load.

    The thresholds that order the outcomes must be ordered. A funnel whose `light_low` exceeds its
    `light_high` approves nothing and declines nothing, and would run happily for a week while sending
    every transaction to the heavy model — so this raises instead of clamping.
    """
    if not isinstance(document, Mapping):
        raise FunnelError("the funnel configuration must be an object")
    cap = float(document.get("amount_cap", 0))
    if cap <= 0:
        raise FunnelError("amount_cap must be positive")
    values = {}
    for name in ("light_low", "light_high", "heavy_approve", "heavy_challenge", "degraded_low"):
        if name not in document:
            raise FunnelError(f"{name} is required")
        values[name] = float(document[name])
        if not 0.0 <= values[name] <= 1.0:
            raise FunnelError(f"{name} must be a probability, got {values[name]}")
    if not values["light_low"] < values["light_high"]:
        raise FunnelError(
            f"light_low {values['light_low']} must be below light_high {values['light_high']}; "
            "this funnel would send every transaction to the heavy model")
    if not values["heavy_approve"] < values["heavy_challenge"]:
        raise FunnelError(
            f"heavy_approve {values['heavy_approve']} must be below "
            f"heavy_challenge {values['heavy_challenge']}; the step-up band is empty")
    if values["degraded_low"] > values["light_low"]:
        raise FunnelError("degraded_low must not exceed light_low: a degraded path may not approve more")
    return {"amount_cap": cap, **values,
            "name": str(document.get("name", "unnamed")),
            "version": str(document.get("version", "unversioned"))}


def describe_settings(settings: Mapping[str, Any]) -> str:
    return "\n".join([
        f"{settings['name']} v{settings['version']}",
        f"  rule: amount outside (0, {settings['amount_cap']:.0f}] -> review",
        f"  light ({len(LIGHT_FEATURES)} features): <= {settings['light_low']} approve, "
        f">= {settings['light_high']} decline, else heavy",
        f"  heavy ({len(HEAVY_FEATURES)} features): <= {settings['heavy_approve']} approve, "
        f"<= {settings['heavy_challenge']} challenge, else decline",
        f"  degraded: velocity missing -> light only, approve at <= {settings['degraded_low']}; "
        "heavy missing -> review",
    ])
