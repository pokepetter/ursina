#!/usr/bin/env python3
"""ursina_mobile — запуск игр на Ursina на телефоне (Android).

Как команда (Termux), в папке с игрой:
    python ursina_mobile.py auto [main.py]   # ВСЁ САМО: установка -> порт -> видео -> запуск
    python ursina_mobile.py port [--touch] [--no-keys] [--dry]   # авто-правка кода (бэкап в .port_backup/)
        # --touch: джойстик WASD; экранные кнопки клавиш (KB) добавляются по умолчанию
    python ursina_mobile.py keys [--why] [--touch]   # какие клавиши использует игра (по ним строятся кнопки)
    python ursina_mobile.py setup | run [main.py] | videos
    python ursina_mobile.py apk-init [--all-abis] | apk-build   # Android aab/apk (ПК, Python 3.13, экспериментально)

Как библиотека (первой строкой в main.py):
    import ursina_mobile
    ... app = Ursina()
    ursina_mobile.look_dx(), ursina_mobile.video_plane(path), ursina_mobile.writable_dir(d)

Env: FNAF_MOBILE=1/0 — принудительно Android-режим; URSINA_TOUCH=1 — тач-камера (Termux:X11).
"""
import glob, os, shutil, subprocess, sys, tempfile, types, zipfile

IS_ANDROID = (os.environ.get('FNAF_MOBILE') == '1') or (
    os.environ.get('FNAF_MOBILE') != '0'
    and (hasattr(sys, 'getandroidapilevel') or sys.platform == 'android'))
TOUCH = IS_ANDROID or os.environ.get('URSINA_TOUCH') == '1'

if IS_ANDROID:   # на телефоне Panda3D рисует через OpenGL ES (иначе pandagl из Config.prc игры не найдётся)
    try:
        from panda3d.core import loadPrcFileData
        loadPrcFileData('', 'load-display pandagles2\naux-display pandagles')
    except Exception:
        pass


# ───────────────────────── библиотека ─────────────────────────
def _alias_vendored(name):
    """Нет модуля `name`, но он вшит в pip (packaging, requests, urllib3, idna...) — подключаем офлайн."""
    import importlib
    try:
        importlib.import_module(name)
        return
    except ImportError:
        pass
    try:
        base = importlib.import_module('pip._vendor.' + name)
    except Exception:
        return
    sys.modules[name] = base
    for sub_ in ('version', 'specifiers', 'requirements', 'markers', 'utils', 'tags'):
        try:
            sys.modules[name + '.' + sub_] = importlib.import_module('pip._vendor.%s.%s' % (name, sub_))
        except Exception:
            pass


def _android_extract_assets(dest):
    """Файлы из APK (assets) -> обычная папка: Ursina ищет текстуры/модели через pathlib, а не через VFS."""
    try:
        from panda3d.core import VirtualFileSystem, Filename
    except Exception:
        return
    log = []
    vfs = VirtualFileSystem.get_global_ptr()
    root = next((r for r in ('/android_asset', '/assets') if vfs.exists(Filename(r))), None)
    if root is None:
        log.append('assets root не найден в VFS')
    else:
        ver = ''
        try:
            ver = bytes(vfs.read_file(Filename(root + '/ursina_build.txt'), True)).decode().strip()
        except Exception:
            pass
        stamp = os.path.join(dest, '.assets_stamp')
        if os.path.exists(stamp) and (not ver or open(stamp).read() == ver):
            return                                             # уже распаковано для этой сборки
        count = [0]

        def walk(src, dst):
            os.makedirs(dst, exist_ok=True)
            lst = vfs.scan_directory(Filename(src))
            if lst is None:
                return
            for i in range(lst.get_num_files()):
                f = lst.get_file(i)
                name = f.get_filename().get_basename()
                if f.is_directory():
                    walk(src + '/' + name, os.path.join(dst, name))
                else:
                    with open(os.path.join(dst, name), 'wb') as fh:
                        fh.write(bytes(vfs.read_file(Filename(src + '/' + name), True)))
                    count[0] += 1
        try:
            walk(root, dest)
            open(stamp, 'w').write(ver or 'ok')
            log.append(f'{root} -> {dest}: {count[0]} файлов')
        except Exception as e:
            log.append(f'ошибка распаковки: {e!r}')
    try:
        open(os.path.join(dest, 'ursina_mobile.log'), 'a').write('\n'.join(log) + '\n')
    except Exception:
        pass
    print('[ursina_mobile]', *log, file=sys.stderr)


def _android_bootstrap():
    """На Android cwd='/' недоступен, а Ursina при импорте читает Path(sys.argv[0]).parent.parent.iterdir()
    (PermissionError: '.'). Даём приложению рабочую папку и кладём туда assets из APK."""
    if not IS_ANDROID:
        return
    try:
        pkg = open('/proc/self/cmdline').read().split('\0')[0].split(':')[0] or 'app'
        files = '/data/data/%s/files' % pkg
        os.makedirs(files, exist_ok=True)
    except Exception:
        files = tempfile.gettempdir()
    try:
        os.chdir(files)
    except Exception:
        pass
    sys.argv = [os.path.join(files, 'main.py')] + list(sys.argv[1:])
    os.environ.setdefault('HOME', files)
    try:
        _android_extract_assets(files)
    except Exception as e:
        print('[ursina_mobile] bootstrap:', repr(e), file=sys.stderr)


if __name__ != '__main__':
    _android_bootstrap()


def _win_env():
    """Игры под Windows читают os.environ['APPDATA'] и т.п. — даём им нормальные папки (они переживают перезапуск)."""
    if os.name == 'nt':
        return
    home = os.path.expanduser('~')
    base = os.path.join(home, '.local', 'share')
    tmp = tempfile.gettempdir()
    try:
        os.makedirs(base, exist_ok=True)
    except Exception:
        base = tmp
    for k, v in {'APPDATA': base, 'LOCALAPPDATA': base, 'PROGRAMDATA': base, 'USERPROFILE': home,
                 'TEMP': tmp, 'TMP': tmp, 'USERNAME': os.environ.get('USER', 'user'),
                 'COMPUTERNAME': 'phone'}.items():
        os.environ.setdefault(k, v)


def _compat_ursina():
    """Игры, написанные под старый Ursina, на новом падают: возвращаем удалённые вещи."""
    try:
        from ursina import color as _c
    except Exception:
        return
    if not hasattr(_c, 'color') and hasattr(_c, 'hsv'):
        _c.color = _c.hsv                         # старый API: color.color(h, s, v)


