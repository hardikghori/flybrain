"""Offline bench: drawn trials through the real vision path, every brain on the same frames.

uv run fly-mvp --bench 20          # 20 trials of each kind, about a minute, no robot

Each frame is drawn, saved as JPEG, read back by dog-follow's yellow detector, turned into the
two proximity numbers, and fed to every brain. Brains are reset at the start of each trial.
Nothing is tuned on these trials: the circuits use the kit's fitted settings and the baselines
the kit's thresholds.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import numpy as np

from .brains import look_at, make_brains, vision_args
from .trials import PREROLL_S, Scoreboard, Window, make_trials, render, trial_params

COLUMNS = (
    ("label", "brain"),
    ("caught", "rush caught"),
    ("warning", "warning (median)"),
    ("fa_stop", "false alarm: stop short"),
    ("fa_away", "false alarm: move away"),
    ("side", "side right"),
)


def run_bench(
    n: int = 20,
    seed: int = 1,
    card_cm: float = 20.0,
    speeds=(40.0, 150.0),
    fps: float = 11.0,
    gain: float = 1.0,
    n_rewired: int = 5,
    n_random: int = 3,
    join_px: int = 0,
) -> tuple[Scoreboard, list[dict[str, Any]]]:
    """``join_px`` 0: the drawn card is one solid patch, so the patch-joining step (about
    15 ms a frame) is skipped; the live camera keeps dog-follow's 6."""
    brains = make_brains(n_rewired, n_random)
    names = [b.name for b in brains]
    board = Scoreboard([(b.name, b.group) for b in brains])
    args = vision_args(join_px=join_px)
    rng = np.random.default_rng(seed + 1000)
    dt = 1.0 / fps
    records = []
    for trial in make_trials(n, seed, card_cm, speeds):
        for b in brains:
            b.model.reset()
        w = Window(trial.kind, PREROLL_S, trial.duration, trial.contact_t, trial.side)
        w.params = trial_params(trial)
        steps = int(trial.duration / dt) + 1
        for i in range(steps):
            t = i * dt
            look = look_at(render(trial, t, rng), args, gain)
            for b in brains:
                out = b.model.step(look.prox_left, look.prox_right, dt)
                if out.trigger:
                    w.fire(b.name, t, out.side)
        board.add(w)
        records.append(w.record(names))
    return board, records


def table(rows: list[dict[str, Any]]) -> str:
    widths = [max(len(head), *(len(str(r[key])) for r in rows)) for key, head in COLUMNS]
    line = "  ".join(head.ljust(wd) for (_, head), wd in zip(COLUMNS, widths, strict=True))
    out = [line, "-" * len(line)]
    for r in rows:
        cells = (str(r[key]).ljust(wd) for (key, _), wd in zip(COLUMNS, widths, strict=True))
        out.append("  ".join(cells))
    return "\n".join(out)


def main_bench(a) -> int:
    t0 = time.monotonic()
    board, records = run_bench(
        n=a.bench,
        seed=a.seed,
        card_cm=a.card_cm,
        gain=a.gain,
        n_rewired=a.rewired,
        n_random=a.random,
    )
    rows = board.rows()
    took = time.monotonic() - t0
    print(
        f"fly-mvp bench: {a.bench} drawn trials of each kind, card {a.card_cm:g} cm, "
        f"speeds 40-150 cm/s, camera gain {a.gain:g}, seed {a.seed}, {took:.0f} s\n"
    )
    print(table(rows))
    print(
        "\nrush caught: escaped before the card touched. warning: how long before contact."
        "\nfalse alarm: escaped on a card that stopped short or moved away."
        "\nside right: the escape named the side the card was on (rush trials off centre)."
        "\nrewired/random: median over copies, (min-max) in brackets."
    )
    out_dir = Path("fly-mvp-results")
    out_dir.mkdir(exist_ok=True)
    path = out_dir / time.strftime("bench-%Y%m%d-%H%M%S.json")
    settings = {k: getattr(a, k) for k in ("bench", "seed", "card_cm", "gain", "rewired", "random")}
    path.write_text(
        json.dumps({"settings": settings, "rows": rows, "trials": records}, indent=1),
        encoding="utf-8",
    )
    print(f"\nsaved {path}")
    return 0
