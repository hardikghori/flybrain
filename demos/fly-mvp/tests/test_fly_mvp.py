"""Tests on the simulator and on the pure logic. Run without a robot or a camera."""

import json

import numpy as np
from fly_mvp.bench import run_bench, table
from fly_mvp.brains import look_at, vision_args
from fly_mvp.cli import LEGS_LOCKED, Inbox, main
from fly_mvp.flydeck import SPEC
from fly_mvp.trials import CONTACT_CM, PREROLL_S, Scoreboard, Trial, Window, render


def test_spec_is_valid():
    SPEC.validate()
    argv = SPEC.argv("mock", {}, 0)
    assert argv[0] == "--mock" and "--mode" in argv


def test_card_on_the_left_feeds_the_left_half():
    rng = np.random.default_rng(0)
    args = vision_args(join_px=0)
    left = look_at(render(Trial("stop_short", 50, 12.0, 40, 40, 20), 5.0, rng), args)
    centre = look_at(render(Trial("stop_short", 50, 0.0, 40, 40, 20), 5.0, rng), args)
    assert left.seen and left.prox_left > 0.5 and left.prox_right < 0.1
    assert centre.seen and abs(centre.prox_left - centre.prox_right) < 0.05
    assert look_at(render(None, None, rng), args).seen is False


def test_rush_reaches_contact_on_time():
    tr = Trial("rush", 100.0, 0.0, 108.0, 40.0, 20.0)
    assert tr.contact_t == PREROLL_S + 1.0
    assert tr.z(0.5) == 108.0  # standing still in the pre-roll
    assert tr.z(tr.contact_t) == CONTACT_CM


def test_window_scores_catch_late_and_false_alarm():
    w = Window("rush", 1.0, 3.0, t_contact=2.0, side=1)
    w.fire("a", 1.8, 1)
    w.fire("b", 2.1, 1)
    w.fire("c", 0.5, 1)  # in the pre-roll: not counted
    assert w.outcome("a") == {"fired": True, "caught": True, "warning_ms": 200, "side_ok": True}
    assert w.outcome("b")["caught"] is False
    assert w.outcome("c") == {"fired": False, "caught": False}
    s = Window("stop_short", 1.0, 3.0)
    s.fire("a", 2.5, 0)
    assert s.outcome("a") == {"fired": True}


def test_real_trial_contact_is_the_first_big_frame():
    w = Window("rush", 0.0, 4.0)
    w.observe(1.0, 0.3)
    w.observe(1.5, 0.7)
    w.observe(1.6, 0.9)
    assert w.t_contact == 1.5


def test_board_rows_keep_groups_in_order():
    brains = [("connectome", "connectome"), ("rewired 0", "rewired"), ("rewired 1", "rewired")]
    brains += [("random 0", "random"), ("looming rate", "baseline"), ("closeness", "baseline")]
    board = Scoreboard(brains)
    w = Window("rush", 0.0, 2.0, t_contact=1.5)
    w.fire("rewired 1", 1.0, 0)
    board.add(w)
    rows = board.rows()
    assert [r["label"] for r in rows] == [
        "connectome",
        "rewired x2",
        "random",
        "looming rate",
        "closeness",
    ]
    assert rows[1]["caught"] == "0.5/1 (0-1)"


def test_bench_runs_every_brain_on_the_same_trials():
    board, records = run_bench(n=1, n_rewired=1, n_random=1)
    assert len(board.windows) == 3 and len(records) == 3
    assert set(records[0]["outcomes"]) == {
        "connectome",
        "rewired 0",
        "random 0",
        "looming rate",
        "closeness",
    }
    assert "rush caught" in table(board.rows())


def test_inbox_refuses_what_it_cannot_do():
    names = ["connectome", "closeness"]
    box = Inbox(names, legs_allowed=False, auto=False)
    assert box.command({"action": "mode", "mode": "escape"}) == {"ok": False, "error": LEGS_LOCKED}
    assert not box.command({"action": "trial", "kind": "jump"})["ok"]
    assert not box.command({"action": "driver", "name": "nobody"})["ok"]
    assert box.command({"action": "trial", "kind": "rush"})["ok"]
    assert box.take() == [{"action": "trial", "kind": "rush"}]
    auto = Inbox(names, legs_allowed=True, auto=True)
    assert not auto.command({"action": "trial", "kind": "rush"})["ok"]


def test_main_runs_on_the_simulator_and_saves_trials(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    argv = ["--mock", "--no-open", "--http-port", "0", "--duration", "9", "--mode", "escape"]
    assert main(argv) == 0
    files = list((tmp_path / "fly-mvp-results").glob("trials-*.jsonl"))
    assert len(files) == 1
    rec = json.loads(files[0].read_text(encoding="utf-8").splitlines()[0])
    assert rec["source"] == "simulator" and "connectome" in rec["outcomes"]


def test_bad_settings_exit_2():
    assert main(["--mock", "--no-open", "--back-s", "9"]) == 2
    assert main(["--port", "COM99", "--no-open", "--mode", "escape"]) == 2
