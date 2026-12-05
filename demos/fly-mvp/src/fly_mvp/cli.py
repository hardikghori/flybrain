"""fly-mvp: the fly's escape circuit watches a looming yellow card through the robot's camera.

uv run fly-mvp --mock --open             # simulator: drawn trials, scored on their own
uv run fly-mvp --bench 20                # no robot: 20 drawn trials of each kind, the table
uv run fly-mvp --port COM5 --camera-port COM7 --open                      # watch only
uv run fly-mvp --port COM5 --camera-port COM7 --mode escape --i-have-space --open

Every camera frame becomes two numbers: how much of the left and of the right half of the
picture the yellow card covers. All brains get the same numbers on the same tick: the escape
circuit cut from FlyWire, rewired and random copies of it (the same model, the kit's fitted
settings unchanged) and two non-fly baselines. One brain drives the robot (in escape mode it
walks back); the others are scored silently. Trial buttons on the page label each trial;
every finished trial goes to fly-mvp-results/trials-*.jsonl.
"""

from __future__ import annotations

import argparse
import json
import signal
import sys
import threading
import time
import webbrowser
from importlib import resources
from pathlib import Path
from typing import Any

from flybrain_demo_api import status
from flybrain_demo_api.web import DashboardServer, FrameHub
from flybrain_edge.bittle import Bittle, MockBittle, MockTransport, TransportError, open_transport
from flybrain_edge.bittle.robot import BittleError
from interface.eye import Eye, open_eye

from .brains import DRIVERS, NOTHING, look_at, make_brains, vision_args
from .trials import KINDS, PREROLL_S, WORDS, SceneCamera, Scoreboard, Window, trial_params

PUBLISH_S = 0.1
SKILL_TIMEOUT_S = 2.0
BACK = "bk"  # the firmware maps it to bkF
STAND = "up"
LEGS_LOCKED = "escape mode walks the robot back: start with --i-have-space (Flydeck asks)"


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="fly-mvp", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    link = ap.add_mutually_exclusive_group()  # the Flydeck contract: --mock, --port, --ble
    link.add_argument("--mock", action="store_true", help="simulated robot, drawn trials")
    link.add_argument("--port", metavar="PATH", help="robot USB serial device (default: find it)")
    link.add_argument(
        "--ble", nargs="?", const="", default=None, metavar="NAME", help="Bluetooth LE"
    )
    ap.add_argument("--http-port", type=int, default=8804, help="dashboard port (0 = any)")
    ap.add_argument("--open", action="store_true", help="open the dashboard in a browser")
    ap.add_argument("--no-open", action="store_true", help="never open a browser")
    ap.add_argument(
        "--i-have-space", action="store_true", help="allow escape mode (the legs walk back)"
    )
    ap.add_argument(
        "--mode",
        choices=("watch", "escape"),
        default="watch",
        help="watch: score only, legs still; escape: the driving brain walks the robot back",
    )
    ap.add_argument("--driver", choices=tuple(DRIVERS), default="connectome")
    ap.add_argument("--rewired", type=int, default=5, help="rewired copies scored alongside")
    ap.add_argument("--random", type=int, default=3, help="random copies scored alongside")
    ap.add_argument(
        "--gain",
        type=float,
        default=1.0,
        help="camera mapping: proximity = gain x share of each half-picture the card covers",
    )
    ap.add_argument("--trial-s", type=float, default=4.0, help="length of a labelled trial")
    ap.add_argument("--back-s", type=float, default=1.5, help="walk back this long (max 3)")
    cam = ap.add_argument_group("camera")
    cam.add_argument("--camera-port", default="", help="e.g. COM7; empty: find it")
    cam.add_argument("--rotate", type=int, choices=(0, 90, 180, 270), default=0)
    col = ap.add_argument_group("yellow detector (dog-follow's defaults)")
    col.add_argument("--hue-min", type=int, default=15)
    col.add_argument("--hue-max", type=int, default=50)
    col.add_argument("--sat-min", type=int, default=55)
    col.add_argument("--val-min", type=int, default=90)
    col.add_argument("--min-pixels", type=int, default=150)
    col.add_argument("--join-px", type=int, default=6)
    sim = ap.add_argument_group("simulator and bench")
    sim.add_argument("--card-cm", type=float, default=20.0, help="drawn card width")
    sim.add_argument("--seed", type=int, default=1)
    sim.add_argument(
        "--bench", type=int, default=0, metavar="N", help="no robot: N drawn trials of each kind"
    )
    ap.add_argument("--duration", type=float, default=None, help="stop after N seconds")
    return ap


def fail(code: int, message: str) -> int:
    print(f"fly-mvp: {message}", file=sys.stderr)
    status.failed(message)
    return code


