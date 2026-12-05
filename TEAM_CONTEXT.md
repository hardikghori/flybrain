# Fly Brain & Tiny Machines: team context

Everything we know so far, in one file. Saturday 2026-12-05, Berkeley Gateway Accelerator.
Hacking 11:00 to 16:00. **Video due 16:00.** Finalists pitch 17:00. Winners 18:30.

Our code: **https://github.com/hardikghori/flybrain**, branch **`team-demos`** (a fork of
github.com/Neuraffica/flybrain). Status: **application not decided yet.** An MVP that runs
all three rules end to end is on that branch, so we can run something now and swap the
application later.

---

## 1. How we get judged

The three rules (from the slides and the opening talk):

1. **The brain has to matter.** Build on real fly wiring, then run *the exact same model* on
   shuffled and random copies of that wiring. If the fly wiring does real work, it beats its
   scrambled copies. "Inspired by the fly" is not enough.
2. **Beat a baseline, with numbers.** A simple non-fly way to do the same task, scored the
   same way.
3. **Run it on a device.** The Bittle robot or our own hardware, not only a laptop. Their
   Flydeck page says driving the robot through the robot connection counts. Running on the
   robot's own chip is stronger.

**Submission:** a YouTube video (unlisted is fine) that shows all three: what the fly wiring
does in our model plus the shuffled or random copy we compared it with; our number and the
baseline's number on the same task; it running on the robot. Check that the link plays in a
private window. Paste it in the form, one response per team. Optional: a pull request to
Neuraffica/flybrain with our demo folder; its number goes in the form.

**Ground rules slide:** simulator before the real robot; make sure the robot has room before
it walks; ask before flashing firmware (a bad flash can stop the robot from starting); close
the Petoi phone app (the robot takes one connection at a time); check every number in the
video against our own logs; ask "how could this result be wrong?".

## 2. Who is in the room

- **Neuraffica** (host): San Francisco, in stealth, "AI from living neurons": they grow
  neurons on a chip, read how they compute, use it to make AI cheaper to run. CEO and
  co-founder **Marta Gajowa**, about 15 years as a neuroscientist, left UC Berkeley. Her
  papers stimulate chosen neurons with light to map which neuron drives which.
- **Petoi** lends about 24 Bittle X robots (some on loan, handle with care). **Kai Mai, COO,
  on site in the afternoon.**
- **Seeed Studio** brings 20 XIAO ESP32S3 Sense boards and an engineer.
- **Frontier Research Club**: weekly talks with live critique; claims must hold up.
- **Pillsbury**: startup law firm, sponsor.
- Judges: deep-tech and investor people.

## 3. What they value (read from their own material)

- Their kit READMEs publish losses openly: "on this task the fly's wiring does not beat simple
  engineering". Their demo plan says: "A measured null result satisfies the rules better than
  a claim."
- Their **Flit** page (neuraffica.com/flit, a fly that decides "jump or stay" when a ball comes
  at it) shows the format they like:
  - a three-part label: **Measured:** fly wiring. **Our guesses:** how inputs feed the cells
    and how cells fire. **Trained:** the small program that makes the call;
  - real wiring against **many** shuffled wirings: median and range, not one shuffle;
  - testing on **sizes and speeds never used for tuning**;
  - **silencing cell groups** to see what each does;
  - one run shown, labelled "picked because the two differ".
- Flit's ball does three things: hits, **stops short** (a jump here is a false alarm), or
  moves away. Use the same three trial kinds.

## 4. Fly brain basics (words we will say in the pitch)

| Term | Plain meaning |
|---|---|
| Connectome | the wiring map: every neuron, who connects to whom, how many synapses. FlyWire: 139,255 neurons, 3.7 M connections |
| Sign | acetylcholine excites (+), GABA and glutamate inhibit (-). Weight = sign x synapse count |
| Circuit pack | the kit's small signed sparse matrix for one circuit, cut from FlyWire |
| Rate model | each neuron holds one activity number; each step: activity = squash(sum of inputs x weights) |
| Rewired control | same neurons, same number of connections each, partners shuffled ("degree-preserving") |
| Random control | same size, density and sign ratio, no fly structure |
| Silencing (ablation) | switch off one cell type and see what breaks |
| LPLC2, LC4 | looming detectors: LPLC2 = size of an approaching object, LC4 = how fast it grows |
| Giant fiber (DNp01) | the escape command neuron |
| LC10a to DNa02 | small-object pursuit pathway (steering) |
| EPG ring | the compass (heading) in the central complex |

## 5. The starter kit (github.com/Neuraffica/flybrain)