def _stubs():
    _win_env()
    _alias_vendored('packaging')
    _alias_vendored('requests')
    try:
        import pyperclip  # noqa
    except Exception:
        m = types.ModuleType('pyperclip'); m.copy = lambda t: None; m.paste = lambda: ''
        sys.modules['pyperclip'] = m
    try:
        import screeninfo  # noqa
    except Exception:
        m = types.ModuleType('screeninfo')
        class Monitor:
            x = y = 0
            width, height = 1920, 1080
        m.get_monitors = lambda: [Monitor()]; m.ScreenInfoError = Exception
        sys.modules['screeninfo'] = m
_stubs()
if __name__ != '__main__':
    _compat_ursina()          # в самой игре; не при запуске команд (keys, port, videos)


def writable_dir(preferred):
    """Папка для сейвов: preferred, если можно писать, иначе HOME/tmp (assets на Android read-only)."""
    for d in (preferred, os.path.expanduser('~'), tempfile.gettempdir()):
        try:
            os.makedirs(d, exist_ok=True)
            t = os.path.join(d, '.w'); open(t, 'w').close(); os.remove(t)
            return d
        except Exception:
            pass
    return preferred


_hold = 0
_hold_frame = -1
def mouse_velocity():
    """Замена mouse.velocity: на тачскрине тап даёт скачок, первые кадры касания игнорируем."""
    global _hold, _hold_frame
    from ursina import mouse
    if not TOUCH:
        return mouse.velocity
    try:
        from direct.showbase.ShowBaseGlobal import globalClock
        fr = globalClock.getFrameCount()
    except Exception:
        fr = _hold_frame + 1
    if fr != _hold_frame:
        _hold_frame = fr
        _hold = _hold + 1 if mouse.left else 0
    if not mouse.left or _hold < 3:
        return type(mouse.velocity)(0, 0, 0)
    return mouse.velocity


def look_dx():
    return mouse_velocity()[0]


def _gles(src):
    """GLSL desktop -> GLES 3.0 (для шейдеров игры на Android)."""
    if not src or '#version' not in src:
        return src
    lines = src.split('\n')
    for i, ln in enumerate(lines):
        if ln.strip().startswith('#version'):
            if ' es' in ln:
                return src
            lines[i] = '#version 300 es\nprecision highp float;\nprecision highp int;'
            break
    return '\n'.join(lines)


def _patch_shaders():
    if not IS_ANDROID:
        return
    try:
        from ursina.shader import Shader
        _orig = Shader.compile
        def compile(self, *a, **k):
            for n in ('vertex', 'fragment', 'geometry'):
                setattr(self, n, _gles(getattr(self, n, '')))
            return _orig(self, *a, **k)
        Shader.compile = compile
    except ImportError:
        pass
    except Exception as e:
        print('[ursina_mobile] shader patch skipped:', e)
_patch_shaders()


# --- видео-текстура из кадров: замена Texture('x.mp4') + tex._texture.play() ---
_FTC = None
_playing = []
_driver = None


def _frame_texture_cls():
    global _FTC
    if _FTC:
        return _FTC
    from ursina import Texture
    from panda3d.core import Filename, Texture as PandaTexture

    class FrameTexture(Texture):
        def __init__(self, folder, loop=False):
            self.files = sorted(glob.glob(os.path.join(folder, '*.jpg')))
            try: self.fps = float(open(os.path.join(folder, 'fps.txt')).read())
            except Exception: self.fps = 15.0
            self.loop, self.t, self._last = loop, 0.0, 0
            pt = PandaTexture()                          # свой экземпляр: не из общего пула
            pt.read(Filename.fromOsSpecific(self.files[0]))
            super().__init__(pt)

        def step(self, dt):
            self.t += dt
            i = int(self.t * self.fps)
            i = i % len(self.files) if self.loop else min(i, len(self.files) - 1)
            if i != self._last:
                self._last = i
                self._texture.read(Filename.fromOsSpecific(self.files[i]))   # заменяет картинку на месте, без PIL
    _FTC = FrameTexture
    return _FTC


def video_texture(path, loop=False, **kw):
    """Drop-in для Texture('x.mp4'): кадры из <папка>/_frames/<имя>/, иначе обычная Texture."""
    from ursina import Texture
    d = _frames_dir(str(path))
    return _frame_texture_cls()(d, loop=loop) if d else Texture(path, **kw)


def play_video(tex):
    """Drop-in для tex._texture.play()."""
    global _driver
    if tex.__class__.__name__ != 'FrameTexture':
        try: tex._texture.play()
        except Exception: pass
        return
    tex.t, tex._last = 0.0, 0
    if tex not in _playing:
        _playing.append(tex)
    if _driver is None:
        from ursina import Entity, time
        class _Driver(Entity):
            def update(self):
                for t in list(_playing):
                    t.step(time.dt)
        _driver = _Driver(ignore_paused=True)


DEFAULT_KEYS = [('ESC', 'escape'), ('ENT', 'enter'), ('UP', 'up arrow'), ('DN', 'down arrow'),
                ('LT', 'left arrow'), ('RT', 'right arrow'), ('TAB', 'tab'), ('BS', 'backspace'),
                ('1', '1'), ('2', '2'), ('3', '3'), ('4', '4')]


LABELS = {'escape': 'ESC', 'enter': 'ENT', 'space': 'SPC', 'tab': 'TAB', 'backspace': 'BS',
          'up arrow': 'UP', 'down arrow': 'DN', 'left arrow': 'LT', 'right arrow': 'RT',
          'left shift': 'SHF', 'right shift': 'SHF', 'left control': 'CTL', 'left alt': 'ALT',
          'page up': 'PGU', 'page down': 'PGD', 'delete': 'DEL', 'home': 'HOME', 'end': 'END',
          'shift': 'SHF', 'control': 'CTL', 'alt': 'ALT', 'right mouse': 'RMB'}


def label_for(k):
    return LABELS.get(k, k.upper() if len(k) <= 3 else k[:4].upper())


HOLD_KEYS = ('shift', 'control', 'alt', 'right mouse', 'w', 'a', 's', 'd')     # удерживаются, пока палец на кнопке


def _ev(k, up=False):
    if k == 'right mouse':
        return 'right mouse up' if up else 'right mouse down'
    return k + ' up' if up else k


