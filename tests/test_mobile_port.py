import os
import stat

from ursina.mobile_port import auto_port


def test_auto_port_detects_keys_and_adds_controls(tmp_path):
    entry = tmp_path / 'main.py'
    original = (
        'from __future__ import annotations\n'
        'from ursina import *\n'
        'app = Ursina()\n'
        'def input(key):\n'
        "    if key == 'e':\n"
        "        print(held_keys['space'])\n"
        'def update():\n'
        '    look = mouse.velocity\n'
    )
    entry.write_text(original, encoding='utf-8')

    report = auto_port(tmp_path, touch_controls=True, virtual_keys=True)

    updated = entry.read_text(encoding='utf-8')
    assert report['changed'] == ['main.py']
    assert 'e' in report['keys']
    assert 'space' in report['keys']
    assert 'w' not in report['keys']
    assert 'from ursina import mobile as _ursina_mobile' in updated
    assert '_ursina_mobile.virtual_keys(' in updated
    assert '_ursina_mobile.touch_controls()' in updated
    assert '_ursina_mobile.mouse_velocity()' in updated
    assert 'mouse.velocity' not in updated
    assert (tmp_path / '.port_backup' / 'main.py').read_text(encoding='utf-8') == original


def test_auto_port_dry_run_does_not_write(tmp_path):
    entry = tmp_path / 'main.py'
    original = 'from ursina import *\napp = Ursina()\n'
    entry.write_text(original, encoding='utf-8')

    report = auto_port(tmp_path, virtual_keys=True, dry_run=True)

    assert report['dry_run'] is True
    assert report['changed'] == ['main.py']
    assert entry.read_text(encoding='utf-8') == original
    assert not (tmp_path / '.port_backup').exists()


def test_auto_port_requires_entry_point(tmp_path):
    try:
        auto_port(tmp_path)
    except FileNotFoundError as error:
        assert 'entry point' in str(error)
    else:
        raise AssertionError('expected FileNotFoundError')


def test_multitouch_coordinate_normalization():
    from ursina.mobile import _touch_coordinates

    assert _touch_coordinates(0, 0, 100, 200) == (0.0, 0.0)
    assert _touch_coordinates(50, 100, 100, 200) == (0.5, 0.5)
    assert _touch_coordinates(120, -5, 100, 200) == (1.0, 0.0)


def test_multitouch_coordinate_normalization_rejects_zero_size():
    from ursina.mobile import _touch_coordinates

    try:
        _touch_coordinates(10, 10, 0, 100)
    except ValueError as error:
        assert 'dimensions' in str(error)
    else:
        raise AssertionError('expected ValueError')


def test_multitouch_event_shape():
    from ursina.mobile import TouchEvent

    event = TouchEvent('begin', 42, 0.25, 0.75, 100, 300)
    assert event.type == 'begin'
    assert event.id == 42
    assert (event.x, event.y) == (0.25, 0.75)
    assert (event.pixel_x, event.pixel_y) == (100, 300)


def test_auto_port_preserves_file_permissions(tmp_path):
    if os.name == 'nt':
        return

    entry = tmp_path / 'main.py'
    entry.write_text('from ursina import *\napp = Ursina()\n', encoding='utf-8')
    entry.chmod(0o754)

    auto_port(tmp_path, virtual_keys=True)

    assert stat.S_IMODE(entry.stat().st_mode) == 0o754


def test_auto_port_does_not_rewrite_standalone_mobile_tools(tmp_path):
    entry = tmp_path / 'main.py'
    entry.write_text("from ursina import *\napp = Ursina()\n", encoding='utf-8')
    launcher = tmp_path / 'ursina_mobile.py'
    helper = tmp_path / 'ursina_mobile_port.py'
    original = "from ursina import *\napp = Ursina()\nif key == 'escape': pass\n"
    launcher.write_text(original, encoding='utf-8')
    helper.write_text(original, encoding='utf-8')

    report = auto_port(tmp_path)

    assert launcher.read_text(encoding='utf-8') == original
    assert helper.read_text(encoding='utf-8') == original
    assert 'escape' not in report['keys']


def test_auto_port_uses_explicit_key_list(tmp_path):
    entry = tmp_path / 'main.py'
    entry.write_text('from ursina import *\napp = Ursina()\n', encoding='utf-8')

    report = auto_port(tmp_path, keys=['escape', 'space'], virtual_keys=True)

    updated = entry.read_text(encoding='utf-8')
    assert report['keys'] == ['escape', 'space']
    assert "_ursina_mobile.virtual_keys(['escape', 'space'])" in updated


def test_auto_port_does_not_add_virtual_keys_by_default(tmp_path):
    entry = tmp_path / 'main.py'
    entry.write_text("from ursina import *\\napp = Ursina()\\n", encoding='utf-8')

    report = auto_port(tmp_path)

    assert report['keys'] == []
    assert report['changed'] == []
    assert entry.read_text(encoding='utf-8') == "from ursina import *\\napp = Ursina()\\n"