| Part | What it does |
|---|---|
| `packages/flybrain-data` | downloads FlyWire, builds circuit packs plus rewired and random copies. Packs shipped: `escape`, `pursuit`, `central_complex` only |
| `packages/flybrain-models` | the models (escape, pursuit, compass), baselines, benchmarks |
| `packages/flybrain-edge` | robot link (USB, Bluetooth, simulator), export to C for the robot's chip |
| `demos/` | fly-escape, fly-escape-onboard, fly-compass, fly-pursuit, dog-follow, hello-robot (template) |
| `apps/flydeck` | finds the robot and starts demos (Mac app; elsewhere `uv run flydeck` in the browser) |

**Not built in the kit:** XIAO camera firmware, simulator package, tutorials, model zoo, and
code for mushroom body, T4/T5 motion and gait (only described in the docs).

**Their own numbers** (fitted settings kept fixed for the controls):

| Circuit | Shuffled wiring | Against simple engineering |
|---|---|---|
| Escape (IR sensor) | left side never fires; random never fires | a simple "IR rising fast" threshold is as good or better (1.2 vs 1.9 false alarms/min, 62 vs 78 ms) |
| Compass | heading held 60 s in the dark: 5% (fly 58%, random 0%) | a complementary filter wins every accuracy number; the ring cannot follow turns |
| Pursuit | error 53 deg (fly 14.3) | proportional controller 13.8 deg: about a tie |

Lesson: shuffling breaks the circuits, so the wiring matters, but fly circuits rarely beat
simple engineering on accuracy. Report ties honestly.

## 6. Hardware facts

- **Bittle X (+arm):** BiBoard (classic ESP32), 8 leg servos + head pan + arm, IMU, 7.4 V
  1000 mAh battery, about 1 hour. USB serial 115200, Bluetooth (BLE), one client at a time.
  Shows up as `BittleXX_BLE` or `BittleXX_SSP`. Commands are short text skills: `kwkF` walk,
  `kbk` back, `kvtL`/`kvtR` turn in place, `kup` stand, `d` rest.
