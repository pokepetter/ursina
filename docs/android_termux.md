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

For games that need independent simultaneous fingers, the optional XInput2
backend exposes raw touch contacts. It requires Linux/X11 with XInput 2.2+
and a display server that forwards direct-touch events (for example,
Termux:X11 with Direct touch enabled):

```python
from ursina import *
from ursina import mobile

app = Ursina()
touch = mobile.Multitouch()  # after Ursina() has created its X11 window

def update():
    for event in touch.poll():
        if event.type == 'begin':
            print('finger down', event.id, event.x, event.y)
        elif event.type == 'update':
            print('finger moved', event.id, event.x, event.y)
        elif event.type == 'end':
            print('finger up', event.id)

    # Active contacts, keyed by stable XInput2 contact ID.
    for finger_id, finger in touch.touches.items():
        pass  # use finger.x / finger.y (0..1, origin at top-left)

app.run()
touch.close()
```

Call `poll()` once per frame. Each returned event has `type` (`begin`,
`update`, or `end`), `id`, normalized `x`/`y` coordinates, and raw
`pixel_x`/`pixel_y` coordinates. Ended contacts are removed from
`touches`. Close the backend when the game exits; it also supports
`with mobile.Multitouch() as touch:`.

### Example: move, look, and jump with separate fingers

The example below assigns each finger a role when it first touches the screen:

- Bottom-left: move relative to the initial touch position.
- Bottom-right: hold jump.
- The remaining area: look around.

A finger keeps its original role until it is released, so movement, looking,
and jumping can happen at the same time.

```python
from math import sin, cos, radians

from ursina import *
from ursina import mobile

app = Ursina()
player = Entity(position=(0, 0, 0))
camera.position = player.position + Vec3(0, 2, -6)

touch = mobile.Multitouch()
fingers = {}
yaw = 0
pitch = 15


def update():
    global yaw, pitch

    for event in touch.poll():
        if event.type == 'begin':
            # Coordinates are normalized: (0, 0) is the top-left.
            if event.x < 0.45 and event.y > 0.45:
                role = 'move'
            elif event.x > 0.78 and event.y > 0.70:
                role = 'jump'
            else:
                role = 'look'

            fingers[event.id] = {
                'role': role,
                'start': (event.x, event.y),
                'last': (event.x, event.y),
            }

        elif event.type == 'update' and event.id in fingers:
            finger = fingers[event.id]
            if finger['role'] == 'look':
                last_x, last_y = finger['last']
                yaw += (event.x - last_x) * 180
                pitch = clamp(pitch - (event.y - last_y) * 180, -80, 80)
            finger['last'] = (event.x, event.y)

        elif event.type == 'end':
            fingers.pop(event.id, None)

    # Read the movement finger, if one is active.
    move_x = move_y = 0
    for finger in fingers.values():
        if finger['role'] == 'move':
            start_x, start_y = finger['start']
            current_x, current_y = finger['last']
            move_x = clamp((current_x - start_x) * 3, -1, 1)
            move_y = clamp((start_y - current_y) * 3, -1, 1)
            break

    # Move relative to the camera's horizontal direction.
    angle = radians(yaw)
    forward = Vec3(sin(angle), 0, cos(angle))
    right = Vec3(cos(angle), 0, -sin(angle))
    direction = forward * move_y + right * move_x
    if direction.length() > 1:
        direction = direction.normalized()
    player.position += direction * 5 * time.dt

    camera.position = player.position + Vec3(0, 2, -6)
    camera.rotation = (pitch, yaw, 0)

    # Keep jump active for as long as a jump finger is held.
    jumping = any(f['role'] == 'jump' for f in fingers.values())
    if jumping:
        # Replace this with your game's own jump/physics logic.
        pass


app.run()
touch.close()
```

The example leaves jump physics to the game. It demonstrates independent
finger tracking and input roles; add your own landing and jump-state logic.
Always close the backend when the game exits (or use a try/finally block
around your game loop).

This is a low-level input API: it does not impose joystick, camera, or button
roles, so a game can assign different fingers to different controls. It is
specific to X11 and is not a universal Android touch backend.


## Automatic source preparation

For projects that already use Ursina keyboard input, the optional helper can
add on-screen keys based on keys it finds in the project and replace
`mouse.velocity` with the touch-aware helper. Run it once from a small setup
script or Python console, then restart the game:

```python
from ursina import mobile

report = mobile.auto_port('.', entry='main.py', dry_run=True)
print(report)  # inspect the proposed changes first

report = mobile.auto_port('.', entry='main.py')
print(report)
```

To also add the WASD joystick and jump button:

```python
mobile.auto_port('.', entry='main.py', touch_controls=True)
```

Original files are copied to `.port_backup/` before they are changed.
The helper only makes a limited set of source edits; it does not convert
Windows-only APIs, guarantee Android compatibility, or replace testing on
the target device. Review the report and generated diff, and keep a copy of
the project before running it.
