# Interface

Drive a Bittle X by hand, see what its camera sees, and read how fast the link answers. One
page, three sections: **Movement**, **Eye** and **Performance**. Use it to try a gait before a
model drives it, to aim the camera, or to measure the link before you trust a latency number.

```sh
uv run interface --mock --open                                   # simulator, no hardware
uv run interface --port COM5 --i-have-space --open               # USB on Windows
uv run interface --port /dev/cu.usbmodem1101 --i-have-space --open   # USB on a Mac
uv run interface --ble --i-have-space --open                     # Bluetooth
uv run interface --port COM5 --camera-port COM7 --i-have-space --open    # with the camera
```

Or start it from Flydeck: the card is "Interface". Dashboard: http://127.0.0.1:8803/
(`--http-port`).

## Movement

Hold a button or key and the robot walks. Let go and it stands.

| Button | Key | What the robot runs |
|---|---|---|
| Forward | W or ↑ | `wkF` |
| Back | S or ↓ | `bk` |
| Turn left, turn right | A, D or ←, → | `vtL`, `vtR` (stepping in place) |
| Curve left, curve right | Q, E | `wkL`, `wkR` |
| Stand | Space | `up` |
| Rest | R | `rest` |
| Jump | X | `jmp` once per press, then `up` (never repeated; locked without `--i-have-space`) |
| Look left, ahead, right | J, K, L | head pan +45, 0, -45 deg (the camera turns with it) |

**Dead-man.** While a button or key is held, the page repeats the move every 0.3 s. When no
repeat has arrived for `--hold-timeout` seconds (default 1.0), because the key was released,
the tab was closed or hidden, or the laptop went to sleep, the program sends stand. Releasing
sends stand at once.

**Leg lock.** On a real robot the move buttons work only with `--i-have-space`; Flydeck asks
you to confirm the robot has space on every start. Without it the move buttons are locked
and the head buttons still work. Stop (or Ctrl-C) always lays the robot down.

## Eye

The camera is the Grove Vision AI V2 in the robot's mouth, plugged into the laptop by **its
own USB-C cable**: the robot's camera socket passes only the face model's boxes, not images.
Without `--camera-port` the program looks for it on the CH343 serial ports, skipping the
robot's own port (opening a port restarts the device behind it), in the background so the
rest of the page works meanwhile.

The section shows the newest frame (240 x 240 JPEG), the frame rate, the age of the newest
frame and its size. **Turn 90°** (or `--rotate 90`) turns the picture: the camera sits
sideways in some robots' mouths. In the simulator the frames are dog-follow's drawn world,
which moves with the gait you send. `--camera off` hides the Eye. The camera code is
dog-follow's and fly-pursuit's, reused unchanged.

## Performance

| Number | What it measures |
|---|---|
| Command round trip | each command, from the laptop's write to the robot's echo: last, median, 95th percentile of the last 50 |
| Page to laptop | a button press reaching this program and its reply, measured in the browser, median of the last 20 |
| Commands | sent by the interface, and how many got no echo; link echo timeouts include IMU polls and head moves |
| Control loop | turns of the main loop per second |
| IMU readings | IMU lines received per second (asked for 5 a second) |
| Camera | frames per second, and how old the newest frame is |

## Checked, and not

- **Simulator, Windows 11, 2026-12-05:** `uv run pytest demos/interface` passes (10 tests). In
  the browser, holding W walks (`wkF`) and releasing stands; the Eye shows about 9-10 frames a
  second from the drawn camera. The simulator's round trips (about 3 ms) are not robot numbers.
- **Not yet run on a real robot or with the real camera.**
- The head pan sign (+ = look left) is the protocol module's unverified guess.
- A lost echo delays the next command, stand included, by up to 2 s (`SKILL_TIMEOUT_S`).
- The simulator's camera world does not model walking back: with `bk` the picture stays still.

## Files

| File | What it is |
|---|---|
| `src/interface/cli.py` | flags, connect, the main loop, always rest at the end |
| `src/interface/controls.py` | the move table, the dead-man rule, the timing numbers (no robot needed) |
| `src/interface/eye.py` | finds and starts the camera, hands the newest frame to the page |
| `src/interface/flydeck.py` | the Flydeck card and its settings |
| `src/interface/static/index.html` | the page: Eye, Movement, Performance |
| `tests/test_interface.py` | logic tests, and an end-to-end run on the simulator |
