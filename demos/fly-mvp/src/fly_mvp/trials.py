"""Trials and their scores.

The three trial kinds of Neuraffica's Flit: the card **rushes** in until it touches the
robot's face (an escape before contact is a catch), **stops short** (an escape is a false
alarm), or **moves away** (an escape is a false alarm).

``SceneCamera`` draws these trials for the simulator and the bench: a yellow card in front of
a grey wall, through a 60 degree, 240 x 240 camera like the robot's. Each drawn trial starts
with the card standing still for ``PREROLL_S`` so every brain settles; escapes in that second
are not counted. On the real robot the person presses Rush, Stop short or Move away on the
page and then moves the card; contact is the first frame where the card fills ``CONTACT_W`` of
the picture width.
"""

from __future__ import annotations

import io
import math
import statistics
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

KINDS = ("rush", "stop_short", "move_away")
WORDS = {"rush": "rush", "stop_short": "stop short", "move_away": "move away"}

FRAME = 240
FOV_DEG = 60.0
FOCAL = (FRAME / 2) / math.tan(math.radians(FOV_DEG / 2))  # 207.8 px
CONTACT_CM = 8.0  # the card at the robot's face
FAR_CM = 170.0  # a 20 cm card is about 25 px wide here; smaller patches are ignored
PREROLL_S = 1.0
GAP_S = 1.2  # simulator: empty picture between trials
SIDE_CM = 3.0  # sideways offset under this counts as centre
CONTACT_W = 0.6  # real trials: contact when the card fills this much of the picture width


@dataclass(frozen=True)
class Trial:
    kind: str
    speed: float  # cm/s
    x_cm: float  # sideways offset, + = the robot's left
    z0: float  # start distance, cm
    z_stop: float  # stop_short: where the card stops
    card_cm: float

    @property
    def side(self) -> int:
        return 1 if self.x_cm > SIDE_CM else -1 if self.x_cm < -SIDE_CM else 0

    @property
    def contact_t(self) -> float | None:
        if self.kind != "rush":
            return None
        return PREROLL_S + (self.z0 - CONTACT_CM) / self.speed

    @property
    def duration(self) -> float:
        if self.kind == "rush":
            return self.contact_t + 0.3
        if self.kind == "stop_short":
            return PREROLL_S + (self.z0 - self.z_stop) / self.speed + 1.5
        return PREROLL_S + min(1.5, (FAR_CM - self.z0) / self.speed)

    def z(self, t: float) -> float:
        moving = max(0.0, t - PREROLL_S)
        if self.kind == "rush":
            return max(CONTACT_CM, self.z0 - self.speed * moving)
        if self.kind == "stop_short":
            return max(self.z_stop, self.z0 - self.speed * moving)
        return self.z0 + self.speed * moving


def make_trial(kind: str, rng: np.random.Generator, card_cm: float, speeds) -> Trial:
    speed = float(rng.uniform(*speeds))
    x = float(rng.uniform(-0.75, 0.75) * card_cm)
    near = float(rng.uniform(1.5, 2.5) * card_cm)  # stop or start distance: 30-50 cm for 20 cm
    z0 = near if kind == "move_away" else float(rng.uniform(120.0, FAR_CM))
    return Trial(kind, speed, x, z0, near, card_cm)


def make_trials(n: int, seed: int, card_cm: float, speeds) -> list[Trial]:
    """``n`` trials of each kind, shuffled."""
    rng = np.random.default_rng(seed)
    trials = [make_trial(k, rng, card_cm, speeds) for k in KINDS for _ in range(n)]
    order = rng.permutation(len(trials))
    return [trials[i] for i in order]


def render(
    trial: Trial | None, t: float | None, rng: np.random.Generator, rotate: int = 0
) -> bytes:
    """One camera frame (JPEG). No card when ``trial`` or ``t`` is None."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (FRAME, FRAME), (150, 150, 155))
    d = ImageDraw.Draw(img)
    d.rectangle([0, FRAME * 0.62, FRAME, FRAME], fill=(115, 110, 100))  # floor
    if trial is not None and t is not None:
        z = trial.z(t)
        xc = FRAME / 2 - FOCAL * trial.x_cm / z
        half = FOCAL * trial.card_cm / z / 2
        d.rectangle([xc - half, FRAME / 2 - half, xc + half, FRAME / 2 + half], fill=(235, 205, 35))
    arr = np.asarray(img, dtype=np.int16) + rng.integers(-6, 7, (FRAME, FRAME, 3))
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    if rotate:
        img = img.rotate(rotate, expand=True)  # the real camera sits turned in some mouths
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


class _Latest:
    """The newest frame, read the way dog-follow's FrameReader is: ``latest()``, ``frames``."""

    def __init__(self):
        self.lock = threading.Lock()
        self.jpeg: bytes | None = None
        self.t = 0.0
        self.frames = 0

    def put(self, jpeg: bytes, t: float) -> None:
        with self.lock:
            self.jpeg, self.t = jpeg, t
            self.frames += 1

    def latest(self) -> tuple[bytes | None, float]:
        with self.lock:
            return self.jpeg, self.t


