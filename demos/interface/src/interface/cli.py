"""interface: drive the robot by hand, see what its camera sees, read its timing.

uv run interface --mock --open                          # simulator, drawn camera, no hardware
uv run interface --port COM5 --i-have-space --open      # USB (Windows; /dev/cu.* on a Mac)
uv run interface --ble --i-have-space --open            # Bluetooth
uv run interface --port COM5 --camera-port COM7 --i-have-space --open

One page, three sections. Movement: hold a button or key and the robot walks; let go and it
stands (dead-man). Eye: the camera in the robot's mouth, on its own USB-C cable. Performance:
command round trip, loop, IMU and camera rates. Start it from Flydeck for the robot picker.
"""

from __future__ import annotations

import argparse
import signal
import sys
import threading
import time
import webbrowser
from importlib import resources

from flybrain_demo_api import status
from flybrain_demo_api.web import DashboardServer, FrameHub
from flybrain_edge.bittle import Bittle, MockBittle, MockTransport, TransportError, open_transport
from flybrain_edge.bittle import protocol as P
from flybrain_edge.bittle.robot import BittleError

from .controls import MOVING, REST, STAND, Controls, CounterRate, Timing, words_for
from .eye import open_eye

PUBLISH_S = 0.1  # dashboard frames: 10 a second (the camera sends about 11)
VOLTAGE_EVERY_S = 60.0  # battery reading, only while standing still
SKILL_TIMEOUT_S = 2.0  # wait this long for a skill's echo; a lost echo delays the next command
IMU_HZ = 5.0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="interface",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    link = ap.add_mutually_exclusive_group()  # the Flydeck contract: --mock, --port, --ble
    link.add_argument("--mock", action="store_true", help="simulated robot (no hardware)")
    link.add_argument("--port", metavar="PATH", help="USB serial device (default: auto-detect)")
    link.add_argument(
        "--ble",
        nargs="?",
        const="",
        default=None,
        metavar="NAME",
        help="Bluetooth LE; optional name, e.g. BittleC2_BLE",
    )
    ap.add_argument("--http-port", type=int, default=8803, help="dashboard port (0 = any)")
    ap.add_argument("--open", action="store_true", help="open the dashboard in a browser")
    ap.add_argument("--no-open", action="store_true", help="never open a browser")
    ap.add_argument(
        "--i-have-space", action="store_true", help="allow the move buttons (the legs walk)"
    )
    ap.add_argument(
        "--hold-timeout",
        type=float,
        default=1.0,
        help="dead-man: stand this many seconds after the last held key or button (0.3-3)",
    )
    cam = ap.add_argument_group("camera (the Eye section)")
    cam.add_argument("--camera", choices=("auto", "off"), default="auto")
    cam.add_argument("--camera-port", default="", help="e.g. COM7; empty: find it")
    cam.add_argument(
        "--rotate",
        type=int,
        choices=(0, 90, 180, 270),
        default=0,
        help="turn the picture on the page by this much at start",
    )
    ap.add_argument("--duration", type=float, default=None, help="stop after N seconds")
    return ap


