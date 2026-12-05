"""How interface appears in Flydeck: a card, a settings form, and how to start it."""

from flybrain_demo_api import DemoSpec, Option

SPEC = DemoSpec(
    id="interface",
    title="Interface",
    summary="Drive the robot by hand, see what its camera sees, and read its timing.",
    module="interface.cli",  # Flydeck runs: python -m interface.cli --mock|--port|--ble ...
    needs=(
        "Bittle X (any link)",
        "optional: its Grove Vision AI V2 camera on its own USB-C cable to the laptop",
    ),
    moves_robot=True,
    supports_mock=True,
    options=(
        Option(
            "camera",
            "choice",
            "auto",
            choices=("auto", "off"),
            label="Camera",
            help="auto: find the camera on USB (the simulator draws one); off: no Eye",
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
            help="the camera sits sideways in some robots' mouths; also a button on the page",
        ),
        Option(
            "hold_timeout",
            "float",
            1.0,
            minimum=0.3,
            maximum=3.0,
            label="Stand after (s)",
            help="dead-man: the robot stands this long after the last held key or button",
        ),
    ),
    guide="README.md",
    legs_move=lambda options: True,  # every move button walks: always ask "has space?"
    http_port=8803,
)
