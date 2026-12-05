"""The Eye section: what the robot's camera sees.

The camera is the Grove Vision AI V2 in the robot's mouth, plugged into the laptop by its own
USB-C cable (the robot's camera socket passes only the face model's boxes, not images). It
sends a 240 x 240 JPEG per frame, about 11 a second (measured by dog-follow on 2026-12-01).
In the simulator the frames are drawn by dog-follow's world and move with the gait we send.
The camera code is dog-follow's and fly-pursuit's, reused unchanged.

Finding the camera opens each candidate port, and opening a port restarts the device behind
it, so that probe runs in a background thread and skips the robot's own port.
"""

from __future__ import annotations

import base64
import threading
from collections.abc import Callable, Iterable
from typing import Any

from .controls import CounterRate

NOT_FOUND = (
    "camera not found: plug its USB-C cable into the laptop, "
    "or give its port with --camera-port (e.g. COM7 or /dev/cu.usbmodem...)"
)


class Eye:
    """Starts a camera in the background and hands the newest frame to the dashboard."""

    def __init__(self, source: str, make_camera: Callable[[], Any] | None):
        self.source = source
        self._make = make_camera
        self.camera: Any = None
        self.state = "off" if make_camera is None else "starting"
        self.error: str | None = None
        self._seen_t = 0.0
        self._fps = CounterRate()
        self._stop = threading.Event()

    def start(self) -> None:
        if self._make is not None:
            threading.Thread(target=self._open, name="eye", daemon=True).start()

    def _open(self) -> None:
        try:
            camera = self._make()
            if camera is None:
                self.state, self.error = "missing", NOT_FOUND
                return
            camera.start()
            self.camera, self.source, self.state = camera, camera.port, "on"
            if self._stop.is_set():  # stopped while the camera was starting
                camera.stop()
        except Exception as e:  # noqa: BLE001 - a camera problem must not stop the robot
            self.state, self.error = "error", f"camera: {e}"

    def stop(self) -> None:
        self._stop.set()
        if self.camera is not None:
            self.camera.stop()

    def poll(self, now: float) -> dict[str, Any]:
        """The Eye part of a dashboard frame. ``jpeg`` (base64) is there only for a new frame."""
        out: dict[str, Any] = {
            "source": self.source,
            "state": self.state,
            "error": self.error,
            "fps": None,
            "age_ms": None,
            "bytes": None,
        }
        camera = self.camera
        if camera is None:
            return out
        if camera.error:
            out["state"], out["error"] = "error", camera.error
        jpeg, t = camera.reader.latest()
        out["fps"] = self._fps.update(camera.reader.frames, now)
        if jpeg is None:
            return out
        out["age_ms"] = round((now - t) * 1000)
        out["bytes"] = len(jpeg)
        if t != self._seen_t:
            self._seen_t = t
            out["jpeg"] = base64.b64encode(jpeg).decode("ascii")
        return out


def open_eye(
    camera: str,
    camera_port: str,
    mock: bool,
    gait: Callable[[], str],
    skip_ports: Iterable[str | None] = (),
) -> Eye:
    """``camera`` "off": no eye. In the simulator: the drawn camera. Otherwise the USB camera
    on ``camera_port``, or the first port that answers as the camera."""
    if camera == "off":
        return Eye("off", None)
    if mock:

        def make_sim():
            from dog_follow.sim import SimCamera, SimWorld

            return SimCamera(SimWorld(seed=0), gait)

        return Eye("simulator", make_sim)
    skipped = [p for p in skip_ports if p]

    def make_usb():
        from dog_follow.camera import CMD_SAMPLE, Camera, FrameReader
        from fly_pursuit import usbcam

        port = camera_port or usbcam.find_camera_port(skip=skipped)
        return None if port is None else Camera(port, FrameReader(), CMD_SAMPLE)

    return Eye(camera_port or "looking for the camera", make_usb)
