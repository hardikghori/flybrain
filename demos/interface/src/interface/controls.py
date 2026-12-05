"""What the Movement buttons do, the dead-man rule, and the numbers in Performance.

Pure Python, no robot: the main loop asks ``Controls.gait(now)`` what the legs should run,
times every command it sends with ``Timing``, and turns counters into rates with
``CounterRate``. That keeps the safety rule testable without hardware.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any

# button -> (OpenCat skill, words on the page). The firmware keeps a gait running until it gets
# the next skill, so letting go means sending the stand posture.
MOVES: dict[str, tuple[str, str]] = {
    "forward": ("wkF", "walking forward"),
    "back": ("bk", "walking back"),
    "left": ("vtL", "turning left in place"),
    "right": ("vtR", "turning right in place"),
    "curve_left": ("wkL", "walking, curving left"),
    "curve_right": ("wkR", "walking, curving right"),
}
MOVING = frozenset(skill for skill, _ in MOVES.values())
STAND = "up"
REST = "rest"
# one-shot trick: runs once per press (never repeated by the dead-man), then the robot stands.
# Tried on a real Bittle X (B10_250717) over BLE on 2026-12-05: echo about 0.9 s after sending.
JUMP = "jmp"

# head pan targets in degrees; + = look left (protocol.DEFAULT_PAN_SIGN, unverified on hardware).
# The camera sits in the mouth, so this aims the Eye.
LOOKS: dict[str, int] = {"look_left": 45, "look_center": 0, "look_right": -45}

_WORDS = {skill: words for skill, words in MOVES.values()} | {
    STAND: "standing",
    REST: "resting",
    JUMP: "jumping",
}

LEGS_LOCKED = "legs locked: start with --i-have-space (Flydeck asks you to confirm space)"


def words_for(skill: str) -> str:
    return _WORDS.get(skill, skill)


class Controls:
    """The latest wish from the page, and the dead-man rule that turns it into a gait.

    While a button or key is held, the page repeats its move about every 0.3 s. When no repeat
    has arrived for ``hold_s`` seconds (key released, tab closed, laptop asleep, link lost),
    the wish lapses and the robot stands. Stand, rest and head moves are one-shot requests
    that the main loop takes once."""

    def __init__(self, legs_allowed: bool, hold_s: float = 1.0):
        self.legs_allowed = legs_allowed
        self.hold_s = hold_s
        self._lock = threading.Lock()
        self._move: str | None = None
        self._move_t = 0.0
        self._posture: str | None = None
        self._look: int | None = None
        self._trick: str | None = None

    def command(self, cmd: dict[str, Any], now: float | None = None) -> dict[str, Any]:
        """Handle one POST from the page; the reply goes back to the page as is."""
        now = time.monotonic() if now is None else now
        action = cmd.get("action")
        with self._lock:
            if action == "move":
                direction = cmd.get("dir")
                if direction not in MOVES:
                    return {"ok": False, "error": f"unknown direction {direction!r}"}
                if not self.legs_allowed:
                    return {"ok": False, "error": LEGS_LOCKED}
                self._move, self._move_t = direction, now
                return {"ok": True}
            if action == "stop":
                self._move = None
                return {"ok": True}
            if action in ("stand", "rest"):
                self._move = None
                self._posture = action
                return {"ok": True}
            if action == "jump":
                if not self.legs_allowed:
                    return {"ok": False, "error": LEGS_LOCKED}
                self._move = None
                self._trick = JUMP
                return {"ok": True}
            if action in LOOKS:
                self._look = LOOKS[action]
                return {"ok": True}
        return {"ok": False, "error": f"unknown action {action!r}"}

    def gait(self, now: float | None = None) -> str | None:
        """The move skill the legs should run now, or None when they should stand still."""
        now = time.monotonic() if now is None else now
        with self._lock:
            if self._move is not None and now - self._move_t > self.hold_s:
                self._move = None  # dead-man: no repeat in time
            return MOVES[self._move][0] if self._move is not None else None

    def take_posture(self) -> str | None:
        """ "stand" or "rest" once after the page asked for it, else None."""
        with self._lock:
            posture, self._posture = self._posture, None
            return posture

    def take_trick(self) -> str | None:
        """The trick skill (jump) once after the page asked for it, else None."""
        with self._lock:
            trick, self._trick = self._trick, None
            return trick

    def take_look(self) -> int | None:
        """A head pan target once after the page asked for it, else None."""
        with self._lock:
            look, self._look = self._look, None
            return look


class Timing:
    """Round trip of every command we send: from the write to the firmware's echo, in ms."""

    def __init__(self, keep: int = 50):
        self._ms: deque[float] = deque(maxlen=keep)
        self.sent = 0
        self.failed = 0

    def add(self, seconds: float, ok: bool) -> None:
        self.sent += 1
        if ok:
            self._ms.append(seconds * 1000.0)
        else:
            self.failed += 1

    def summary(self) -> dict[str, Any]:
        ms = sorted(self._ms)

        def rank(q: float) -> float | None:  # nearest rank over the last ``keep`` commands
            if not ms:
                return None
            return round(ms[min(len(ms) - 1, int(q * (len(ms) - 1) + 0.5))], 1)

        return {
            "cmd_last_ms": round(self._ms[-1], 1) if self._ms else None,
            "cmd_p50_ms": rank(0.5),
            "cmd_p95_ms": rank(0.95),
            "cmd_sent": self.sent,
            "cmd_failed": self.failed,
        }


class CounterRate:
    """Rate of a counter that only grows (frames, loop turns) over the last ``window`` s."""

    def __init__(self, window: float = 2.0):
        self.window = window
        self._points: deque[tuple[float, int]] = deque()

    def update(self, count: int, now: float) -> float | None:
        self._points.append((now, count))
        while len(self._points) > 2 and now - self._points[0][0] > self.window:
            self._points.popleft()
        (t0, c0), (t1, c1) = self._points[0], self._points[-1]
        if t1 <= t0:
            return None
        return round((c1 - c0) / (t1 - t0), 1)
