"""Opt-in touch controls for Ursina.

The controls are regular Ursina UI entities. They use the normal mouse/touch
input path and do not create Panda3D display regions or patch mouse properties.

Set URSINA_TOUCH=1 before starting the game, or set mobile.enabled = True,
then call virtual_keys() and/or touch_controls().
"""
import builtins
import math
import os


enabled = os.environ.get('URSINA_TOUCH') == '1'

LABELS = {
    'escape': 'ESC', 'enter': 'ENT', 'space': 'SPC', 'tab': 'TAB', 'backspace': 'BS',
    'up arrow': 'UP', 'down arrow': 'DN', 'left arrow': 'LT', 'right arrow': 'RT',
    'shift': 'SHF', 'control': 'CTL', 'alt': 'ALT',
    'page up': 'PGU', 'page down': 'PGD', 'delete': 'DEL', 'home': 'HOME', 'end': 'END',
    'right mouse': 'RMB',
}
DEFAULT_KEYS = ['escape', 'enter', 'up arrow', 'down arrow', 'left arrow', 'right arrow', 'space', 'tab']
HOLD_KEYS = (
    'shift', 'control', 'alt', 'right mouse', 'space',
    'w', 'a', 's', 'd', 'up arrow', 'down arrow', 'left arrow', 'right arrow',
)


def label_for(key):
    """Return a short label suitable for an on-screen key."""
    return LABELS.get(key, key.upper() if len(key) <= 3 else key[:4].upper())


def _event(key, up=False):
    if key == 'right mouse':
        return 'right mouse up' if up else 'right mouse down'
    return key + ' up' if up else key


def _send(event):
    """Send an input event through Ursina's regular input dispatch."""
    from ursina import application

    app = application.base or getattr(builtins, 'base', None)
    if app is not None:
        app.input(event, is_raw=True)


def key_down(key):
    """Send a key-down event and update held_keys."""
    from ursina import held_keys

    _send(_event(key))
    held_keys[key] = 1


def key_up(key):
    """Send a key-up event and update held_keys."""
    from ursina import held_keys

    _send(_event(key, up=True))
    held_keys[key] = 0


def press_key(key):
    """Send a complete key press."""
    key_down(key)
    key_up(key)


def _key_layout(n_keys, aspect_ratio, frac=.16):
    """Calculate an overlay keyboard layout in camera.ui coordinates.

    Returns rows, columns, total panel height, and button rectangles as
    (center_x, center_y, width, height). This helper has no rendering
    dependencies and is kept separate so the layout can be tested.
    """
    if n_keys < 0:
        raise ValueError('n_keys must not be negative')
    if aspect_ratio <= 0:
        raise ValueError('aspect_ratio must be positive')
    if not 0 < frac <= .8:
        raise ValueError('frac must be greater than 0 and at most .8')
    if n_keys == 0:
        return {'rows': 0, 'columns': 0, 'height': 0, 'positions': []}

    gap_x = min(.012, aspect_ratio * .05)
    gap_y = .012
    min_button_width = .09
    max_columns = min(12, max(1, int((aspect_ratio + gap_x) / (min_button_width + gap_x))))
    columns = min(n_keys, max_columns)
    rows = math.ceil(n_keys / columns)

    height = min(frac * (1 + .7 * (rows - 1)), .8)
    button_height = (height - gap_y * (rows + 1)) / rows
    button_width = min(.18, (aspect_ratio - gap_x * (columns + 1)) / columns)

    total_width = columns * button_width + (columns - 1) * gap_x
    left = -total_width / 2
    bottom = -.5 + gap_y
    positions = []

    for index in range(n_keys):
        row, column = divmod(index, columns)
        x = left + button_width / 2 + column * (button_width + gap_x)
        y = bottom + button_height / 2 + row * (button_height + gap_y)
        positions.append((x, y, button_width, button_height))

    return {'rows': rows, 'columns': columns, 'height': height, 'positions': positions}



def _touch_control_layout(aspect_ratio):
    """Return non-overlapping joystick and jump button geometry for camera.ui."""
    if aspect_ratio <= 0:
        raise ValueError('aspect_ratio must be positive')

    joystick_scale = min(.24, aspect_ratio * .4)
    jump_scale = min(.16, aspect_ratio * .28)
    margin = min(.02, aspect_ratio * .05)

    return {
        'joystick_position': (-aspect_ratio / 2 + joystick_scale / 2 + margin, -.27, 0),
        'joystick_scale': joystick_scale,
        'jump_position': (aspect_ratio / 2 - jump_scale / 2 - margin, -.27, 0),
        'jump_scale': jump_scale,
    }


