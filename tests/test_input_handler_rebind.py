from unittest.mock import patch

from ursina.input_handler import Keys, bind, rebind, rebinds, unbind
from ursina.ursinastuff import _test


def test_rebind_enum_source():
    with patch.dict(rebinds, clear=True):
        rebind(Keys.scroll_down, 's')
        assert _test(rebinds['scroll down'] == {'scroll down', 's'})
        assert _test(rebinds['scroll down hold'] == {'scroll down hold', 's hold'})
        assert _test(rebinds['scroll down up'] == {'scroll down up', 's up'})


def test_bind_enum_destination():
    with patch.dict(rebinds, clear=True):
        bind('s', Keys.left_mouse_down)
        assert _test(rebinds['s'] == {'s', 'left mouse down'})
        assert _test('left mouse up' in rebinds['s up'])
        assert _test('s hold' not in rebinds)


def test_unbind_enum_clears_string_suffixes():
    with patch.dict(rebinds, clear=True):
        bind('scroll down', 's')
        unbind(Keys.scroll_down)
        assert _test(not rebinds)


if __name__ == '__main__':
    test_rebind_enum_source()
    test_bind_enum_destination()
    test_unbind_enum_clears_string_suffixes()
