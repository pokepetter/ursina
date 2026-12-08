"""Opt-in helpers for running Ursina on touch devices (Android through Termux:X11, tablets, ...).

A touch screen only gives you a single pointer that acts like a mouse, so games that need a keyboard
can't be played. This module adds:

    virtual_keys()    a row of on-screen keyboard buttons in a bar *below* the game view
    touch_controls()  a small joystick (WASD) and a jump button drawn over the game
    mouse_velocity()  `mouse.velocity` that ignores the jump a new touch causes

Nothing is created unless touch mode is enabled, so the same game runs unchanged on desktop:

    from ursina import *
    from ursina import mobile

    app = Ursina()
    mobile.virtual_keys(['escape', 'enter', 'space', 'shift', 'w', 'a', 's', 'd'])

Touch mode is on when the environment variable URSINA_TOUCH=1 is set, or when `mobile.enabled = True`.
"""
import builtins
import os

enabled = os.environ.get('URSINA_TOUCH') == '1'

LABELS = {
    'escape': 'ESC', 'enter': 'ENT', 'space': 'SPC', 'tab': 'TAB', 'backspace': 'BS',
    'up arrow': 'UP', 'down arrow': 'DN', 'left arrow': 'LT', 'right arrow': 'RT',
    'shift': 'SHF', 'left shift': 'SHF', 'right shift': 'SHF', 'control': 'CTL', 'alt': 'ALT',
    'page up': 'PGU', 'page down': 'PGD', 'delete': 'DEL', 'home': 'HOME', 'end': 'END',
    'right mouse': 'RMB',
}
DEFAULT_KEYS = ['escape', 'enter', 'up arrow', 'down arrow', 'left arrow', 'right arrow', 'space', 'tab']
HOLD_KEYS = ('shift', 'control', 'alt', 'right mouse', 'w', 'a', 's', 'd')   # held down while the finger is on the button


def label_for(key):
    return LABELS.get(key, key.upper() if len(key) <= 3 else key[:4].upper())


# --- key presses ---------------------------------------------------------------------------------
def _send(event):
    app = getattr(builtins, 'base', None)   # the Ursina app
    if app is None:
        return
    try:
        app.input(event, is_raw=True)       # letters and digits are only accepted as raw input
    except TypeError:
        app.input(event)


def _event(key, up=False):
    if key == 'right mouse':
        return 'right mouse up' if up else 'right mouse down'
    return key + ' up' if up else key


def key_down(key):
    from ursina import held_keys
    _send(_event(key))
    held_keys[key] = 1


def key_up(key):
    from ursina import held_keys
    _send(_event(key, up=True))
    held_keys[key] = 0


def press_key(key):
    key_down(key)
    key_up(key)


# --- mouse ---------------------------------------------------------------------------------------
_touch_frames = 0
_last_frame = -1


def mouse_velocity():
    """Drop-in for `mouse.velocity`: zero while no finger is down and for the first frames of a touch."""
    global _touch_frames, _last_frame
    from ursina import mouse
    if not enabled:
        return mouse.velocity
    try:
        from direct.showbase.ShowBaseGlobal import globalClock
        frame = globalClock.getFrameCount()
    except Exception:
        frame = _last_frame + 1
    if frame != _last_frame:
        _last_frame = frame
        _touch_frames = _touch_frames + 1 if mouse.left else 0
    if not mouse.left or _touch_frames < 3:
        return type(mouse.velocity)(0, 0, 0)
    return mouse.velocity


