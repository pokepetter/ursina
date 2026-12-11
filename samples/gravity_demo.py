"""
PhysicsEntity gravity demo.

Two examples in one scene:

1) Left: four cubes with different gravity. They fall, land on the physics
   ground, wait until all falling cubes have landed, then all reset together
   (round-based loop). Each uses the reserved 'gravity' argument.

2) Right: one cube whose mass and gravity you can change at runtime.

Controls:
    Up / Down       - change gravity of the right cube
    Right / Left    - change mass of the right cube
    F               - push the right cube (shows mass / inertia)
    Space           - reset the right cube to the top
    R               - reset all cubes
"""

import os
import sys

# Use the local ursina package (the one that contains physics.py), even when
# this file is run from a different folder or from an installed copy.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from ursina import *

app = Ursina()

# physics.py creates a global PhysicsHandler at import time, so import it after
# the Ursina app has been created.
from ursina.physics import PhysicsEntity, PlaneCollider

# ---------------------------------------------------------------------------
# Scene
# ---------------------------------------------------------------------------
Sky()
window.color = color.rgb(25, 25, 35)

# The ground must be a PhysicsEntity (mass=0 = static), otherwise it is not
# part of the Bullet world and the cubes would fall straight through it.
# Use an infinite Bullet plane: non-uniform scaled box colliders are not
# supported by Bullet, so a plane is the reliable ground.
ground = PhysicsEntity(
    model='plane',
    scale=40,
    color=color.dark_gray,
    position=(0, 0, 0),
    mass=0,
    collider=PlaneCollider(),
)

camera.position = (0, 6, -20)
camera.rotation_x = 15
camera.fov = 80

START_Y = 8.0

# ---------------------------------------------------------------------------
# Example 1: four cubes, each with its own gravity
# (color, gravity, x, label)
# ---------------------------------------------------------------------------
cube_specs = [
    (color.red,    9.81,           -8.0, 'g = 9.81  (normal)'),
    (color.green,  19.62,          -6.0, 'g = 19.62 (double)'),
    (color.blue,   0,              -4.0, 'g = 0     (zero)'),
    (color.orange, Vec3(0, -5, 0), -2.0, 'g = 5     (weak)'),
]

cubes = []
labels = []

for col, gravity, x, label_text in cube_specs:
    cube = PhysicsEntity(
        model='cube',
        color=col,
        position=(x, START_Y, 0),
        mass=1,
        gravity=gravity,
        collider='box',
    )
    cubes.append(cube)
    labels.append(Text(text=label_text, color=col, scale=1.2, origin=(0, 0), background=True))

# Round logic: reset all left cubes at once after everyone has landed.
ROUND_GAP = 1.2       # pause after all cubes landed, before the next round
LANDED_HEIGHT = 1.2   # a cube counts as landed when it is this low
LANDED_SPEED = 0.5    # ...and slower than this
round_timer = 0.0


# ---------------------------------------------------------------------------
# Example 2: one cube with adjustable mass and gravity
# ---------------------------------------------------------------------------
ADJUST_X = 4.0
ADJUST_START = Vec3(ADJUST_X, START_Y, 0)

adjust_cube = PhysicsEntity(
    model='cube',
    color=color.azure,
    scale=1.3,
    position=ADJUST_START,
    mass=1,
    gravity=9.81,
    collider='box',
)

adjust_label = Text(text='', color=color.azure, scale=1.2, origin=(0, 0), background=True)

state = {
    'mass': 1.0,
    'gravity': 9.81,
}

info = Text(
    text='',
    position=(-0.9, 0.92),
    scale=1.1,
    color=color.white,
    background=True,
)

hints = Text(
    text='',
    position=(-0.9, -0.9),
    scale=1.05,
    color=color.light_gray,
    background=True,
)

tip = Text(
    text='',
    position=(0, 0.88),
    scale=1.1,
    color=color.yellow,
    origin=(0, 0),
    background=True,
)


def update_info():
    info.text = (
        'PhysicsEntity gravity demo\n'
        '-------------------------\n'
        'Left: 4 cubes with different gravity (automatic rounds)\n'
        f'Right: cube  mass={state["mass"]:.1f}  gravity={state["gravity"]:.2f}'
    )


