"""Tests on the simulator and on the pure logic. Run without a robot or a camera."""

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

from interface.cli import main
from interface.controls import LEGS_LOCKED, Controls, CounterRate, Timing
from interface.flydeck import SPEC


def test_spec_is_valid():
    SPEC.validate()
    argv = SPEC.argv("mock", {}, 0)
    assert argv[0] == "--mock" and "--i-have-space" in argv


def test_held_move_walks_and_lapses_without_a_repeat():
    c = Controls(legs_allowed=True, hold_s=1.0)
    assert c.command({"action": "move", "dir": "forward"}, now=10.0)["ok"]
    assert c.gait(10.9) == "wkF"
    assert c.command({"action": "move", "dir": "forward"}, now=10.9)["ok"]  # the page repeats
    assert c.gait(11.8) == "wkF"
    assert c.gait(12.0) is None  # no repeat for more than 1 s: dead-man, stand


def test_release_and_postures():
    c = Controls(legs_allowed=True)
    c.command({"action": "move", "dir": "left"}, now=0.0)
    assert c.gait(0.1) == "vtL"
    assert c.command({"action": "stop"})["ok"]
    assert c.gait(0.2) is None
    assert c.command({"action": "rest"})["ok"]
    assert c.take_posture() == "rest" and c.take_posture() is None  # one shot
    assert c.command({"action": "look_right"})["ok"]
    assert c.take_look() == -45 and c.take_look() is None


def test_jump_is_one_shot_stops_a_walk_and_needs_space():
    c = Controls(legs_allowed=True)
    c.command({"action": "move", "dir": "forward"}, now=0.0)
    assert c.command({"action": "jump"}, now=0.1)["ok"]
    assert c.gait(0.2) is None  # a jump ends the walk
    assert c.take_trick() == "jmp" and c.take_trick() is None  # one shot, never repeated
    locked = Controls(legs_allowed=False)
    assert locked.command({"action": "jump"}) == {"ok": False, "error": LEGS_LOCKED}
    assert locked.take_trick() is None


def test_legs_locked_without_space_but_head_works():
    c = Controls(legs_allowed=False)
    reply = c.command({"action": "move", "dir": "forward"})
    assert reply == {"ok": False, "error": LEGS_LOCKED}
    assert c.gait() is None
    assert c.command({"action": "look_left"})["ok"]


def test_unknown_commands_are_refused():
    c = Controls(legs_allowed=True)
    assert not c.command({"action": "move", "dir": "up"})["ok"]
    assert not c.command({"action": "dance"})["ok"]


def test_timing_ranks():
    t = Timing()
    for ms in (10, 20, 30, 40, 100):
        t.add(ms / 1000, True)
    t.add(4.0, False)
    s = t.summary()
    assert (s["cmd_last_ms"], s["cmd_p50_ms"], s["cmd_p95_ms"]) == (100.0, 30.0, 100.0)
    assert (s["cmd_sent"], s["cmd_failed"]) == (6, 1)


def test_counter_rate():
    r = CounterRate(window=2.0)
    assert r.update(0, 0.0) is None
    assert r.update(10, 1.0) == 10.0


def test_runs_on_the_simulator():
    assert main(["--mock", "--http-port", "0", "--duration", "3"]) == 0


def test_bad_hold_timeout():
    assert main(["--mock", "--hold-timeout", "9"]) == 2


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=2) as r:
        return json.loads(r.read())


def _post(url: str, body: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=2) as r:
        return json.loads(r.read())


def test_page_drives_the_simulator_and_the_dead_man_stops_it():
    """End to end: the dashboard's own HTTP calls walk the simulated robot, and with no
    repeat it stands again; the Eye and Performance sections fill in."""
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    env = dict(os.environ, FLYDECK_STATUS="1")
    cmd = [sys.executable, "-m", "interface.cli", "--mock", "--http-port", str(port)]
    cmd += ["--duration", "8", "--hold-timeout", "0.5"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    try:
        deadline = time.monotonic() + 20
        state: dict = {}
        while time.monotonic() < deadline:
            try:
                state = _get(base + "/api/state")
                if state.get("eye", {}).get("fps"):
                    break
            except OSError:
                pass
            time.sleep(0.2)
        assert state.get("eye", {}).get("source") == "simulator"
        assert state["eye"]["fps"] > 0

        assert _post(base + "/api/command", {"action": "move", "dir": "forward"})["ok"]
        time.sleep(0.4)
        assert _get(base + "/api/state")["move"]["gait"] == "wkF"
        time.sleep(1.0)  # no repeat: the dead-man lapses after 0.5 s
        state = _get(base + "/api/state")
        assert state["move"]["gait"] == "up"
        assert state["perf"]["cmd_sent"] >= 3 and state["perf"]["cmd_p50_ms"] is not None

        out, err = proc.communicate(timeout=30)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert proc.returncode == 0, err
    events = [json.loads(ln[8:])["event"] for ln in out.splitlines() if ln.startswith("FLYDECK ")]
    assert events[:2] == ["state", "ready"] and "running" in out