- **Camera in the mouth:** Grove Vision AI V2. For images the laptop needs **its own USB-C
  cable** to the camera (the robot's camera socket only passes face boxes). About 11-12
  frames a second, 240 x 240 JPEG. Colours are pale; it sits sideways in some robots
  (turn 90 deg).
- **IR proximity sensor:** socket marked 39/36 on the head. Daylight from a window blinds it.
- **XIAO ESP32S3 Sense:** camera board with WiFi/BLE; no firmware for it in the kit yet.
- About one time in five the robot plays its hello move first and answers 3 s late. Wait.

## 7. Setup (each laptop)

```
git clone https://github.com/hardikghori/flybrain.git
cd flybrain
git checkout team-demos
uv sync
uv run fly-mvp --mock --open           # our MVP in the simulator
uv run interface --mock --open         # drive by hand, see the camera, read timing
```

Our branch adds two demos to the kit (`demos/interface`, `demos/fly-mvp`). If your `uv` is older
than the lock file's, plain `uv run` rewrites `uv.lock`: use `uv run --frozen ...` or update
with `uv self update`. Windows works for USB and the simulator (tested); the kit was built
on a Mac. Robot on USB shows as `COM5`-style ports on Windows, `/dev/cu.usbmodem...` on a Mac.

## 8. What we built

### `interface`: drive by hand, see the camera, read timing

```
uv run --frozen interface --mock --open
uv run --frozen interface --port COM5 --camera-port COM7 --i-have-space --open
```

- **Movement:** hold W/A/S/D or arrows (Q/E curve) to walk; let go and it stands. Space
  stand, R rest, J/K/L head look. Safety stop: the page repeats the move every 0.3 s; with no
  repeat for 1 s the robot stands. Legs locked on a real robot without `--i-have-space`.
- **Eye:** live camera picture, frame rate, frame age, turn 90 deg button.
- **Performance:** command round trip (laptop write to robot echo), page to laptop time,
  commands without echo, loop rate, IMU rate, camera rate.
- Tested: simulator on Windows, 10 tests pass, browser check done. **Not yet on a real robot.**

### `fly-mvp`: the MVP that runs all three rules

Tested: simulator on Windows, 10 tests pass, page checked in a browser, bench numbers in
section 10. **Not yet on a real robot.** Details: `demos/fly-mvp/README.md`.

## 9. Application candidates (decide as a team)

| # | Idea | Fly circuits | Input | Kit support | Risk |
|---|---|---|---|---|---|
| A | **Chase or flee**: follow a small yellow target, back away when it rushes in | pursuit + escape | camera | both models exist; glue code | medium: two circuits to tune |
| B | **Camera escape** (the MVP): the dog backs away from a looming object seen by the camera | escape | camera | model exists; camera input is new (kit uses IR) | low |
| C | Dog-follow measured on the real robot (kit's README lists what is unmeasured) | pursuit | camera | demo exists | low novelty |
| D | Compass hold (head keeps pointing one way) | central complex | IMU | demo exists | known result, duplicate |
| E | New circuit the kit only describes: mushroom body one-shot learning, or T4/T5 motion | new pack | camera | none | high in 3 hours |

**Already done by others** (do not pitch as new): IR swatter dodge (kit demo and starter
project #1), dog-follow (kit demo), camera alerts from LC4/LPLC2 (github eyefly).

## 10. The MVP (`demos/fly-mvp`)

What it does: camera frame, then a yellow patch's width and side, then the kit's escape
circuit (LC4, LPLC2 to the giant fiber), then the dog backs away. Every brain runs on the
**same frames** at once: the connectome, 5 rewired copies, 3 random copies, and two baselines
(a looming-rate threshold and a closeness threshold). One brain drives the dog; the others
are scored silently. Buttons label trials (rush, stop short, move away); a scoreboard and a
results file fill in for the video.

```
uv run --frozen fly-mvp --mock --open                    # simulator: a drawn card rushes at the camera
uv run --frozen fly-mvp --bench 20                       # no robot: 20 trials per kind, table in the terminal
uv run --frozen fly-mvp --port COM5 --camera-port COM7 --open                  # robot watches only
uv run --frozen fly-mvp --port COM5 --camera-port COM7 --mode escape --i-have-space --open
```

**First numbers** (drawn trials, not the robot; `fly-mvp --bench 20`, card 20 cm, speeds
40-150 cm/s, nothing tuned on these trials, 2026-12-05):

| Brain | Rush caught | Warning (median) | False alarm: stop short | False alarm: move away | Side right |
|---|---|---|---|---|---|
| connectome | 6/20 | 159 ms | 0/20 | 0/20 | 3/3 |
| rewired x5 | 5/20 (4-5) | 55 ms | 0/20 | 0/20 | 0/15 |
| random x3 | 0/20 | - | 0/20 | 0/20 | - |
| looming rate | 1/20 | 0 ms | 0/20 | 0/20 | 1/1 |
| closeness | 20/20 | 298 ms | 7/20 | 0/20 | 15/15 |

Plain reading:
- Random copies never fire. Rewired copies fire about as often as the real wiring, so firing
  at all does not need the fly's wiring on this input.
- The real wiring named the side 3 of 3, rewired 0 of 15. Too few to claim. Needs more trials.
- The circuit misses most rushes: at 11 frames a second the final approach is 1 or 2 frames.
- Both baselines use the kit's IR thresholds, not tuned for the camera. Fair next step: fit
  every brain's settings on slow trials, score on fast ones and other card sizes.
- So the MVP does **not** yet show the fly beating a baseline. It is the measuring rig with
  the controls built in. Whatever application we pick plugs into it.

Labels for the video footer:

```
Measured: escape circuit (LC4, LPLC2, giant fiber, interneurons), FlyWire v783 (CC BY 4.0).
Our guesses: yellow patch width and side stand in for the looming object; how cells fire.
Fitted: the kit's 11 settings, unchanged. One camera mapping, the same for every brain.
```

## 11. Plan to 16:00

| Time | Goal |
|---|---|
| now | decide the application (A or B is the safe pair) |
| +30 min | MVP running on the real robot with the camera, watch mode |
| +60 min | robot backs away on a rush (escape mode); first trials logged |
| 14:45 | trials done: 10 rush, 10 stop short, 10 move away; table from the results file |
| 15:15 | video recorded (backup video as soon as one clean run works) |
| 15:40 | uploaded, checked in a private window |
| 15:50 | form submitted |

**Roles:** robot and camera (1), code (1), trials and numbers (1), video and pitch (1).

**Video, 90 s:** dog watching; rush, dog backs away; same rush with a rewired brain driving,
dog does not; scoreboard: connectome vs rewired median (range) vs random vs baseline; the
three-part label.

## 12. Open questions

- Which application (section 9)?
- Do we flash the robot's chip (stronger "on device"), or drive over the robot connection?
  Flashing needs the organizers' OK.
- Is the camera on our robot turned 90 deg? (Check in `interface`, Eye section.)
- Who records the video, and on whose phone?