def update_hints():
    hints.text = (
        'WHAT TO DO / HINTS\n'
        '------------------\n'
        'Left cubes: fall, land, wait, then all reset together.\n'
        'Up / Down    - change gravity of the blue cube.\n'
        'Right / Left - change its mass.\n'
        'F            - push it (heavier cube moves less).\n'
        'Space        - drop it again from the top.\n'
        'R            - reset everything.\n'
        'Try: gravity 0 -> it floats. Try mass 10 -> hard to push.'
    )


def current_tip():
    if state['gravity'] <= 0.01:
        return 'Gravity 0 -> the cube floats! Press Up to add gravity.'
    if state['mass'] >= 10:
        return 'Mass 10 -> heavy! Press F, it barely moves.'
    if state['mass'] <= 1 and state['gravity'] >= 9.0:
        return 'Press Up/Down to change gravity. Press F to push.'
    return 'Try bigger gravity (Up) to make it fall faster.'


def reset_cube(i):
    cube = cubes[i]
    cube.position = (cube_specs[i][2], START_Y, 0)
    cube.velocity = Vec3.zero
    cube.rotation = Vec3.zero


def reset_all_left():
    for i in range(len(cubes)):
        reset_cube(i)


def reset_adjust():
    adjust_cube.position = ADJUST_START
    adjust_cube.velocity = Vec3.zero
    adjust_cube.rotation = Vec3.zero


def set_gravity(value):
    value = max(0.0, value)
    state['gravity'] = value
    adjust_cube.gravity = value      # number -> downward Vec3 (see gravity_setter)
    reset_adjust()
    update_info()


def set_mass(value):
    value = max(1.0, value)
    state['mass'] = value
    adjust_cube.mass = value
    update_info()


def input(key):
    if key in ('up arrow', 'up'):
        set_gravity(state['gravity'] + 1)
    elif key in ('down arrow', 'down'):
        set_gravity(state['gravity'] - 1)
    elif key in ('right arrow', 'right'):
        set_mass(state['mass'] + 1)
    elif key in ('left arrow', 'left'):
        set_mass(state['mass'] - 1)
    elif key == 'f':
        adjust_cube.node.applyCentralImpulse(Vec3(8, 0, 0))
        adjust_cube.node.setActive(True)
    elif key == 'space':
        reset_adjust()
    elif key == 'r':
        reset_all_left()
        reset_adjust()


def all_left_cubes_landed():
    """True when every cube that is supposed to fall has landed and stopped.

    The zero-gravity cube never falls, so it is ignored for this check.
    """
    for cube in cubes:
        gravity_length = Vec3(*cube.node.getGravity()).length()
        if gravity_length < 0.01:
            continue
        if cube.y > LANDED_HEIGHT or cube.velocity.length() > LANDED_SPEED:
            return False
    return True


def update():
    global round_timer
    aspect = camera.aspect_ratio

    # Safety: if something fell through the world, restart the round.
    if any(cube.y < -3.0 for cube in cubes):
        reset_all_left()
        round_timer = 0.0

    # Round-based loop: wait until all falling cubes landed, pause, reset all.
    if all_left_cubes_landed():
        round_timer += time.dt
        if round_timer >= ROUND_GAP:
            reset_all_left()
            round_timer = 0.0
    else:
        round_timer = 0.0

    # Contextual hint line at the top.
    tip.text = current_tip()

    # Labels for the left cubes (fresh screen position every frame).
    for i, cube in enumerate(cubes):
        sp = cube.entity.screen_position
        label = labels[i]
        visible = (-0.54 < sp.y < 0.54) and (abs(sp.x) < aspect * 0.54)
        label.enabled = visible
        if visible:
            label.position = (sp.x, sp.y + 0.06)

    # Label for the adjustable cube.
    adjust_label.text = f'mass={state["mass"]:.1f}  gravity={state["gravity"]:.2f}'
    sp = adjust_cube.entity.screen_position
    visible = (-0.54 < sp.y < 0.54) and (abs(sp.x) < aspect * 0.54)
    adjust_label.enabled = visible
    if visible:
        adjust_label.position = (sp.x, sp.y + 0.10)


update_info()
update_hints()

app.run()