def _send(ev):
    import builtins
    app = getattr(builtins, 'base', None)
    if app is None:
        return
    try:
        app.input(ev, is_raw=True)                 # буквы/цифры Ursina принимает только как raw
    except TypeError:                              # старый Ursina без is_raw
        app.input(ev)


def _held(k, v):
    try:
        from ursina import held_keys
        held_keys[k] = v
    except Exception:
        pass


def key_down(k):
    _send(_ev(k)); _held(k, 1)


def key_up(k):
    _send(_ev(k, True)); _held(k, 0)


def press_key(k):
    """Короткое нажатие (тап) клавиши."""
    key_down(k); key_up(k)


def virtual_keys(keys=None, strip=True, frac=0.16):
    """Экранные кнопки клавиатуры. strip=True: игра чуть уменьшается, кнопки в чёрной полосе ПОД картинкой
    (frac — доля высоты окна). strip=False: кнопки поверх игры. Только на телефоне / при URSINA_TOUCH=1.
    keys: [('подпись', 'ключ ursina'), ...]"""
    if not TOUCH:
        return None
    keys = [(label_for(k), k) if isinstance(k, str) else k for k in keys] if keys else DEFAULT_KEYS
    if not strip:
        return _overlay_keys(keys)
    try:
        return _strip_keys(keys, frac)
    except Exception as e:                       # не ломаем игру, если что-то не так с областями
        print('[ursina_mobile] strip keys failed, overlay instead:', e)
        return _overlay_keys(keys)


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


def _overlay_keys(keys=None):
    """Экранные кнопки клавиатуры внизу (кнопка KB слева сверху прячет/показывает панель).
    keys: [('подпись', 'ключ ursina'), ...]. Работает только на телефоне/URSINA_TOUCH=1."""
    import builtins
    from ursina import Entity, Button, camera, color
    keys = keys or [('ESC', 'escape'), ('ENT', 'enter'), ('UP', 'up arrow'), ('DN', 'down arrow'),
                    ('LT', 'left arrow'), ('RT', 'right arrow'), ('TAB', 'tab'), ('BS', 'backspace'),
                    ('1', '1'), ('2', '2'), ('3', '3'), ('4', '4')]

    press = press_key

    panel = Entity(parent=camera.ui, z=-5, ignore_paused=True)
    step, x0 = .075, -.075 * (len(keys) - 1) / 2
    for i, (label, k) in enumerate(keys):
        b = Button(parent=panel, text=label, scale=(.07, .05), position=(x0 + i * step, -.45),
                   color=color.rgba(255, 255, 255, 70), ignore_paused=True)
        b.text_entity.scale *= .8
        b.on_click = (lambda kk=k: press(kk))
        b.key_name = k
    panel.buttons = [c for c in panel.children]
    toggle = Button(parent=camera.ui, text='KB', scale=(.06, .045), position=(-.84, .46), z=-5,
                    color=color.rgba(255, 255, 255, 90), ignore_paused=True)
    toggle.on_click = lambda: setattr(panel, 'enabled', not panel.enabled)
    panel.toggle = toggle
    return panel


def touch_controls(jump_key='space'):
    """Экранный джойстик (WASD) слева и кнопка прыжка справа. Вызывать после Ursina(). Один палец."""
    if not TOUCH:
        return None
    from ursina import Entity, Button, camera, mouse, color, held_keys, Vec2
    class Touch(Entity):
        def __init__(self):
            super().__init__(parent=camera.ui, ignore_paused=True)
            self.base = Entity(parent=self, model='circle', scale=.22, color=color.rgba(255, 255, 255, 40), position=(-.6, -.25))
            self.knob = Entity(parent=self, model='circle', scale=.09, color=color.rgba(255, 255, 255, 130), position=self.base.position)
            self.btn = Button(parent=self, text='A', scale=.13, position=(.65, -.25), color=color.rgba(255, 255, 255, 60))
        def update(self):
            for k in 'wasd': held_keys[k] = 0
            held_keys[jump_key] = 1 if (mouse.left and self.btn.hovered) else 0
            if mouse.left and mouse.x < 0 and not self.btn.hovered:
                off = Vec2(mouse.x - self.base.x, mouse.y - self.base.y)
                if off.length() > .1: off = off.normalized() * .1
                self.knob.position = (self.base.x + off.x, self.base.y + off.y)
                if off.y > .03: held_keys['w'] = 1
                if off.y < -.03: held_keys['s'] = 1
                if off.x > .03: held_keys['d'] = 1
                if off.x < -.03: held_keys['a'] = 1
            else:
                self.knob.position = self.base.position
    return Touch()


def _frames_dir(path):
    d = os.path.join(os.path.dirname(path), '_frames', os.path.splitext(os.path.basename(path))[0])
    return d if glob.glob(os.path.join(d, '*.jpg')) else None


def video_plane(path, loop=False, play=True, **kw):
    """Entity на camera.ui с видео. Если есть <папка>/_frames/<имя>/*.jpg — играет кадры
    (на Android нет ffmpeg-плагина Panda3D), иначе обычный mp4."""
    from ursina import Entity, Texture, camera, time
    kw.setdefault('parent', camera.ui); kw.setdefault('model', 'quad')
    d = _frames_dir(path)
    if d is None:
        tex = Texture(path); e = Entity(texture=tex, **kw)
        if play:
            try: tex._texture.play()
            except Exception: pass
        return e
    files = sorted(glob.glob(os.path.join(d, '*.jpg')))
    try: fps = float(open(os.path.join(d, 'fps.txt')).read())
    except Exception: fps = 15.0
    texs = [Texture(f) for f in files]
    class FramePlayer(Entity):
        t = 0.0
        def update(self):
            if not play: return
            self.t += time.dt
            i = int(self.t * fps)
            if loop: i %= len(texs)
            self.texture = texs[min(i, len(texs) - 1)]
    return FramePlayer(texture=texs[0], **kw)


# ───────────────────────── команды ─────────────────────────
VENV = '/opt/uenv'
PIP = 'ursina panda3d panda3d-gltf panda3d-simplepbr numpy pillow'


def _sh(cmd):
    print('$', cmd); subprocess.run(cmd, shell=True, check=True)


def _proot(cmd, extra=''):
    root = os.getcwd()
    _sh(f'proot-distro login ubuntu {extra} --bind "{root}:/app" -- bash -c {_q(cmd)}')


def _q(s):
    return "'" + s.replace("'", "'\"'\"'") + "'"


