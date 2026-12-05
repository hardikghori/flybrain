"""From a camera frame to the brains' decisions.

One camera mapping turns each frame into the two proximity numbers the kit's escape models
take: how much of the left half and of the right half of the picture the yellow card covers
(0 = none, 1 = all of that half). An approaching card covers more and more of the picture, so
this is a looming signal, the input LPLC2 and LC4 respond to in the fly.

Every brain gets the same two numbers on the same tick: the escape circuit cut from FlyWire,
its rewired and random copies (the same model with the kit's 11 fitted settings, unchanged),
and two non-fly baselines with one threshold each, also the kit's.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

# dog-follow's colour defaults (demos/dog-follow/src/dog_follow/cli.py), the same detector
VISION_DEFAULTS: dict[str, Any] = {
    "rotate": 0,
    "hue_min": 15,
    "hue_max": 50,
    "sat_min": 55,
    "val_min": 90,
    "min_pixels": 150,
    "join_px": 6,
    "camera_fov": 60.0,
}

GROUPS = ("connectome", "rewired", "random", "baseline")


def vision_args(**changes: Any) -> SimpleNamespace:
    return SimpleNamespace(**(VISION_DEFAULTS | changes))


@dataclass(frozen=True)
class Look:
    """What one frame says. ``x0``/``x1``: the card's left and right edge as a fraction of
    the picture width (0 = the robot's left edge of the picture)."""

    seen: bool
    prox_left: float
    prox_right: float
    width: float
    x0: float
    x1: float


NOTHING = Look(False, 0.0, 0.0, 0.0, 0.0, 0.0)


def look_at(jpeg: bytes, args: SimpleNamespace, gain: float = 1.0) -> Look:
    """The biggest yellow patch, split into its cover of the left and right half-picture."""
    from dog_follow.vision import find_yellow

    s = find_yellow(jpeg, args)
    if s is None:
        return NOTHING
    centre = 0.5 - s.bearing_deg / args.camera_fov  # bearing + = left = small x
    x0, x1 = centre - s.width_frac / 2, centre + s.width_frac / 2
    left = min(1.0, max(0.0, (min(x1, 0.5) - x0) / 0.5))
    right = min(1.0, max(0.0, (x1 - max(x0, 0.5)) / 0.5))
    return Look(
        True,
        min(1.0, gain * left),
        min(1.0, gain * right),
        s.width_frac,
        round(x0, 4),
        round(x1, 4),
    )


@dataclass
class Brain:
    name: str
    group: str  # one of GROUPS
    model: Any  # .step(prox_left, prox_right, dt) -> EscapeOutput, .reset()


def make_brains(n_rewired: int = 5, n_random: int = 3) -> list[Brain]:
    """The connectome, ``n_rewired`` degree-preserving rewired copies (seeds 0..), ``n_random``
    random copies, and the two baselines. About 0.3 ms per circuit per frame."""
    from flybrain_models.escape import EscapeCircuit, LoomingRateThreshold, ProximityThreshold

    brains = [Brain("connectome", "connectome", EscapeCircuit.from_pack("escape", "connectome"))]
    brains += [
        Brain(f"rewired {s}", "rewired", EscapeCircuit.from_pack("escape", "rewired", seed=s))
        for s in range(n_rewired)
    ]
    brains += [
        Brain(f"random {s}", "random", EscapeCircuit.from_pack("escape", "random", seed=s))
        for s in range(n_random)
    ]
    brains += [
        Brain("looming rate", "baseline", LoomingRateThreshold()),
        Brain("closeness", "baseline", ProximityThreshold()),
    ]
    return brains


DRIVERS = {
    "connectome": "connectome",
    "rewired": "rewired 0",
    "random": "random 0",
    "looming": "looming rate",
    "closeness": "closeness",
}
