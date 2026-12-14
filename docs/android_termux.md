# Android (Termux)

Ursina on Android is experimental. The launcher uses Termux, Ubuntu via
`proot-distro`, and Termux:X11 to provide the Linux environment required by
Panda3D.

## Requirements

1. Install **Termux** (preferably from F-Droid or the official Termux releases).
2. Install the **Termux:X11 APK** separately and open it at least once.
3. Put `ursina_mobile.py` and `ursina_mobile_port.py` in the project directory beside `main.py`. The second file is the standalone source-port helper; newer Ursina package releases may include it automatically.

## First launch

In Termux, change to the project directory and run:

```sh
python ursina_mobile.py auto main.py
```

The `auto` command prepares the Termux/Ubuntu environment, installs the
runtime dependencies, prepares the project (including video assets), and
starts the game. The initial setup needs an internet connection and can take
some time. Keep Termux:X11 installed; the launcher cannot install its APK.

For an already configured environment, the launcher can be run again from
the project directory with the same command.

## Touch input

The launcher uses `ursina/mobile_port.py` when available, or the standalone
`ursina_mobile_port.py` beside the launcher. It uses `ursina/mobile.py` as the
single implementation of in-game touch controls.
For games using ordinary Ursina keyboard input, it can add on-screen keys.
The optional joystick/jump controls are available through the port command:

```sh
python ursina_mobile.py port --touch
```

The source helper is conservative and does not make every desktop game
Android-compatible. Review the changes and test the game on the device.
Original files are backed up in `.port_backup/`.

For manual control from game code:

```python
from ursina import *
from ursina import mobile

app = Ursina()
mobile.virtual_keys(['escape', 'space', 'w', 'a', 's', 'd'])
# Or: mobile.touch_controls()
app.run()
```

## Multitouch

For independent simultaneous fingers, use `mobile.Multitouch()` after
`Ursina()` has created its X11 window. It requires XInput 2.2+ and
Termux:X11 with **Direct touch** enabled. Call `poll()` once per frame and
close the backend when the game exits. This is a low-level X11 API, not a
universal Android touch backend.

## What the mobile modules do

- `ursina_mobile.py` — standalone Android launcher, environment setup, and video/runtime compatibility helpers. It delegates touch UI and source porting to the package modules.
- `ursina/mobile.py` — in-game touch controls and XInput2 multitouch.
- `ursina/mobile_port.py` — package entry point for conservative source preparation.
- `ursina_mobile_port.py` — standalone implementation used when the installed
  Ursina package does not yet include the mobile port helper; it is not an
  Android environment installer.

Landscape orientation is recommended. The mobile helpers overlay controls on
the game view; they do not reduce the rendering resolution to make room.