_touching = False
_touch_frames = 0


def mouse_velocity():
    """Return mouse.velocity without the initial jump when a touch begins.

    Call this once per update. The first two calls during a touch return zero.
    """
    global _touching, _touch_frames
    from ursina import mouse

    if not enabled:
        return mouse.velocity

    if not mouse.left:
        _touching = False
        _touch_frames = 0
        return type(mouse.velocity)(0, 0, 0)

    if not _touching:
        _touching = True
        _touch_frames = 0

    _touch_frames += 1
    if _touch_frames <= 2:
        return type(mouse.velocity)(0, 0, 0)

    return mouse.velocity


def _strip_keys(keys, frac):
    import builtins
    from panda3d.core import NodePath, Camera, OrthographicLens, CardMaker, TextNode
    from ursina import Entity, camera, mouse, window
    base = builtins.base; win = base.win
    rows = 1 if len(keys) <= 10 else min(3, -(-len(keys) // 12))
    s = float(frac) * (1 + .7 * (rows - 1))       # сколько рядов — такая и полоса
    w = 1 - s                      # доля ширины, которую занимает игра (сохраняет пропорции окна)
    x0 = (1 - w) / 2
    A = window.aspect_ratio

    # 1) весь кадр сперва заливаем чёрным (вне областей игры иначе остаётся мусор)
    win.setClearColor((0, 0, 0, 1)); win.setClearColorActive(True)
    bg = win.makeDisplayRegion(); bg.setSort(-100)
    bg.setClearColorActive(True); bg.setClearColor((0, 0, 0, 1)); bg.setClearDepthActive(True)

    # 2) игра (3D и её UI) в верхнюю часть окна
    camera.display_region.setDimensions(x0, x0 + w, s, 1)
    camera.ui_display_region.setDimensions(x0, x0 + w, s, 1)

    # 3) мышь/тач: координаты считаем внутри области игры
    M = type(mouse)
    def mx(self):
        p = base.win.get_pointer(0)
        return 0 if not p.in_window else ((p.get_x() / window.size.x) - .5) / w * window.aspect_ratio
    def my(self):
        p = base.win.get_pointer(0)
        return 0 if not p.in_window else -((p.get_y() / window.size.y) / w - .5)
    M.x = property(mx, M.x.fset); M.y = property(my, M.y.fset)

    # 4) полоса с кнопками: своя камера, единицы: x от -1 до 1
    hs = 2 * s / A
    root = NodePath('strip_root')
    lens = OrthographicLens(); lens.setFilmSize(2, hs); lens.setNearFar(1, 100)
    cam = NodePath(Camera('strip_cam')); cam.node().setLens(lens); cam.reparentTo(root); cam.setPos(0, 0, -10); cam.node().setScene(root)   # Ursina: система координат y-up, камера смотрит вдоль +Z
    dr = win.makeDisplayRegion(0, 1, 0, s); dr.setSort(30); dr.setCamera(cam)
    dr.setClearColorActive(True); dr.setClearColor((.05, .05, .08, 1)); dr.setClearDepthActive(True)
    gap = .012
    per = -(-len(keys) // rows)                       # кнопок в ряду
    bw = (2 - gap * (per + 1)) / per; bh = (hs - gap * (rows + 1)) / rows
    rects = []
    for i, (label, k) in enumerate(keys):
        r, c = divmod(i, per)
        xl = -1 + gap + c * (bw + gap); xr = xl + bw
        zt = hs / 2 - gap - r * (bh + gap); zb = zt - bh
        cm = CardMaker(label); cm.setFrame(xl, xr, zb, zt)
        card = root.attachNewNode(cm.generate()); card.setColor(.2, .2, .22, 1); card.setTwoSided(True)
        card.setDepthTest(False); card.setDepthWrite(False)
        tn = TextNode(label); tn.setText(label); tn.setAlign(TextNode.ACenter); tn.setTextColor(1, 1, 1, 1)
        t = root.attachNewNode(tn); sc = min(bh * .34, bw * .8 / max(len(label), 2) * 1.5)
        t.setScale(sc); t.setPos((xl + xr) / 2, (zb + zt) / 2 - sc * .3, -1)
        rects.append((xl, xr, zb, zt, k, card))

    class StripInput(Entity):
        holding = None

        def input(self, key):
            if key == 'left mouse up' and self.holding:
                k, card = self.holding; key_up(k); card.setColor(.2, .2, .22, 1); self.holding = None
                return
            if key != 'left mouse down':
                return
            p = win.get_pointer(0)
            if not p.in_window:
                return
            fx = p.get_x() / win.getXSize() * 2 - 1
            fy = p.get_y() / win.getYSize()
            if fy < 1 - s:
                return                              # тап по игре, не по полосе
            fz = hs / 2 - (fy - (1 - s)) / s * hs   # координата z внутри полосы
            for xl, xr, zb, zt, k, card in rects:
                if xl <= fx <= xr and zb <= fz <= zt:
                    card.setColor(.55, .55, .6, 1)
                    if k in HOLD_KEYS:
                        key_down(k); self.holding = (k, card)       # держим, пока палец на кнопке
                    else:
                        press_key(k)
                        base.taskMgr.doMethodLater(.15, lambda t, c=card: c.setColor(.2, .2, .22, 1), 'strip_unpress')
                    break
    inp = StripInput(ignore_paused=True)
    inp.strip_root = root
    return inp



def virtual_keys(keys=None, frac=.16, strip=False):
    """Create an on-screen keyboard overlay made from ordinary Ursina Buttons.

    Keys in HOLD_KEYS remain pressed until the finger is released. Other keys
    generate a brief press. The returned Entity can be disabled or destroyed.
    Does nothing unless touch mode is enabled.
    """
    if not enabled:
        return None

    from ursina import Button, Entity, camera, color, window

    keys = list(keys or DEFAULT_KEYS)
    normalized = []
    for key in keys:
        if isinstance(key, str) and key:
            normalized.append((label_for(key), key))
        elif (isinstance(key, (tuple, list)) and len(key) == 2
              and all(isinstance(value, str) and value for value in key)):
            normalized.append((key[0], key[1]))
        else:
            raise ValueError('keys must contain non-empty strings or (label, key) pairs')
    keys = normalized

    layout = _key_layout(len(keys), window.aspect_ratio, frac)
    panel_y = -.5 + layout['height'] / 2

    class VirtualKeyGroup(Entity):
        def __init__(self):
            super().__init__(parent=camera.ui, name='mobile_virtual_keys', ignore_paused=True)
            self._held_keys = set()
            Entity(
                parent=self,
                model='quad',
                color=color.rgba(12, 14, 20, 190),
                position=(0, panel_y, .05),
                scale=(window.aspect_ratio, layout['height']),
                name='mobile_virtual_keys_background',
            )

        def press(self, key):
            if key not in self._held_keys:
                self._held_keys.add(key)
                key_down(key)

        def release(self, key):
            if key in self._held_keys:
                self._held_keys.remove(key)
                key_up(key)

        def on_disable(self):
            for key in tuple(self._held_keys):
                self.release(key)

    if strip:
        return _strip_keys(keys, frac)

    group = VirtualKeyGroup()

    class VirtualKeyButton(Button):
        def __init__(self, mobile_key, label, position, scale):
            self.mobile_key = mobile_key
            self.mobile_held = False
            super().__init__(
                parent=group,
                text=label,
                position=position,
                scale=scale,
                color=color.rgba(48, 52, 64, 235),
                highlight_color=color.rgba(76, 88, 112, 245),
                pressed_color=color.rgba(100, 116, 148, 255),
                highlight_scale=1,
                pressed_scale=1,
                text_size=.7,
                name=f'mobile_key_{mobile_key.replace(" ", "_")}',
            )

        def input(self, event):
            super().input(event)
            if event == 'left mouse down' and self.hovered:
                if self.mobile_key in HOLD_KEYS:
                    group.press(self.mobile_key)
                    self.mobile_held = True
                else:
                    press_key(self.mobile_key)
            elif event == 'left mouse up' and self.mobile_held:
                group.release(self.mobile_key)
                self.mobile_held = False

        def on_disable(self):
            if self.mobile_held:
                group.release(self.mobile_key)
                self.mobile_held = False

    for (label, key), (x, y, width, height) in zip(keys, layout['positions']):
        VirtualKeyButton(key, label, position=(x, y, 0), scale=(width, height))

    return group


def touch_controls(jump_key='space'):
    """Create a simple on-screen joystick and a hold-to-jump button.

    The controls are overlaid on the game view and use normal Ursina UI
    entities. Only one pointer is supported, matching the single-pointer
    mouse input exposed by common Android/X11 setups. Does nothing unless
    touch mode is enabled.
    """
    if not enabled:
        return None

    from ursina import Button, Entity, Vec2, camera, color, mouse, window

    layout = _touch_control_layout(window.aspect_ratio)

    class TouchControls(Entity):
        def __init__(self):
            super().__init__(parent=camera.ui, name='mobile_touch_controls', ignore_paused=True)
            self._joystick_active = False
            self._jump_active = False
            self._held_keys = set()

            self.joystick = Button(
                parent=self,
                model='circle',
                text='',
                position=layout['joystick_position'],
                scale=layout['joystick_scale'],
                color=color.rgba(255, 255, 255, 45),
                highlight_color=color.rgba(255, 255, 255, 70),
                highlight_scale=1,
                pressed_scale=1,
                name='mobile_joystick',
            )
            self.knob = Entity(
                parent=self.joystick,
                model='circle',
                scale=.38,
                z=-.02,
                color=color.rgba(255, 255, 255, 130),
                name='mobile_joystick_knob',
            )
            self.jump_button = Button(
                parent=self,
                text='A',
                position=layout['jump_position'],
                scale=layout['jump_scale'],
                color=color.rgba(255, 255, 255, 65),
                highlight_color=color.rgba(255, 255, 255, 95),
                highlight_scale=1,
                pressed_scale=1,
                name='mobile_jump_button',
            )

        def _set_key(self, key, down):
            if down and key not in self._held_keys:
                self._held_keys.add(key)
                key_down(key)
            elif not down and key in self._held_keys:
                self._held_keys.remove(key)
                key_up(key)

        def _release_directions(self):
            for key in 'wasd':
                self._set_key(key, False)

        def input(self, event):
            if event == 'left mouse down':
                if self.joystick.hovered:
                    self._joystick_active = True
                elif self.jump_button.hovered:
                    self._jump_active = True
                    self._set_key(jump_key, True)
            elif event == 'left mouse up':
                self._joystick_active = False
                self._release_directions()
                if self._jump_active:
                    self._set_key(jump_key, False)
                    self._jump_active = False

        def update(self):
            if not self._joystick_active or not mouse.left:
                self._release_directions()
                self.knob.position = (0, 0, -.02)
                if self._jump_active and not mouse.left:
                    self._set_key(jump_key, False)
                    self._jump_active = False
                return

            offset = Vec2(mouse.x - self.joystick.x, mouse.y - self.joystick.y)
            radius = min(self.joystick.scale_x, self.joystick.scale_y) * .5
            if offset.length() > radius:
                offset = offset.normalized() * radius

            self.knob.position = (
                offset.x / self.joystick.scale_x,
                offset.y / self.joystick.scale_y,
                -.02,
            )

            threshold = radius * .25
            directions = {
                'w': offset.y > threshold,
                's': offset.y < -threshold,
                'a': offset.x < -threshold,
                'd': offset.x > threshold,
            }
            for key, down in directions.items():
                self._set_key(key, down)

        def on_disable(self):
            self._joystick_active = False
            self._release_directions()
            for key in tuple(self._held_keys):
                self._set_key(key, False)
            self._jump_active = False

    return TouchControls()


def auto_port(project='.', entry=None, *, touch_controls=False, virtual_keys=True, dry_run=False, backup=True):
    """Conservatively prepare a project for mobile input.

    Detects keyboard keys, adds virtual controls after Ursina(), and
    replaces mouse.velocity with mouse_velocity(). Source files are
    backed up in .port_backup. Run once, then restart the game.

    Args:
        project: Project directory to scan.
        entry: Main Python file; auto-detected when omitted.
        touch_controls: Also add the on-screen WASD joystick and jump button.
        virtual_keys: Add buttons for keyboard keys detected in the project.
        dry_run: Report changes without writing files.
        backup: Save originals under .port_backup before editing.

    Returns:
        A report dictionary with changed files, detected keys, and warnings.
    """
    from ursina.mobile_port import auto_port as _auto_port

    return _auto_port(
        project,
        entry,
        touch_controls=touch_controls,
        virtual_keys=virtual_keys,
        dry_run=dry_run,
        backup=backup,
    )


# XInput2 multi-touch -------------------------------------------------------

from collections import namedtuple

TouchEvent = namedtuple('TouchEvent', 'type id x y pixel_x pixel_y')
_TOUCH_EVENT_TYPES = {18: 'begin', 19: 'update', 20: 'end'}


def _touch_coordinates(x, y, width, height):
    """Convert XInput2 window pixels to normalized top-left-origin coordinates."""
    if width <= 0 or height <= 0:
        raise ValueError('window dimensions must be positive')
    return min(1.0, max(0.0, x / width)), min(1.0, max(0.0, y / height))


class Multitouch:
    """Read simultaneous touch contacts from an X11 window using XInput2.

    Requires Linux/X11, XInput 2.2+, and a window that receives direct-touch
    events (for example Termux:X11 in Direct touch mode).

    `poll()` returns TouchEvent objects with type ('begin', 'update', 'end'),
    a stable contact id, normalized x/y coordinates (0..1, origin top-left),
    and pixel_x/pixel_y coordinates. The active contacts are also available
    through the `touches` dictionary, keyed by contact id.

    This class owns a separate X11 display connection. Call `close()` when
    finished, or use it as a context manager.
    """

    def __init__(self, window=None, display=None):
        import ctypes as ct
        import ctypes.util
        import sys

        if not sys.platform.startswith('linux'):
            raise OSError('XInput2 multitouch is available only on Linux/X11')

        x11_name = ctypes.util.find_library('X11') or 'libX11.so.6'
        xi_name = ctypes.util.find_library('Xi') or 'libXi.so.6'
        self._ct = ct
        self._x = ct.CDLL(x11_name)
        self._xi = ct.CDLL(xi_name)
        self._display = None
        self._window = None
        self._window_obj = None
        self._closed = False
        self.touches = {}

        class XEvent(ct.Union):
            _fields_ = [('pad', ct.c_long * 24)]

        class XGenericEventCookie(ct.Structure):
            _fields_ = [
                ('type', ct.c_int), ('serial', ct.c_ulong), ('send_event', ct.c_int),
                ('display', ct.c_void_p), ('extension', ct.c_int), ('evtype', ct.c_int),
                ('cookie', ct.c_uint), ('data', ct.c_void_p),
            ]

        class XIEventMask(ct.Structure):
            _fields_ = [
                ('deviceid', ct.c_int), ('mask_len', ct.c_int),
                ('mask', ct.POINTER(ct.c_ubyte)),
            ]

        class XIDeviceEvent(ct.Structure):
            _fields_ = [
                ('type', ct.c_int), ('serial', ct.c_ulong), ('send_event', ct.c_int),
                ('display', ct.c_void_p), ('extension', ct.c_int), ('evtype', ct.c_int),
                ('time', ct.c_ulong), ('deviceid', ct.c_int), ('sourceid', ct.c_int),
                ('detail', ct.c_int), ('root', ct.c_ulong), ('event', ct.c_ulong),
                ('child', ct.c_ulong), ('root_x', ct.c_double), ('root_y', ct.c_double),
                ('event_x', ct.c_double), ('event_y', ct.c_double),
            ]

        self._XEvent = XEvent
        self._XGenericEventCookie = XGenericEventCookie
        self._XIDeviceEvent = XIDeviceEvent
        self._XIEventMask = XIEventMask

        x = self._x
        xi = self._xi
        x.XOpenDisplay.argtypes = [ct.c_char_p]
        x.XOpenDisplay.restype = ct.c_void_p
        x.XCloseDisplay.argtypes = [ct.c_void_p]
        x.XCloseDisplay.restype = ct.c_int
        x.XPending.argtypes = [ct.c_void_p]
        x.XPending.restype = ct.c_int
        x.XNextEvent.argtypes = [ct.c_void_p, ct.POINTER(XEvent)]
        x.XNextEvent.restype = ct.c_int
        x.XGetEventData.argtypes = [ct.c_void_p, ct.POINTER(XEvent)]
        x.XGetEventData.restype = ct.c_int
        x.XFreeEventData.argtypes = [ct.c_void_p, ct.POINTER(XEvent)]
        x.XFreeEventData.restype = None
        x.XFlush.argtypes = [ct.c_void_p]
        x.XFlush.restype = ct.c_int
        x.XQueryExtension.argtypes = [
            ct.c_void_p, ct.c_char_p, ct.POINTER(ct.c_int),
            ct.POINTER(ct.c_int), ct.POINTER(ct.c_int),
        ]
        x.XQueryExtension.restype = ct.c_int
        xi.XIQueryVersion.argtypes = [ct.c_void_p, ct.POINTER(ct.c_int), ct.POINTER(ct.c_int)]
        xi.XIQueryVersion.restype = ct.c_int
        xi.XISelectEvents.argtypes = [
            ct.c_void_p, ct.c_ulong, ct.POINTER(XIEventMask), ct.c_int,
        ]
        xi.XISelectEvents.restype = ct.c_int

        self._display = x.XOpenDisplay(display.encode() if isinstance(display, str) else display)
        if not self._display:
            raise OSError('cannot open X11 display; check DISPLAY and Termux:X11')

        try:
            if window is None:
                from ursina import application
                app = application.base or getattr(builtins, 'base', None)
                if app is None or app.win is None:
                    raise RuntimeError('create Ursina() before initializing Multitouch')
                window = app.win

            self._window_obj = window
            handle = window.getWindowHandle()
            self._window = int(handle.getIntHandle())
            if not self._window:
                raise OSError('the current Ursina window has no X11 window handle')

            opcode, first_event, first_error = ct.c_int(), ct.c_int(), ct.c_int()
            if not x.XQueryExtension(
                self._display, b'XInputExtension', ct.byref(opcode),
                ct.byref(first_event), ct.byref(first_error),
            ):
                raise OSError('XInput extension is unavailable')

            major, minor = ct.c_int(2), ct.c_int(2)
            if xi.XIQueryVersion(self._display, ct.byref(major), ct.byref(minor)) != 0:
                raise OSError('cannot query XInput version')
            if (major.value, minor.value) < (2, 2):
                raise OSError('XInput 2.2 or newer is required')

            # XI_TouchBegin, XI_TouchUpdate, XI_TouchEnd; XIAllMasterDevices.
            mask_bits = (ct.c_ubyte * 3)()
            for event_type in _TOUCH_EVENT_TYPES:
                mask_bits[event_type >> 3] |= 1 << (event_type & 7)
            mask = XIEventMask(1, len(mask_bits), mask_bits)
            if xi.XISelectEvents(self._display, self._window, ct.byref(mask), 1) != 0:
                raise OSError('XInput2 could not select touch events for the Ursina window')
            x.XFlush(self._display)
            self._opcode = opcode.value
        except Exception:
            self.close()
            raise

    def poll(self):
        """Return newly received touch events and update :attr:`touches`."""
        if self._closed:
            return []
        ct = self._ct
        x = self._x
        events = []
        event = self._XEvent()

        while x.XPending(self._display):
            x.XNextEvent(self._display, ct.byref(event))
            cookie = ct.cast(ct.byref(event), ct.POINTER(self._XGenericEventCookie)).contents
            if cookie.type != 35 or cookie.extension != self._opcode:
                continue
            if not x.XGetEventData(self._display, ct.byref(event)):
                continue
            try:
                data = ct.cast(cookie.data, ct.POINTER(self._XIDeviceEvent)).contents
                event_type = _TOUCH_EVENT_TYPES.get(cookie.evtype)
                if event_type is None:
                    continue
                width, height = self._window_size()
                width, height = int(width), int(height)
                pixel_x, pixel_y = float(data.event_x), float(data.event_y)
                nx, ny = _touch_coordinates(pixel_x, pixel_y, width, height)
                contact_id = int(data.detail)
                touch = TouchEvent(event_type, contact_id, nx, ny, pixel_x, pixel_y)
                events.append(touch)
                if event_type == 'end':
                    self.touches.pop(contact_id, None)
                else:
                    self.touches[contact_id] = touch
            finally:
                x.XFreeEventData(self._display, ct.byref(event))
        return events

    def _window_size(self):
        if self._window_obj is None:
            raise RuntimeError('the Ursina window is no longer available')
        return self._window_obj.getXSize(), self._window_obj.getYSize()

    def close(self):
        """Release the X11 connection and forget active contacts."""
        if self._closed:
            return
        self._closed = True
        self.touches.clear()
        if self._display:
            self._x.XCloseDisplay(self._display)
            self._display = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


multitouch = Multitouch