class SceneCamera:
    """The simulator's camera: drawn trials back to back, about 11 frames a second."""

    port = "simulator"

    def __init__(
        self,
        card_cm: float = 20.0,
        speeds=(40.0, 150.0),
        fps: float = 11.0,
        seed: int = 0,
        rotate: int = 0,
    ):
        self.card_cm, self.speeds, self.fps, self.rotate = card_cm, speeds, fps, rotate
        self.error: str | None = None
        self.reader = _Latest()
        self._rng = np.random.default_rng(seed)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._trial: Trial | None = None
        self._t0 = 0.0
        self._index = -1
        self._kinds: list[str] = []

    def start(self) -> None:
        threading.Thread(target=self._run, name="scene-camera", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def current(self) -> tuple[int, Trial | None, float]:
        with self._lock:
            return self._index, self._trial, self._t0

    def _next_kind(self) -> str:
        if not self._kinds:
            self._kinds = [str(k) for k in self._rng.permutation(KINDS)]
        return self._kinds.pop()

    def _run(self) -> None:
        period = 1.0 / self.fps
        due = time.monotonic()
        while not self._stop.is_set():
            now = time.monotonic()
            with self._lock:
                if self._trial is None or now - self._t0 > self._trial.duration + GAP_S:
                    kind = self._next_kind()
                    self._trial = make_trial(kind, self._rng, self.card_cm, self.speeds)
                    self._t0, self._index = now, self._index + 1
                trial, t = self._trial, now - self._t0
            self.reader.put(
                render(trial, t if t <= trial.duration else None, self._rng, self.rotate), now
            )
            due += period
            self._stop.wait(max(0.0, due - time.monotonic()))


@dataclass
class Window:
    """One labelled trial on some clock: which brains escaped in it, and when."""

    kind: str
    t_start: float  # escapes count from here (after the pre-roll)
    t_end: float
    t_contact: float | None = None  # rush only; None while unknown
    side: int = 0  # where the card is: +1 left, -1 right, 0 centre or unknown
    params: dict[str, Any] | None = None
    fires: dict[str, tuple[float, int]] = field(default_factory=dict)

    def fire(self, name: str, t: float, side: int) -> None:
        if self.t_start <= t <= self.t_end and name not in self.fires:
            self.fires[name] = (t, side)

    def observe(self, t: float, width: float) -> None:
        """Real trials: contact is the first frame the card fills CONTACT_W of the width."""
        if (
            self.kind == "rush"
            and self.t_contact is None
            and width >= CONTACT_W
            and self.t_start <= t <= self.t_end
        ):
            self.t_contact = t

    def outcome(self, name: str) -> dict[str, Any]:
        f = self.fires.get(name)
        if self.kind != "rush":
            return {"fired": f is not None}
        if f is None:
            return {"fired": False, "caught": False}
        if self.t_contact is None:
            return {"fired": True, "caught": None}  # contact never seen: cannot score timing
        caught = f[0] < self.t_contact
        return {
            "fired": True,
            "caught": caught,
            "warning_ms": round((self.t_contact - f[0]) * 1000) if caught else None,
            "side_ok": (f[1] == self.side) if self.side else None,
        }

    def record(self, names: list[str]) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "contact_seen": self.t_contact is not None,
            "trial": self.params,
            "outcomes": {n: self.outcome(n) for n in names},
        }


def trial_params(trial: Trial) -> dict[str, Any]:
    return {k: round(v, 2) if isinstance(v, float) else v for k, v in asdict(trial).items()}


class Scoreboard:
    """Counts per brain, and the table rows: one per group, copies as median (range)."""

    def __init__(self, brains: list[tuple[str, str]]):
        self.brains = brains  # (name, group)
        self.windows: list[Window] = []

    def add(self, window: Window) -> None:
        self.windows.append(window)

    def counts(self, name: str) -> dict[str, Any]:
        c: dict[str, Any] = {k: 0 for k in ("rush", "caught", "stop_short", "fa_stop")}
        c |= {"move_away": 0, "fa_away": 0, "side_n": 0, "side_ok": 0, "warn": []}
        for w in self.windows:
            o = w.outcome(name)
            if w.kind == "rush":
                c["rush"] += 1
                if o.get("caught"):
                    c["caught"] += 1
                    c["warn"].append(o["warning_ms"])
                if o.get("side_ok") is not None:
                    c["side_n"] += 1
                    c["side_ok"] += int(o["side_ok"])
            elif w.kind == "stop_short":
                c["stop_short"] += 1
                c["fa_stop"] += int(o["fired"])
            else:
                c["move_away"] += 1
                c["fa_away"] += int(o["fired"])
        return c

    def rows(self) -> list[dict[str, Any]]:
        out = []
        groups: dict[str, list[str]] = {}
        for name, group in self.brains:
            if group == "baseline" or group == "connectome":
                out.append(self._row(name, [name]))
            else:
                groups.setdefault(group, []).append(name)
        for group, names in groups.items():
            out.insert(1 if group == "rewired" else len(out) - 2, self._row(group, names))
        return out

    def _row(self, label: str, names: list[str]) -> dict[str, Any]:
        cs = [self.counts(n) for n in names]
        n_rush, n_stop, n_away = cs[0]["rush"], cs[0]["stop_short"], cs[0]["move_away"]

        def cell(key: str, n: int) -> str:
            if not n:
                return "-"
            vals = [c[key] for c in cs]
            if len(vals) == 1:
                return f"{vals[0]}/{n}"
            med = statistics.median(vals)
            med_s = f"{med:g}"
            return f"{med_s}/{n} ({min(vals)}-{max(vals)})"

        warns = [statistics.median(c["warn"]) for c in cs if c["warn"]]
        if not warns:
            warning = "-"
        elif len(names) == 1:
            warning = f"{warns[0]:.0f} ms"
        else:
            warning = f"{statistics.median(warns):.0f} ms ({len(warns)} of {len(names)} caught any)"
        side_n = sum(c["side_n"] for c in cs)
        side = f"{sum(c['side_ok'] for c in cs)}/{side_n}" if side_n else "-"
        return {
            "label": label if len(names) == 1 else f"{label} x{len(names)}",
            "copies": len(names),
            "caught": cell("caught", n_rush),
            "warning": warning,
            "fa_stop": cell("fa_stop", n_stop),
            "fa_away": cell("fa_away", n_away),
            "side": side,
        }