# --- bottom key bar ------------------------------------------------------------------------------
def strip_layout(n_keys, frac=.16, aspect=16 / 9):
    """Geometry of the key bar. Rows of up to 12 buttons; `s` is the share of the window height the bar takes.
    Bar coordinates: x from -1 to 1, z centered on 0, `hs` high. Returns {'rows', 's', 'hs', 'rects'}
    where rects[i] = (x_left, x_right, z_bottom, z_top)."""
    rows = 1 if n_keys <= 10 else min(3, -(-n_keys // 12))
    s = frac * (1 + .7 * (rows - 1))
    hs = 2 * s / aspect
    gap = .012
    per = -(-n_keys // rows)
    bw = (2 - gap * (per + 1)) / per
    bh = (hs - gap * (rows + 1)) / rows
    rects = []
    for i in range(n_keys):
        r, c = divmod(i, per)
        xl = -1 + gap + c * (bw + gap)
        zt = hs / 2 - gap - r * (bh + gap)
        rects.append((xl, xl + bw, zt - bh, zt))
    return {'rows': rows, 's': s, 'hs': hs, 'rects': rects}


def strip_hit(layout, fx, fy):
    """fx: -1..1 across the window, fy: 0 (top) to 1 (bottom). Index of the button under that point, or None."""
    s, hs = layout['s'], layout['hs']
    if fy < 1 - s:
        return None
    fz = hs / 2 - (fy - (1 - s)) / s * hs
    for i, (xl, xr, zb, zt) in enumerate(layout['rects']):
        if xl <= fx <= xr and zb <= fz <= zt:
            return i
    return None


def _patch_mouse(width_share):
    """Make mouse.x/y relative to the game view (the top part of the window) instead of the whole window."""
    from ursina import mouse, window
    cls = type(mouse)
    if getattr(cls, '_mobile_patched', False):
        return

    def get_x(self):
        p = builtins.base.win.get_pointer(0)
        return 0 if not p.in_window else ((p.get_x() / window.size.x) - .5) / width_share * window.aspect_ratio

    def get_y(self):
        p = builtins.base.win.get_pointer(0)
        return 0 if not p.in_window else -((p.get_y() / window.size.y) / width_share - .5)

    cls.x = property(get_x, cls.x.fset)
    cls.y = property(get_y, cls.y.fset)
    cls._mobile_patched = True


def virtual_keys(keys=None, frac=.16):
    """Shrink the game view a bit and put one button per key in a bar below it.
    keys: list of Ursina key names, e.g. ['escape', 'w', 'a', 's', 'd', 'right mouse'].
    Keys in HOLD_KEYS stay pressed while the finger is on the button. Does nothing unless touch mode is enabled."""
    if not enabled:
        return None
    from panda3d.core import NodePath, Camera, OrthographicLens, CardMaker, TextNode
    from ursina import Entity, camera, window
    keys = list(keys or DEFAULT_KEYS)
    base = builtins.base
    win = base.win
    layout = strip_layout(len(keys), frac, window.aspect_ratio)
    s, hs = layout['s'], layout['hs']
    width_share = 1 - s                      # keeps the game's aspect ratio
    x0 = (1 - width_share) / 2

    # clear the whole window, then draw the game into the top part
    win.setClearColor((0, 0, 0, 1))
    win.setClearColorActive(True)
    background = win.makeDisplayRegion()
    background.setSort(-100)
    background.setClearColorActive(True)
    background.setClearColor((0, 0, 0, 1))
    background.setClearDepthActive(True)
    camera.display_region.setDimensions(x0, x0 + width_share, s, 1)
    camera.ui_display_region.setDimensions(x0, x0 + width_share, s, 1)
    _patch_mouse(width_share)

    # the bar has its own camera and scene (coordinate system of Ursina: y is up, camera looks along +z)
    root = NodePath('key_bar')
    lens = OrthographicLens()
    lens.setFilmSize(2, hs)
    lens.setNearFar(1, 100)
    cam = NodePath(Camera('key_bar_camera'))
    cam.node().setLens(lens)
    cam.reparentTo(root)
    cam.setPos(0, 0, -10)
    cam.node().setScene(root)
    region = win.makeDisplayRegion(0, 1, 0, s)
    region.setSort(30)
    region.setCamera(cam)
    region.setClearColorActive(True)
    region.setClearColor((.05, .05, .08, 1))
    region.setClearDepthActive(True)

    normal, pressed = (.2, .2, .22, 1), (.55, .55, .6, 1)
    cards = []
    for key, (xl, xr, zb, zt) in zip(keys, layout['rects']):
        maker = CardMaker(key)
        maker.setFrame(xl, xr, zb, zt)
        card = root.attachNewNode(maker.generate())
        card.setColor(*normal)
        card.setTwoSided(True)
        card.setDepthTest(False)
        card.setDepthWrite(False)
        text = TextNode(key)
        text.setText(label_for(key))
        text.setAlign(TextNode.ACenter)
        text.setTextColor(1, 1, 1, 1)
        scale = min((zt - zb) * .34, (xr - xl) * .8 / max(len(label_for(key)), 2) * 1.5)
        label = root.attachNewNode(text)
        label.setScale(scale)
        label.setPos((xl + xr) / 2, (zb + zt) / 2 - scale * .3, -1)
        cards.append(card)

    class KeyBar(Entity):
        holding = None

        def input(self, key):
            if key == 'left mouse up' and self.holding:
                held, card = self.holding
                key_up(held)
                card.setColor(*normal)
                self.holding = None
                return
            if key != 'left mouse down':
                return
            pointer = win.get_pointer(0)
            if not pointer.in_window:
                return
            i = strip_hit(layout, pointer.get_x() / win.getXSize() * 2 - 1, pointer.get_y() / win.getYSize())
            if i is None:
                return                       # the tap was on the game, not on the bar
            cards[i].setColor(*pressed)
            if keys[i] in HOLD_KEYS:
                key_down(keys[i])
                self.holding = (keys[i], cards[i])
            else:
                press_key(keys[i])
                base.taskMgr.doMethodLater(.15, lambda task, c=cards[i]: c.setColor(*normal), 'key_bar_release')

    bar = KeyBar(ignore_paused=True)
    bar.root = root
    return bar


# --- joystick ------------------------------------------------------------------------------------
def touch_controls(jump_key='space'):
    """On-screen joystick (drives WASD through held_keys) and a jump button. Does nothing unless touch mode is enabled.
    Note: a touch screen acts as a single mouse pointer, so only one finger works at a time."""
    if not enabled:
        return None
    from ursina import Entity, Button, camera, mouse, color, held_keys, Vec2

    class TouchControls(Entity):
        def __init__(self):
            super().__init__(parent=camera.ui, ignore_paused=True)
            self.base = Entity(parent=self, model='circle', scale=.22, color=color.rgba(255, 255, 255, 40), position=(-.6, -.25))
            self.knob = Entity(parent=self, model='circle', scale=.09, color=color.rgba(255, 255, 255, 130), position=self.base.position)
            self.jump = Button(parent=self, text='A', scale=.13, position=(.65, -.25), color=color.rgba(255, 255, 255, 60))

        def update(self):
            for k in 'wasd':
                held_keys[k] = 0
            held_keys[jump_key] = 1 if (mouse.left and self.jump.hovered) else 0
            if mouse.left and mouse.x < 0 and not self.jump.hovered:
                offset = Vec2(mouse.x - self.base.x, mouse.y - self.base.y)
                if offset.length() > .1:
                    offset = offset.normalized() * .1
                self.knob.position = (self.base.x + offset.x, self.base.y + offset.y)
                if offset.y > .03: held_keys['w'] = 1
                if offset.y < -.03: held_keys['s'] = 1
                if offset.x > .03: held_keys['d'] = 1
                if offset.x < -.03: held_keys['a'] = 1
            else:
                self.knob.position = self.base.position

    return TouchControls()