def cmd_videos(fps_big=25):
    """Все *.mp4 проекта -> jpg-кадры в <папка видео>/_frames/<имя>/ (нужен ffmpeg)."""
    light = {'win': (640, 15), 'pomexi': (480, 12)}
    for mp4 in sorted(glob.glob('**/*.mp4', recursive=True)):
        if '_frames' in mp4 or mp4.startswith(('dist', 'build', '.port_backup')):
            continue
        stem = os.path.splitext(os.path.basename(mp4))[0]
        w, fps = light.get(stem, (960, fps_big))
        d = os.path.join(os.path.dirname(mp4), '_frames', stem); os.makedirs(d, exist_ok=True)
        _sh(f'ffmpeg -y -loglevel error -i "{mp4}" -vf fps={fps},scale={w}:-2 -q:v 5 "{d}/%04d.jpg"')
        open(f'{d}/fps.txt', 'w').write(str(fps))
        print(mp4, '->', len(os.listdir(d)) - 1, 'кадров')


def cmd_setup():
    if not shutil.which('pkg'):
        sys.exit('Это нужно запускать в Termux.')
    if '--force' not in sys.argv and shutil.which('proot-distro') and _ubuntu_ready():
        print('Окружение уже установлено (Ubuntu + пакеты). Интернет не нужен: python ursina_mobile.py auto\n'
              '(переустановить принудительно: python ursina_mobile.py setup --force)')
        return
    _sh('pkg update -y && pkg upgrade -y && pkg install -y x11-repo')
    _sh('pkg install -y termux-x11-nightly proot-distro virglrenderer-android pulseaudio')
    _sh('proot-distro install ubuntu || true')
    _proot('apt update && apt install -y python3 python3-pip python3-venv ffmpeg '
           'libgl1 libglx-mesa0 libgl1-mesa-dri libopenal1 libpulse0 && '
           f'python3 -m venv {VENV} && {VENV}/bin/pip install -U pip && {VENV}/bin/pip install {PIP} && '
           f'cd /app && {VENV}/bin/python ursina_mobile.py videos')
    print('\nГотово. Поставь APK Termux:X11 и запусти: python ursina_mobile.py run')


PIP_NAMES = {'PIL': 'pillow', 'cv2': 'opencv-python', 'yaml': 'pyyaml', 'sklearn': 'scikit-learn', 'bs4': 'beautifulsoup4',
             'dotenv': 'python-dotenv', 'serial': 'pyserial', 'OpenGL': 'PyOpenGL', 'Crypto': 'pycryptodome',
             'skimage': 'scikit-image', 'attr': 'attrs', 'dateutil': 'python-dateutil', 'jwt': 'pyjwt'}
HAVE_MODULES = {'ursina', 'panda3d', 'direct', 'panda3d_gltf', 'simplepbr', 'pyperclip', 'screeninfo', 'PIL', 'numpy', 'packaging'}
WIN_ONLY = {'win32api', 'win32con', 'win32gui', 'win32com', 'winreg', 'msvcrt', 'winsound', '_winapi', 'pywintypes',
            'keyboard', 'tkinter', 'pythoncom', 'wmi', 'comtypes'}


def third_party_imports(root='.'):
    """Сторонние модули, которые импортирует проект (без stdlib, своих файлов, Windows-only). -> (to_install, windows_only)"""
    import ast, warnings
    local, found = set(), set()
    for r, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        local.update(dirs)
        for f in files:
            if f.endswith('.py'):
                local.add(f[:-3])
    for r, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if not f.endswith('.py') or f == os.path.basename(__file__):
                continue
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore')
                    tree = ast.parse(open(os.path.join(r, f), encoding='utf-8', errors='replace').read())
            except SyntaxError:
                continue
            for n in ast.walk(tree):
                if isinstance(n, ast.Import):
                    found.update(a.name.split('.')[0] for a in n.names)
                elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
                    found.add(n.module.split('.')[0])
    std = set(getattr(sys, 'stdlib_module_names', ())) | {'__future__'}
    third = {n for n in found if n not in std and n not in local}
    return sorted(third - HAVE_MODULES - WIN_ONLY), sorted(third & WIN_ONLY)


def _install_missing():
    """Проверить в Ubuntu, каких модулей не хватает, и доставить через pip (если есть интернет)."""
    cands, winonly = third_party_imports('.')
    for w in winonly:
        print(f'! модуль {w} — только Windows/GUI, на телефоне не заработает')
    if not cands:
        return
    code = ("import importlib.util as u\nprint(' '.join(n for n in %r if u.find_spec(n) is None))" % cands)
    r = subprocess.run(['proot-distro', 'login', 'ubuntu', '--', f'{VENV}/bin/python', '-c', code],
                       capture_output=True, text=True)
    missing = (r.stdout.strip().splitlines() or [''])[-1].split()
    if not missing:
        return
    pips = [PIP_NAMES.get(m, m) for m in missing]
    print('Не хватает модулей:', ', '.join(pips), '— ставлю через pip (нужен интернет)')
    r = subprocess.run(['proot-distro', 'login', 'ubuntu', '--', f'{VENV}/bin/pip', 'install', '--retries', '1',
                        '--timeout', '8', *pips])
    if r.returncode:
        print('! Не получилось (нет интернета?). Позже с сетью выполни:\n'
              f'  proot-distro login ubuntu -- {VENV}/bin/pip install ' + ' '.join(pips))


def _missing_frames():
    out = []
    for mp4 in glob.glob('**/*.mp4', recursive=True):
        if '_frames' in mp4 or mp4.startswith(('dist', 'build', '.port_backup')):
            continue
        d = os.path.join(os.path.dirname(mp4), '_frames', os.path.splitext(os.path.basename(mp4))[0])
        if not glob.glob(os.path.join(d, '*.jpg')):
            out.append(mp4)
    return out


def _ensure_ready():
    """Доустановить libpulse0 (звук) и нарезать видео, если ещё не сделано."""
    cmd = ('dpkg -s libpulse0 >/dev/null 2>&1 || (apt-get update && apt-get install -y libpulse0)')
    if _missing_frames():
        cmd += f'; cd /app && {VENV}/bin/python ursina_mobile.py videos'
    _proot(cmd)
    _install_missing()


