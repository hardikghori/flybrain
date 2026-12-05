"""How fly-mvp appears in Flydeck: a card, a settings form, and how to start it."""

from flybrain_demo_api import DemoSpec, Option

from .brains import DRIVERS

SPEC = DemoSpec(
    id="fly-mvp",
    title="Fly MVP: looming escape on camera",
    summary=(
        "The fly's escape circuit watches a yellow card through the camera, scored against "
        "rewired and random copies and two simple baselines."
    ),
    module="fly_mvp.cli",  # Flydeck runs: python -m fly_mvp.cli --mock|--port|--ble ...
    needs=(
        "Bittle X (any link)",
        "its Grove Vision AI V2 camera on its own USB-C cable to the laptop",
        "a yellow card (a sheet of yellow paper works)",
    ),
    moves_robot=True,
    supports_mock=True,
    options=(
        Option(
            "mode",
            "choice",
            "watch",
            choices=("watch", "escape"),
            label="Mode",
            help="watch: score only, legs still; escape: the driving brain walks the robot back",
        ),
        Option(
            "driver",
            "choice",
            "connectome",
            choices=tuple(DRIVERS),
            label="Driving brain",
            help="the brain whose escapes move the robot; all brains are scored either way",
        ),
        Option(
            "camera_port",
            "str",
            "",
            label="Camera port",
            help="e.g. COM7 or /dev/cu.usbmodem...; empty: find it",
        ),
        Option(
            "rotate",
            "choice",
            "0",
            choices=("0", "90", "180", "270"),
            label="Turn the picture (deg)",
            help="the camera sits sideways in some robots' mouths",
        ),
        Option(
            "gain",
            "float",
            1.0,
            minimum=0.5,
            maximum=4.0,
            label="Camera gain",
            help="proximity = gain x share of each half-picture the card covers",
        ),
    ),
    guide="README.md",
    legs_move=lambda options: options.get("mode") == "escape",
    http_port=8804,
)