def fail(code: int, message: str) -> int:
    """Say why we cannot run (terminal and Flydeck) and return the exit code."""
    print(f"interface: {message}", file=sys.stderr)
    status.failed(message)
    return code


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    if not 0.3 <= a.hold_timeout <= 3.0:
        return fail(2, "--hold-timeout must be 0.3 to 3 seconds")
    legs_allowed = a.mock or a.i_have_space  # Safety rule 3: legs only when the user allowed

    # Safety rule 1: the first Ctrl-C (or Flydeck's Stop) only asks us to finish. Later
    # signals are ignored so they cannot interrupt the rest command below.
    stop = threading.Event()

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

    controls = Controls(legs_allowed=legs_allowed, hold_s=a.hold_timeout)
    timing = Timing()
    gait = [STAND]  # the last posture or gait sent; the simulator's camera moves with it
    eye = open_eye(
        camera=a.camera,
        camera_port=a.camera_port,
        mock=a.mock,
        gait=lambda: gait[0],
        skip_ports=(a.port, getattr(transport, "port", None)),  # never probe the robot's port
    )

    hub = FrameHub()
    page = resources.files("interface").joinpath("static/index.html").read_bytes()
    try:
        server = DashboardServer(hub, controls.command, port=a.http_port, page=page).start()
    except OSError as e:
        bot.close()
        return fail(5, f"dashboard port {a.http_port} unavailable ({e})")
    print(f"interface: dashboard at {server.url}", flush=True)
    if a.open and not a.no_open:
        webbrowser.open(server.url)

    def timed(name: str, send) -> None:
        """Send one command through Bittle (Safety rule 2) and time its round trip."""
        t0 = time.monotonic()
        ok = send()
        timing.add(time.monotonic() - t0, ok is not False)
        gait[0] = name

    robot = {
        "model": bot.model,
        "version": bot.version,
        "link": transport.description,
        "voltage": None,
    }
    view = {"phase": "standing up"}
    t_start = time.monotonic()
    loops = 0
    loop_rate = CounterRate()

    def publish(now: float) -> None:
        s = bot.latest_sample
        if s is not None:
            robot.update(
                yaw=round(s.yaw_deg, 1), pitch=round(s.pitch_deg, 1), roll=round(s.roll_deg, 1)
            )
        robot["low_power"] = bot.low_power
        hub.publish(
            {
                "phase": view["phase"],
                "robot": dict(robot),
                "move": {
                    "gait": gait[0],
                    "words": words_for(gait[0]),
                    "legs_allowed": legs_allowed,
                    "hold_s": a.hold_timeout,
                },
                "perf": timing.summary()
                | {
                    "loop_hz": loop_rate.update(loops, now),
                    "imu_hz": round(bot.stats.imu_rate_hz, 1),
                    "echo_timeouts": bot.stats.echo_timeouts,
                    "uptime_s": round(now - t_start),
                },
                "eye": eye.poll(now) | {"rotate": a.rotate},
            }
        )

    code = 0
    try:
        status.ready(server.url)  # Flydeck now shows the dashboard
        robot["voltage"] = bot.read_voltage()
        last_voltage = time.monotonic()
        timed(STAND, bot.stand)
        bot.poll_imu(IMU_HZ)
        eye.start()
        status.state("running")
        view["phase"] = "ready: hold a button or key to move"
        last_publish = 0.0
        while not stop.is_set():
            now = time.monotonic()
            if a.duration is not None and now - t_start >= a.duration:
                break
            loops += 1

            posture = controls.take_posture()
            if posture == "rest":
                bot.stop_poll_imu()  # a token after a rest re-enables balance: keep quiet
                timed(REST, bot.rest)
                view["phase"] = "resting: press Stand or hold a move"
            elif posture == "stand":
                timed(STAND, bot.stand)
                bot.poll_imu(IMU_HZ)
                view["phase"] = "standing"

            trick = controls.take_trick()
            if trick is not None:  # once per press, then stand; the dead-man never repeats it
                if gait[0] == REST:
                    bot.poll_imu(IMU_HZ)
                view["phase"] = words_for(trick)
                publish(now)
                timed(trick, lambda t=trick: bot.skill(t, timeout=SKILL_TIMEOUT_S))
                timed(STAND, lambda: bot.skill(STAND, timeout=SKILL_TIMEOUT_S))
                view["phase"] = "standing"

            want = controls.gait(now)
            if want is not None and want != gait[0]:
                if gait[0] == REST:
                    bot.poll_imu(IMU_HZ)
                timed(want, lambda w=want: bot.skill(w, timeout=SKILL_TIMEOUT_S))
                view["phase"] = words_for(want)
            elif want is None and gait[0] in MOVING:  # let go, or the dead-man lapsed
                timed(STAND, lambda: bot.skill(STAND, timeout=SKILL_TIMEOUT_S))
                view["phase"] = "standing"

            look = controls.take_look()
            if look is not None:
                bot.set_joint(P.JOINT_HEAD_PAN, look)  # non-blocking, streamed by Bittle

            if gait[0] == STAND and now - last_voltage >= VOLTAGE_EVERY_S:
                robot["voltage"] = bot.read_voltage()
                last_voltage = now

            if now - last_publish >= PUBLISH_S:
                publish(now)
                last_publish = now
            stop.wait(0.02)
    except Exception as e:  # noqa: BLE001 - any error must still rest the robot
        status.failed(f"error: {e}")
        print(f"interface: error: {e!r}; resting the robot", file=sys.stderr)
        code = 1
    finally:
        view["phase"] = "resting"
        try:
            publish(time.monotonic())
        except Exception:  # noqa: BLE001, S110 - the dashboard is a nicety at this point
            pass
        eye.stop()
        bot.close()  # always rests, whatever happened
        server.stop()
        signal.signal(signal.SIGINT, previous[0])
        signal.signal(signal.SIGTERM, previous[1])
    print(f"interface: done, {timing.sent} commands sent, robot resting")
    return code


if __name__ == "__main__":
    sys.exit(main())