class Inbox:
    """Commands from the page, checked here and carried out by the main loop, the only
    code that talks to the robot (Safety rule 2)."""

    def __init__(self, names: list[str], legs_allowed: bool, auto: bool):
        self.names, self.legs_allowed, self.auto = names, legs_allowed, auto
        self._lock = threading.Lock()
        self._items: list[dict[str, Any]] = []

    def command(self, cmd: dict[str, Any]) -> dict[str, Any]:
        act = cmd.get("action")
        if act == "trial":
            if self.auto:
                return {"ok": False, "error": "the simulator labels its own trials"}
            if cmd.get("kind") not in KINDS:
                return {"ok": False, "error": f"unknown trial kind {cmd.get('kind')!r}"}
        elif act == "driver":
            if cmd.get("name") not in self.names:
                return {"ok": False, "error": f"unknown brain {cmd.get('name')!r}"}
        elif act == "mode":
            if cmd.get("mode") not in ("watch", "escape"):
                return {"ok": False, "error": f"unknown mode {cmd.get('mode')!r}"}
            if cmd["mode"] == "escape" and not self.legs_allowed:
                return {"ok": False, "error": LEGS_LOCKED}
        elif act not in ("stand", "rest"):
            return {"ok": False, "error": f"unknown action {act!r}"}
        with self._lock:
            self._items.append(cmd)
        return {"ok": True}

    def take(self) -> list[dict[str, Any]]:
        with self._lock:
            items, self._items = self._items, []
        return items


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    if a.bench:
        from .bench import main_bench

        return main_bench(a)
    if not 0.5 <= a.trial_s <= 30 or not 0.2 <= a.back_s <= 3.0:
        return fail(2, "--trial-s must be 0.5 to 30 s and --back-s 0.2 to 3 s")
    legs_allowed = a.mock or a.i_have_space  # Safety rule 3
    if a.mode == "escape" and not legs_allowed:
        return fail(2, LEGS_LOCKED)

    stop = threading.Event()  # Safety rule 1: the first Ctrl-C only asks us to finish

    def on_signal(*_):
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        stop.set()

    previous = signal.signal(signal.SIGINT, on_signal), signal.signal(signal.SIGTERM, on_signal)

    status.state("connecting")
    transport = MockTransport(MockBittle()) if a.mock else open_transport(port=a.port, ble=a.ble)
    bot = Bittle(transport)
    try:
        bot.connect(boot_timeout=0.5 if a.mock else 12.0)
    except (TransportError, BittleError) as e:
        try:
            transport.close()
        except Exception:  # noqa: BLE001, S110 - best effort after a failed connect
            pass
        return fail(4, f"cannot connect: {e}")

    brains = make_brains(a.rewired, a.random)
    names = [b.name for b in brains]
    board = Scoreboard([(b.name, b.group) for b in brains])
    vargs = vision_args(
        rotate=a.rotate,
        hue_min=a.hue_min,
        hue_max=a.hue_max,
        sat_min=a.sat_min,
        val_min=a.val_min,
        min_pixels=a.min_pixels,
        join_px=a.join_px,
    )
    scene = SceneCamera(card_cm=a.card_cm, seed=a.seed, rotate=a.rotate) if a.mock else None
    if scene is not None:
        eye = Eye("simulator", lambda: scene)
    else:
        eye = open_eye(
            "auto",
            a.camera_port,
            False,
            gait=lambda: STAND,
            skip_ports=(a.port, getattr(transport, "port", None)),  # never probe the robot
        )

    inbox = Inbox(names, legs_allowed, auto=scene is not None)
    hub = FrameHub()
    page = resources.files("fly_mvp").joinpath("static/index.html").read_bytes()
    try:
        server = DashboardServer(hub, inbox.command, port=a.http_port, page=page).start()
    except OSError as e:
        bot.close()
        return fail(5, f"dashboard port {a.http_port} unavailable ({e})")
    print(f"fly-mvp: dashboard at {server.url}", flush=True)
    if a.open and not a.no_open:
        webbrowser.open(server.url)

    st: dict[str, Any] = {
        "mode": a.mode,
        "driver": DRIVERS[a.driver],
        "phase": "standing up",
        "standing": True,
        "back_until": None,
        "results": None,
    }
    robot = {"model": bot.model, "version": bot.version, "link": transport.description}
    last: dict[str, Any] = dict.fromkeys(names)
    fires = dict.fromkeys(names, 0)
    fired_at: dict[str, float | None] = dict.fromkeys(names)
    look = NOTHING
    window: Window | None = None

    def save(w: Window) -> None:
        board.add(w)
        out_dir = Path("fly-mvp-results")
        if st["results"] is None:
            out_dir.mkdir(exist_ok=True)
            st["results"] = str(out_dir / time.strftime("trials-%Y%m%d-%H%M%S.jsonl"))
        rec = w.record(names) | {
            "time": time.strftime("%H:%M:%S"),
            "source": "simulator" if scene is not None else "camera",
            "mode": st["mode"],
            "driver": st["driver"],
            "gain": a.gain,
        }
        with open(st["results"], "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")

    def watching() -> str:
        if st["mode"] == "escape":
            return f"escape mode: {st['driver']} walks the robot back"
        return f"watching: {st['driver']} would walk the robot back"

    def publish(now: float) -> None:
        hub.publish(
            {
                "phase": st["phase"],
                "robot": robot | {"low_power": bot.low_power},
                "mode": st["mode"],
                "legs_allowed": legs_allowed,
                "auto": scene is not None,
                "driver": st["driver"],
                "escaping": st["back_until"] is not None,
                "standing": st["standing"],
                "eye": eye.poll(now) | {"rotate": a.rotate},
                "look": {
                    "seen": look.seen,
                    "left": round(look.prox_left, 3),
                    "right": round(look.prox_right, 3),
                    "x0": look.x0,
                    "x1": look.x1,
                },
                "brains": [
                    {
                        "name": b.name,
                        "group": b.group,
                        "level": None
                        if last[b.name] is None
                        else round(last[b.name].drive / (last[b.name].threshold or 1.0), 3),
                        "fires": fires[b.name],
                        "ago": None
                        if fired_at[b.name] is None
                        else round(now - fired_at[b.name], 1),
                    }
                    for b in brains
                ],
                "trial": None
                if window is None
                else {
                    "kind": WORDS[window.kind],
                    "left_s": round(max(0.0, window.t_end - now), 1),
                    "counting": now >= window.t_start,
                },
                "done": len(board.windows),
                "board": board.rows(),
                "results": st["results"],
            }
        )

    code = 0
    scene_index = -1
    last_frame_t = 0.0
    try:
        status.ready(server.url)
        robot["voltage"] = bot.read_voltage()
        bot.stand()
        eye.start()
        status.state("running")
        st["phase"] = watching()
        t_start = time.monotonic()
        last_publish = 0.0
        while not stop.is_set():
            now = time.monotonic()
            if a.duration is not None and now - t_start >= a.duration:
                break

            for cmd in inbox.take():
                act = cmd["action"]
                if act == "driver":
                    st["driver"] = cmd["name"]
                elif act == "mode":
                    st["mode"] = cmd["mode"]
                elif act == "trial":
                    if window is not None:
                        save(window)
                    window = Window(cmd["kind"], now, now + a.trial_s)
                elif act == "stand":
                    st["back_until"] = None
                    bot.stand()
                    st["standing"] = True
                elif act == "rest":
                    st["back_until"] = None
                    bot.rest()
                    st["standing"] = False
                if act in ("driver", "mode", "stand"):
                    st["phase"] = watching()
                elif act == "rest":
                    st["phase"] = "resting: escapes do not move the legs; press Stand"

            camera = eye.camera
            if camera is not None:
                jpeg, t = camera.reader.latest()
                if jpeg is not None and t != last_frame_t:
                    dt = min(0.5, max(0.02, t - last_frame_t)) if last_frame_t else 1 / 11
                    last_frame_t = t
                    look = look_at(jpeg, vargs, a.gain)
                    for b in brains:  # every brain, the same numbers, the same tick
                        out = b.model.step(look.prox_left, look.prox_right, dt)
                        last[b.name] = out
                        if not out.trigger:
                            continue
                        fires[b.name] += 1
                        fired_at[b.name] = t
                        if window is not None:
                            window.fire(b.name, t, out.side)
                        if (
                            b.name == st["driver"]
                            and st["mode"] == "escape"
                            and legs_allowed
                            and st["standing"]
                            and st["back_until"] is None
                        ):
                            bot.skill(BACK, timeout=SKILL_TIMEOUT_S)
                            st["back_until"] = time.monotonic() + a.back_s
                            st["phase"] = f"escape: {b.name} fired, walking back"
                    if window is not None:
                        window.observe(t, look.width)

            if scene is not None:  # the simulator labels its own trials
                index, trial, t0 = scene.current()
                if trial is not None and index != scene_index:
                    scene_index = index
                    if window is not None:
                        save(window)
                    contact = None if trial.contact_t is None else t0 + trial.contact_t
                    window = Window(
                        trial.kind,
                        t0 + PREROLL_S,
                        t0 + trial.duration,
                        contact,
                        trial.side,
                        trial_params(trial),
                    )
            if window is not None and now > window.t_end + 0.3:
                save(window)
                window = None

            if st["back_until"] is not None and time.monotonic() >= st["back_until"]:
                bot.skill(STAND, timeout=SKILL_TIMEOUT_S)
                st["back_until"] = None
                st["phase"] = watching()

            if now - last_publish >= PUBLISH_S:
                publish(now)
                last_publish = now
            stop.wait(0.01)
    except Exception as e:  # noqa: BLE001 - any error must still rest the robot
        status.failed(f"error: {e}")
        print(f"fly-mvp: error: {e!r}; resting the robot", file=sys.stderr)
        code = 1
    finally:
        st["phase"] = "resting"
        try:
            publish(time.monotonic())
        except Exception:  # noqa: BLE001, S110 - the dashboard is a nicety at this point
            pass
        eye.stop()
        bot.close()  # always rests, whatever happened
        server.stop()
        signal.signal(signal.SIGINT, previous[0])
        signal.signal(signal.SIGTERM, previous[1])
    saved = f", saved {st['results']}" if st["results"] else ""
    print(f"fly-mvp: done, {len(board.windows)} trials scored{saved}; robot resting")
    return code


if __name__ == "__main__":
    sys.exit(main())
