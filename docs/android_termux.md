# Android (Termux) setup

Ursina can run on Android through Termux and Termux:X11. This setup is
experimental and has only been tested on a small number of devices.

Panda3D's available Python wheels require glibc, so this guide runs Python
inside an Ubuntu root filesystem managed by `proot-distro`.

## Install

1. Install Termux and Termux:X11 (for example, from F-Droid or the official
   Termux GitHub releases).

2. In Termux, install the packages and create the Ubuntu environment:

```sh
pkg update && pkg install x11-repo
pkg install termux-x11-nightly proot-distro virglrenderer-android pulseaudio
proot-distro install ubuntu
proot-distro login ubuntu -- bash -c "apt update && apt install -y python3 python3-venv libgl1 libglx-mesa0 libgl1-mesa-dri libopenal1 libpulse0 && python3 -m venv ~/venv && ~/venv/bin/pip install ursina"
```

3. From Termux, start the display and run a game from the folder containing
   `main.py`:

```sh
pulseaudio --start --exit-idle-time=-1 --load="module-sles-sink" --load="module-native-protocol-tcp auth-ip-acl=127.0.0.1 auth-anonymous=1"
termux-x11 :0 &
virgl_test_server_android &
am start --user 0 -n com.termux.x11/com.termux.x11.MainActivity
proot-distro login ubuntu --shared-tmp --bind "$PWD:/app" -- env DISPLAY=:0 GALLIUM_DRIVER=virpipe MESA_GL_VERSION_OVERRIDE=4.3 MESA_GLSL_VERSION_OVERRIDE=430 PULSE_SERVER=127.0.0.1 URSINA_TOUCH=1 bash -c "cd /app && ~/venv/bin/python main.py"
```

## Display orientation

Landscape orientation is recommended for most games because it gives the
game more horizontal space for movement and on-screen controls. Rotate the
device to landscape before opening the Termux:X11 session.

The mobile helpers adapt their button layout to the current window aspect
ratio. They overlay the controls using `camera.ui`; they do not shrink the
game viewport or lower the rendering resolution to make room for buttons.

## Touch controls

Touch input is opt-in. Set `URSINA_TOUCH=1` before starting the game, or set
`mobile.enabled = True` in Python. The controls are ordinary Ursina UI
entities overlaid on the game view; they do not create another window or
change the mouse coordinate properties.

```python
from ursina import *
from ursina import mobile

app = Ursina()

# On-screen keys for games that already use keyboard input.
mobile.virtual_keys(['escape', 'enter', 'space', 'shift', 'w', 'a', 's', 'd'])

# Or a joystick and a hold-to-jump button for simple games.
# mobile.touch_controls()

app.run()
```

Only one pointer is supported by this input path. Apps that need simultaneous
multi-touch controls may require a native touch backend in the future.
