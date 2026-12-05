# Fly MVP: looming escape on camera

The fly's escape circuit (LC4, LPLC2, the giant fiber and its interneurons, cut from FlyWire)
watches a yellow card through the robot's camera. When the card rushes at the robot's face the
circuit should fire; when the card stops short or moves away it should not. The same frames go
to rewired and random copies of the circuit and to two simple baselines, so every number has
its controls next to it. One brain drives the robot: in escape mode it walks back.

This is the team's starting point, built to meet the three rules end to end (fly wiring with
controls, a baseline with numbers, a robot). The application on top is still open.

```sh
uv run fly-mvp --mock --open                       # simulator: drawn trials, scored on their own
uv run fly-mvp --bench 20                          # no robot: 20 drawn trials of each kind, the table
uv run fly-mvp --port COM5 --camera-port COM7 --open                         # robot watches, legs still
uv run fly-mvp --port COM5 --camera-port COM7 --mode escape --i-have-space --open
```

Or start it from Flydeck: the card is "Fly MVP". Dashboard: http://127.0.0.1:8804/
(`--http-port`). Mac ports look like `/dev/cu.usbmodem1101`. If your `uv` is older than the
lock file's, add `--frozen` after `uv run` so it does not rewrite `uv.lock`.

## What happens on each frame

1. The camera (Grove Vision AI V2, its own USB-C cable to the laptop, about 11 frames a
   second) sends a 240 x 240 picture.
2. dog-follow's yellow detector finds the biggest yellow patch.
3. One mapping, the same for every brain: **proximity left** = the share of the left half of
   the picture the card covers, **proximity right** = the same for the right half (x
   `--gain`, capped at 1). An approaching card covers more and more: a looming signal.
4. Every brain steps on those two numbers, on the same tick:

| Brain | What it is | Fitted on |
|---|---|---|
| connectome | the kit's escape circuit, FlyWire v783 wiring | the kit's 11 settings, unchanged |
| rewired x5 | same neurons and connection counts, partners shuffled (seeds 0-4) | same 11 settings |
| random x3 | same size, density and signs, no fly structure (seeds 0-2) | same 11 settings |
| looming rate | escape when proximity rises faster than a threshold | the kit's threshold |
| closeness | escape when proximity passes a threshold | the kit's threshold |

5. The driving brain's escape walks the robot back (`bk`) for `--back-s` seconds, then it
   stands. In watch mode nothing moves.

## Trials

The three trial kinds of Neuraffica's Flit page:

- **Rush**: the card comes all the way to the face. An escape before contact is a catch;
  warning = how long before contact.
- **Stop short**: the card stops a hand's width away. An escape is a false alarm.
- **Move away**: the card starts close and pulls back. An escape is a false alarm.

In the simulator the drawn card runs these by itself (each trial starts with the card still
for 1 s so every brain settles; escapes in that second do not count). On the robot, press
**Rush**, **Stop short** or **Move away** on the page, then move the card within the
countdown (`--trial-s`, 4 s). Contact on the robot = the first frame where the card fills 60%
of the picture width. Every finished trial is one line in `fly-mvp-results/trials-*.jsonl`
(all brains' outcomes), so the video's numbers can be checked against the log.

## First numbers (drawn trials, not the robot)

`uv run fly-mvp --bench 20`, Windows 11, 2026-12-05: 20 trials of each kind, card 20 cm,
speeds 40-150 cm/s, sideways offsets up to 15 cm, gain 1, seed 1. Nothing tuned on these
trials. Saved as `fly-mvp-results/bench-*.json`.

| Brain | Rush caught | Warning (median) | False alarm: stop short | False alarm: move away | Side right |
|---|---|---|---|---|---|
| connectome | 6/20 | 159 ms | 0/20 | 0/20 | 3/3 |
| rewired x5 | 5/20 (4-5) | 55 ms | 0/20 | 0/20 | 0/15 |
| random x3 | 0/20 | - | 0/20 | 0/20 | - |
| looming rate | 1/20 | 0 ms | 0/20 | 0/20 | 1/1 |
| closeness | 20/20 | 298 ms | 7/20 | 0/20 | 15/15 |

What this says, plainly:

- **Random copies never fire.** Rewired copies fire about as often as the real wiring (5 vs
  6 of 20), so on this input *firing at all* does not need the fly's wiring.
- **Side:** the real wiring named the card's side 3 of 3 times, the rewired copies 0 of 15.
  3 is far too few to claim anything. Run more trials before saying it.
- **The circuit misses most rushes.** It fires only when the card fills most of each half,
  about when the closeness baseline does. At 11 frames a second the last fast approach is
  one or two frames, so the rate signal the circuit uses is weak.
- **Baselines are not tuned for the camera.** Both use the kit's IR-sensor thresholds. The
  looming-rate threshold (3.8 per second) is almost never reached on camera input. A fair
  comparison fits each brain's settings on one set of trials and scores on another.

So this MVP does **not** show the fly beating a baseline. It is the measuring rig, with the
controls built in.

## Not checked yet

- Not run on a real robot or with the real camera. The drawn card is a clean yellow square;
  real paper, light and a moving hand are not.
- In escape mode the camera cable moves with the robot: leave slack.
- A lost echo delays the next command, stand included, by up to 2 s.

## Next steps, best first

1. Real trials on the robot in watch mode: 10 rush, 10 stop short, 10 move away. Compare
   with the drawn numbers.
2. Fit, then test: one camera gain shared by all brains, plus each baseline's one threshold,
   on trials at 40-90 cm/s; score on 90-150 cm/s and other card sizes (Flit's held-out test).
3. Silence cell groups (LC4 only, LPLC2 only) and see which side and timing numbers change.

## Files

| File | What it is |
|---|---|
| `src/fly_mvp/brains.py` | the camera mapping and the brains |
| `src/fly_mvp/trials.py` | drawn trials, the simulator's camera, scoring and the table |
| `src/fly_mvp/bench.py` | the offline bench |
| `src/fly_mvp/cli.py` | flags, the robot, the main loop, always rest at the end |
| `src/fly_mvp/flydeck.py` | the Flydeck card |
| `src/fly_mvp/static/index.html` | the page: Eye, Brains, Trials, Robot |
| `tests/test_fly_mvp.py` | logic tests and a run on the simulator |