def cmd_run(main='main.py'):
    for p in ('termux.x11', 'virgl_test_server'):
        subprocess.run(['pkill', '-f', p], stderr=subprocess.DEVNULL)
    subprocess.run('pulseaudio -k', shell=True, stderr=subprocess.DEVNULL)
    subprocess.run('pulseaudio --start --exit-idle-time=-1 --load="module-sles-sink" '
                   '--load="module-native-protocol-tcp auth-ip-acl=127.0.0.1 auth-anonymous=1"',
                   shell=True, stderr=subprocess.DEVNULL)
    _ensure_ready()
    subprocess.Popen('termux-x11 :0', shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.Popen('virgl_test_server_android', shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run('sleep 2; am start --user 0 -n com.termux.x11/com.termux.x11.MainActivity',
                   shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    env = ('DISPLAY=:0 GALLIUM_DRIVER=virpipe MESA_GL_VERSION_OVERRIDE=4.3 '
           'MESA_GLSL_VERSION_OVERRIDE=430 PULSE_SERVER=127.0.0.1 URSINA_TOUCH=1 PYTHONPATH=/app')
    _proot(f'cd /app && env {env} {VENV}/bin/python {main}', extra='--shared-tmp')


APK_SETUP = """from setuptools import setup
setup(name='{name}', version='1.0.0', options={{
    'build_apps': {{
        'application_id': 'org.ursina.{ident}',
        'android_version_code': 1,
        'android_abis': {abis},
        'gui_apps': {{'{name}': 'android_entry.py'}},
        'platforms': ['android'],
        'plugins': ['pandagles2', 'pandagles', 'p3openal_audio'],       # GLES, не pandagl
        'include_patterns': ['**/*.py', 'assets/**/*', 'fonts/**/*', 'images/**/*', 'sounds/**/*',
                             'credits/**/*', '**/_frames/**/*', 'ursina/**/*', 'ursina_build.txt'],
        'exclude_patterns': ['**/*.bbmodel', '**/*.mp4', '**/*.prc', 'build/**', 'dist/**', '.port_backup/**',
                             'android_wheels/**', '**/__pycache__/**'],
        'requirements_path': 'requirements-android.txt',
    }},
    'bdist_apps': {{'signing_certificate': 'cert.pem', 'signing_private_key': 'private.pem'}},
}})
"""
ANDROID_ENTRY = """\"\"\"Точка входа Android-сборки (gui_apps в setup.py).

1) Показывает traceback прямо на экране, если игра упала при старте (adb не нужен).
2) Всегда завершает процесс (os._exit): deploy-stub Panda3D при каждом запуске android_main
   сдвигает свой blobinfo прямо в памяти, и повторный запуск в живом процессе даёт SIGSEGV в strlen.
\"\"\"
import os
import sys
import traceback
import builtins


def _show(text):
    try:
        from panda3d.core import TextNode, loadPrcFileData
        b = getattr(builtins, 'base', None)       # окно Ursina, если успело создаться
        if b is None:
            loadPrcFileData('', 'load-display pandagles2\\naux-display pandagles')
            from direct.showbase.ShowBase import ShowBase
            b = ShowBase()
        tn = TextNode('crash')
        tn.setText(text)
        tn.setWordwrap(38)
        tn.setTextColor(1, 0.5, 0.5, 1)
        np = b.aspect2d.attachNewNode(tn)
        np.setScale(0.045)
        np.setPos(-1.0, 0, 0.9)
        b.setBackgroundColor(0, 0, 0)
        b.run()                                    # держим экран, пока пользователь не закроет приложение
    except BaseException:
        traceback.print_exc()


def _run():
    try:
        import ursina_mobile  # noqa: F401  рабочая папка Android и распаковка assets ДО импорта ursina
        import {mod}  # noqa: F401  игра стартует при импорте (app.run() в конце)
    except SystemExit:
        pass
    except BaseException:
        text = traceback.format_exc()
        print(text, file=sys.stderr, flush=True)
        _show(text[-2500:])


_run()
sys.stdout.flush()
sys.stderr.flush()
os._exit(0)
"""
ABI_MAP = {'arm64': 'arm64-v8a', 'armv7a': 'armeabi-v7a', 'x86_64': 'x86_64', 'x86': 'x86'}
APK_WHEEL_URL = 'https://rdb.name/panda3d-1.11.0-cp313-cp313-android_{}.whl'
BUNDLETOOL = 'https://github.com/google/bundletool/releases/download/1.15.6/bundletool-all-1.15.6.jar'
APK_YML = """name: Build Android (experimental)
on: workflow_dispatch
jobs:
  android:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {{ python-version: '3.13' }}
      - run: sudo apt-get install -y ffmpeg && python ursina_mobile.py videos
      - run: python ursina_mobile.py apk-build
      - uses: actions/upload-artifact@v4
        with: {{ name: android, path: "dist/*" }}
"""
VENDOR = ['ursina==8.3.0', 'sswg==4.3.0']


def cmd_apk_init(args=()):
    """Создаёт НЕДОСТАЮЩИЕ файлы сборки: setup.py, android_entry.py, requirements-android.txt, .github/workflows/android.yml.
    Существующие не трогает (твои правки целы); --force перезаписывает.
    apk-init [main.py] [--all-abis] [--force]   (по умолчанию только arm64-v8a: подходит почти всем телефонам)"""
    args = list(args)
    all_abis, force = '--all-abis' in args, '--force' in args
    main = ([a for a in args if not a.startswith('--')] or ['main.py'])[0]
    name = os.path.basename(os.getcwd()).replace('-', '_') or 'Game'
    ident = ''.join(c for c in name.lower() if c.isalnum()) or 'game'
    abis = [ABI_MAP[k] for k in (ABI_MAP if all_abis else ['arm64'])]
    files = {
        'setup.py': APK_SETUP.format(name=name, ident=ident, abis=abis),
        'android_entry.py': ANDROID_ENTRY.replace('{mod}', os.path.splitext(main)[0]),
        'requirements-android.txt': '\n'.join(['-f android_wheels', 'panda3d', 'panda3d-gltf', 'panda3d-simplepbr']) + '\n',
        '.github/workflows/android.yml': APK_YML.format(),
    }
    for path, text in files.items():
        if os.path.exists(path) and not force:
            print('  уже есть, не трогаю:', path)
            continue
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        open(path, 'w', encoding='utf-8').write(text)
        print('  создан:', path)
    print('ABI:', ', '.join(abis), '| Локально (ПК, Python 3.13):  python ursina_mobile.py apk-build')


def _vendor_ursina():
    """Кладёт исходники ursina и sswg рядом с main.py (чисто-питоновые, без зависимостей).
    Через requirements pip тянет pillow, для которого нет колеса android_arm64 -> pip download падает."""
    if os.path.isdir('ursina') and os.path.isfile('sswg.py'):
        return
    tmp = tempfile.mkdtemp()
    _sh(f'"{sys.executable}" -m pip download --no-deps --only-binary :all: -d "{tmp}" ' + ' '.join(VENDOR))
    for whl in glob.glob(os.path.join(tmp, '*.whl')):
        with zipfile.ZipFile(whl) as z:
            for n in z.namelist():
                if '.dist-info/' not in n:      # ursina/ (пакет) и sswg.py (один модуль)
                    z.extract(n, '.')
    shutil.rmtree(tmp, ignore_errors=True)


def cmd_apk_build():
    """Локальная сборка Android: нужен ПК (Linux/macOS/WSL), Python 3.13, Java 17+.
    На выходе dist/*.aab (+ dist/app-universal.apk, если есть bundletool/Java)."""
    import re, time, urllib.request
    if sys.version_info[:2] != (3, 13):
        sys.exit('Нужен Python 3.13: колёса Panda3D для Android собраны под cp313 (у тебя %d.%d).' % sys.version_info[:2])
    if not os.path.exists('setup.py') or not os.path.exists('android_entry.py'):
        cmd_apk_init()
    abis = re.findall(r"'([\w-]+)'", (re.search(r"'android_abis': \[(.*?)\]", open('setup.py').read()) or [None, "'arm64-v8a'"])[1])
    os.makedirs('android_wheels', exist_ok=True)
    for key, abi in ABI_MAP.items():
        if abi not in abis:
            continue
        dst = f'android_wheels/panda3d-1.11.0-cp313-cp313-android_{key}.whl'
        if not os.path.exists(dst):
            print('скачиваю', dst); urllib.request.urlretrieve(APK_WHEEL_URL.format(key), dst)
    _vendor_ursina()
    open('ursina_build.txt', 'w').write(str(int(time.time())))   # номер сборки: по нему на телефоне обновляются assets
    _sh(f'"{sys.executable}" -m pip install -U setuptools protobuf')   # protobuf нужен direct.dist (сборка aab) в Panda3D
    _sh(f'"{sys.executable}" -m pip install --pre --extra-index-url https://archive.panda3d.org/ panda3d')
    if not os.path.exists('cert.pem') and shutil.which('openssl'):
        _sh('openssl req -x509 -newkey rsa:2048 -keyout private.pem -out cert.pem -days 10000 -nodes -subj "/CN=ursina"')
    _sh(f'"{sys.executable}" -O setup.py bdist_apps')     # -O: обход assert про .egg в Panda3D
    aab = sorted(glob.glob('dist/*.aab'))
    print('AAB:', aab)
    if aab and shutil.which('java') and shutil.which('keytool'):
        jar = 'bundletool.jar'
        if not os.path.exists(jar):
            urllib.request.urlretrieve(BUNDLETOOL, jar)
        if not os.path.exists('debug.keystore'):
            _sh('keytool -genkey -v -keystore debug.keystore -storepass android -alias androiddebugkey '
                '-keypass android -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=Android Debug,O=Android,C=US"')
        _sh(f'java -jar {jar} build-apks --bundle="{aab[0]}" --output=dist/app.apks --mode=universal --overwrite '
            '--ks=debug.keystore --ks-pass=pass:android --ks-key-alias=androiddebugkey --key-pass=pass:android')
        _sh('cd dist && unzip -o app.apks universal.apk && mv universal.apk app-universal.apk')
        print('APK для установки (adb install / файл на телефон): dist/app-universal.apk')


# ───────────────────────── авто-порт кода ─────────────────────────
SKIP_DIRS = {'.git', 'build', 'dist', 'venv', '.venv', '__pycache__', '.port_backup', 'output', '_frames', 'node_modules'}


def _calls_with(src, name, needle):
    """Позиции вызовов name( ... ), где внутри скобок есть needle. -> [(start_of_name, end_of_name_paren)]"""
    import re
    out = []
    for m in re.finditer(r'(?<![\w.])' + name + r'\(', src):
        i, depth = m.end(), 1
        while i < len(src) and depth:
            depth += {'(': 1, ')': -1}.get(src[i], 0); i += 1
        if needle in src[m.end():i]:
            out.append((m.start(), m.end()))
    return out


def _insert_import(src):
    import ast
    import re
    if re.search(r'(?m)^import ursina_mobile\s*(#.*)?$', src):
        return src
    tree = ast.parse(src); line = 0
    for n in tree.body[:2]:
        if (isinstance(n, ast.Expr) and isinstance(getattr(n, 'value', None), ast.Constant)
                and isinstance(n.value.value, str)) or (isinstance(n, ast.ImportFrom) and n.module == '__future__'):
            line = n.end_lineno
    lines = src.split('\n')
    lines.insert(line, 'import ursina_mobile  # авто-порт: заглушки, видео, тач, шейдеры GLES')
    return '\n'.join(lines)


def _fix_paths(src):
    """Windows-пути в строках ('a\\\\b', f"x\\\\{y}", r'a\\b') -> 'a/b'. Не трогает регулярки и '\\\\n'.
    -> (новый код, число исправленных литералов)"""
    import ast, re, warnings
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        try:
            tree = ast.parse(src)
        except SyntaxError:
            return src, 0
    sb = src.encode('utf-8'); starts = [0]
    for ln in sb.split(b'\n')[:-1]:
        starts.append(starts[-1] + len(ln) + 1)
    off = lambda l, c: starts[l - 1] + c
    spans, skip = [], set()
    for n in ast.walk(tree):
        if id(n) in skip:
            continue
        if isinstance(n, ast.JoinedStr):
            skip.update(id(c) for c in ast.walk(n) if c is not n)
        elif not (isinstance(n, ast.Constant) and isinstance(n.value, str)):
            continue
        spans.append((off(n.lineno, n.col_offset), off(n.end_lineno, n.end_col_offset)))

    def tr(t):
        m = re.match(r'(?is)^([a-z]*)(\'\'\'|"""|\'|")', t)
        if not m or re.search(r'[+*?^|]', t) or '\\' not in t:
            return t
        if 'r' in m.group(1).lower():
            return re.sub(r'(?<=[\w}])\\(?=[\w{.])', '/', t)
        t = re.sub(r'(?<=[\w}\)\]])\\\\(?=[\w{.])', '/', t)             # слово\\слово
        t = re.sub(r'(?<=[\'"])\\\\(?=\w{3,})', '/', t)                    # '\\mods'
        return re.sub(r'(?<=[\w}\)\]\'"])\\(?![\\nrtabfvxuUN0-7\'"\n])(?=[\w{.])', '/', t)  # '\S' (невалидный escape)

    out, last, changed = [], 0, 0
    for a, b in sorted(spans):
        if a < last:
            continue
        t = sb[a:b].decode('utf-8'); n = tr(t)
        if n != t:
            out.append(sb[last:a]); out.append(n.encode('utf-8')); last = b; changed += 1
    if not changed:
        return src, 0
    out.append(sb[last:]); new = b''.join(out).decode('utf-8')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore'); ast.parse(new)
    except SyntaxError:
        return src, 0
    return new, changed


def _port_source(src, touch=False, is_entry=False, keys=True, keylist=None):
    import ast, re
    notes = []
    new, nfix = _fix_paths(src)
    if nfix: notes.append(f'пути Windows \\\\ -> / x{nfix}')
    # mp4 -> video_texture
    for st, en in reversed(_calls_with(new, 'Texture', '.mp4')):
        new = new[:st] + 'ursina_mobile.video_texture(' + new[en:]
        notes.append('Texture(*.mp4) -> video_texture')
    new, n = re.subn(r'([\w.\[\]]+)\._texture\.play\(\)', r'ursina_mobile.play_video(\1)', new)
    if n: notes.append(f'._texture.play() x{n}')
    new, n = re.subn(r'\bmouse\.velocity\b', 'ursina_mobile.mouse_velocity()', new)
    if n: notes.append(f'mouse.velocity x{n}')
    if is_entry and keys and keylist and re.search(r'(?m)^\s*\w+\.virtual_keys\(.*\)\s*$', new):
        upd = re.sub(r'(?m)^(\s*)(\w+)\.virtual_keys\(.*\)[ \t]*$',
                     lambda m: '%s%s.virtual_keys(%r)' % (m.group(1), m.group(2), keylist), new)
        if upd != new:
            new = upd; notes.append('virtual_keys: обновлён список клавиш')
    if is_entry:
        for flag, call, label in ((touch, 'ursina_mobile.touch_controls()', 'touch_controls()'),
                                  (keys and keylist != [], 'ursina_mobile.virtual_keys(%s)' % (repr(keylist) if keylist else ''), 'virtual_keys(%s)' % ', '.join(keylist or []))):
            if flag and call not in new and not (keylist and re.search(r'\.virtual_keys\(', new)):
                try:
                    for nd in ast.walk(ast.parse(new)):
                        if (isinstance(nd, ast.Assign) and isinstance(nd.value, ast.Call)
                                and getattr(nd.value.func, 'id', '') == 'Ursina'):
                            ls = new.split('\n'); ls.insert(nd.end_lineno, ' ' * nd.col_offset + call)
                            new = '\n'.join(ls); notes.append(label + ' после Ursina()'); break
                except SyntaxError:
                    pass
    if new != src or (is_entry and 'import ursina_mobile' not in src) or re.search(r'\bursina_mobile\.', new):
        new = _insert_import(new)
    return new, sorted(set(notes))


def cmd_port(args):
    import difflib, re
    touch, dry, keys = '--touch' in args, '--dry' in args, '--no-keys' not in args
    args = [a for a in args if not a.startswith('--')]
    entry = args[0] if args else ('main.py' if os.path.exists('main.py') else None)
    if entry is None:
        for f in sorted(glob.glob('*.py')):
            if re.search(r'\bUrsina\(', open(f, encoding='utf-8', errors='ignore').read()):
                entry = f; break
    if entry is None or not os.path.exists(entry):
        sys.exit('Не нашёл главный файл (с Ursina(...)). Укажи: port main.py')
    me = os.path.basename(__file__)
    keylist = cmd_keys(exclude_wasd=touch and '--wasd' not in args, entry=entry) if keys else None
    changed, warn = 0, []
    for root, dirs, files in os.walk('.'):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if not f.endswith('.py') or f == me:
                continue
            p = os.path.join(root, f); src = open(p, encoding='utf-8', errors='replace').read()
            try:
                new, notes = _port_source(src, touch, os.path.normpath(p) == os.path.normpath(entry), keys, keylist)
            except SyntaxError as e:
                warn.append(f'{p}: пропущен (синтаксис: {e.msg})'); continue
            for pat, msg in ((r'os\.system|subprocess|keyboard|tkinter|os\.startfile|windll|winsound|msvcrt|winreg', 'внешние программы/tk/keyboard/Windows API не работают на Android'),
                             (r'open\([^)]*\bw', 'запись файлов: assets на Android read-only, пиши через ursina_mobile.writable_dir()')):
                if re.search(pat, src): warn.append(f'{p}: {msg}')
            if new != src:
                changed += 1
                print(f'* {p}: ' + (', '.join(notes) or 'import ursina_mobile'))
                if dry:
                    print(''.join(list(difflib.unified_diff(src.splitlines(True), new.splitlines(True), p, p))[:40]))
                else:
                    bk = os.path.join('.port_backup', p)
                    if not os.path.exists(bk):
                        os.makedirs(os.path.dirname(bk), exist_ok=True); open(bk, 'w', encoding='utf-8').write(src)
                    open(p, 'w', encoding='utf-8').write(new)
    print(f'\nИзменено файлов: {changed}' + (' (dry-run, ничего не записано)' if dry else ', оригиналы в .port_backup/'))
    for w in sorted(set(warn)):
        print('! ' + w)
    return entry


KEY_ORDER = ['escape', 'enter', 'space', 'shift', 'control', 'alt', 'right mouse', 'tab', 'backspace',
             'up arrow', 'down arrow', 'left arrow', 'right arrow']
SKIP_KEY = ('gamepad', 'scroll', 'touch', 'left mouse', 'middle mouse')
WASD = ('w', 'a', 's', 'd')


def _norm_key(k):
    if not isinstance(k, str) or not k or any(x in k for x in SKIP_KEY):
        return None
    if k.startswith('right mouse'):
        return 'right mouse'
    if 'mouse' in k:
        return None
    for suf in (' up', ' hold', ' double'):
        if k.endswith(suf):
            k = k[:-len(suf)]
    if not k.isascii():                       # 'а', 'ё' — кириллические дубли латинских клавиш
        return None
    if len(k) == 1 and k.isalpha():
        k = k.lower()                         # клавиши Ursina — в нижнем регистре
    return k if (k in LABELS or len(k) == 1 or (k[0] == 'f' and k[1:].isdigit())) else None


def _find_entry(arg=None):
    import re
    if arg and os.path.exists(arg):
        return arg
    if os.path.exists('main.py'):
        return 'main.py'
    for f in sorted(glob.glob('*.py')):
        if re.search(r'\bUrsina\(', open(f, encoding='utf-8', errors='ignore').read()):
            return f
    return None


def _reachable(root, entry):
    """Файлы проекта, достижимые по импортам от главного (server.py, утилиты и т.п. не считаем)."""
    import ast, warnings
    mods = {}
    for r, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for f in sorted(files):
            if f.endswith('.py'):
                mods.setdefault(f[:-3], os.path.normpath(os.path.join(r, f)))
    seen, stack = set(), [os.path.normpath(entry)]
    while stack:
        p = stack.pop()
        if p in seen or not os.path.exists(p):
            continue
        seen.add(p)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                tree = ast.parse(open(p, encoding='utf-8', errors='replace').read())
        except SyntaxError:
            continue
        for n in ast.walk(tree):
            names = []
            if isinstance(n, ast.Import):
                names = [a.name.split('.')[0] for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                names = [n.module.split('.')[0]] if (n.module and n.level == 0) else [a.name for a in n.names]
            stack.extend(mods[x] for x in names if x in mods)
    return seen


def analyze_keys(root='.', max_keys=24, entry=None, exclude=()):
    """Клавиши, которые игра реально использует: key == 'x', key in (...), held_keys['x'].
    Берутся только файлы, достижимые от главного; код внутри `if ...DEBUG...`, функций/классов с
    debug/editor в имени пропускается. -> (клавиши, только-отладочные, где найдено {клавиша: [файл:строка]})"""
    import ast, collections, warnings
    used, dbg, where = collections.Counter(), set(), collections.defaultdict(list)
    cur = ['']

    def consts(n):
        if isinstance(n, ast.Constant): return [n.value]
        if isinstance(n, (ast.Tuple, ast.List, ast.Set)): return [c for e in n.elts for c in consts(e)]
        return []

    def is_key_name(n):
        return (isinstance(n, ast.Name) and n.id in ('key', 'keys')) or \
               (isinstance(n, ast.Attribute) and n.attr == 'key')

    def visit(n, in_debug):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and \
                any(w in n.name.lower() for w in ('debug', 'editor', 'freecam', 'free_cam', 'devtool')):
            in_debug = True
        found = []
        if isinstance(n, ast.Compare) and (is_key_name(n.left) or any(is_key_name(c) for c in n.comparators)):
            for part in [n.left] + n.comparators:
                found += consts(part)
        elif isinstance(n, ast.Subscript) and 'held_keys' in ast.dump(n.value):
            found += consts(n.slice)
        for f in found:
            k = _norm_key(f)
            if k:
                if in_debug: dbg.add(k)
                else:
                    used.update([k])
                    if len(where[k]) < 3: where[k].append(f'{cur[0]}:{n.lineno}')
        if isinstance(n, ast.If):
            dbg_test = 'debug' in ast.unparse(n.test).lower()
            visit(n.test, in_debug)
            for c in n.body: visit(c, in_debug or dbg_test)
            for c in n.orelse: visit(c, in_debug)
            return
        for c in ast.iter_child_nodes(n):
            visit(c, in_debug)

    files = _reachable(root, entry) if entry else None
    for r, dirs, fs in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in fs:
            p = os.path.normpath(os.path.join(r, f))
            if not f.endswith('.py') or f == os.path.basename(__file__) or (files is not None and p not in files):
                continue
            cur[0] = p
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore')
                    visit(ast.parse(open(p, encoding='utf-8', errors='replace').read()), False)
            except SyntaxError:
                pass

    def rank(k):
        if k in KEY_ORDER: return (0, KEY_ORDER.index(k), '')
        if k.isdigit(): return (1, 0, k)
        return (2, -used[k], k)
    keys = [k for k in sorted(used, key=rank) if k not in exclude][:max_keys]
    return keys, sorted(dbg - set(used)), where


def cmd_keys(args=(), exclude_wasd=None, entry=None):
    argv = list(args) if args else sys.argv[2:]
    touch = exclude_wasd if exclude_wasd is not None else '--touch' in argv
    if '--wasd' in argv:
        touch = False                      # WASD кнопками вместо джойстика
    entry = entry or _find_entry()
    keys, dbg, where = analyze_keys('.', entry=entry, exclude=WASD if touch else ())
    print('Игра использует клавиши:', ', '.join(label_for(k) for k in keys) or '— (не найдены)')
    if touch:
        print('(WASD закрывает экранный джойстик)')
    if dbg:
        print('Только отладочные (кнопок не будет):', ', '.join(label_for(k) for k in dbg))
    if '--why' in argv:
        for k in keys:
            print(f'  {label_for(k):4} {", ".join(where[k])}')
    return keys


def _ubuntu_ready():
    r = subprocess.run(f'proot-distro login ubuntu -- test -x {VENV}/bin/python', shell=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return r.returncode == 0


def cmd_auto(args):
    if not shutil.which('pkg'):
        sys.exit('auto запускается в Termux.')
    if not _ubuntu_ready():
        print('== 1/3 Установка окружения (один раз) =='); cmd_setup()
    print('== 2/3 Порт кода ==')
    entry = cmd_port([a for a in args if a.startswith('--')] + [a for a in args if not a.startswith('--')][:1])
    if not os.path.isdir(os.path.join(os.getcwd(), '.port_backup')) or glob.glob('**/*.mp4', recursive=True):
        _proot(f'cd /app && {VENV}/bin/python ursina_mobile.py videos')
    print('== 3/3 Запуск =='); cmd_run(entry)


def _main():
    import warnings; warnings.simplefilter('ignore', SyntaxWarning)
    a = sys.argv[1:]
    c = a[0] if a else ''
    if c == 'setup': cmd_setup()
    elif c == 'run': cmd_run(*a[1:2])
    elif c == 'videos': cmd_videos()
    elif c == 'port': cmd_port(a[1:])
    elif c == 'keys': cmd_keys(a[1:])
    elif c == 'auto': cmd_auto(a[1:])
    elif c == 'apk-init': cmd_apk_init(a[1:])
    elif c == 'apk-build': cmd_apk_build()
    else: print(__doc__)


if __name__ == '__main__':
    _main()