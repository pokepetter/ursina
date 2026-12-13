from ursina import mobile
from ursina.ursinastuff import _test


def test_label_for():
    passed = _test(mobile.label_for('up arrow') == 'UP')
    passed &= _test(mobile.label_for('right mouse') == 'RMB')
    passed &= _test(mobile.label_for('a') == 'A')
    assert passed


def test_key_layout_adapts_to_aspect_ratio():
    landscape = mobile._key_layout(8, 16 / 9)
    portrait = mobile._key_layout(8, 9 / 16)

    assert landscape['rows'] == 1
    assert portrait['rows'] > landscape['rows']
    assert len(landscape['positions']) == 8
    assert len(portrait['positions']) == 8


def test_key_layout_buttons_fit_and_do_not_overlap():
    for n_keys in (1, 4, 8, 11, 20, 24, 30):
        for aspect in (9 / 16, 16 / 9):
            layout = mobile._key_layout(n_keys, aspect)
            positions = layout['positions']
            assert len(positions) == n_keys

            rects = []
            for x, y, width, height in positions:
                left, right = x - width / 2, x + width / 2
                bottom, top = y - height / 2, y + height / 2
                assert -aspect / 2 <= left < right <= aspect / 2
                assert -.5 <= bottom < top <= -.5 + layout['height']
                rects.append((left, right, bottom, top))

            for i, a in enumerate(rects):
                for b in rects[i + 1:]:
                    overlap_x = a[0] < b[1] and b[0] < a[1]
                    overlap_y = a[2] < b[3] and b[2] < a[3]
                    assert not (overlap_x and overlap_y)


def test_key_layout_empty_and_invalid_inputs():
    assert mobile._key_layout(0, 16 / 9)['positions'] == []

    for args in ((-1, 16 / 9), (1, 0), (1, 16 / 9, 0)):
        try:
            mobile._key_layout(*args)
        except ValueError:
            pass
        else:
            raise AssertionError(f'expected ValueError for {args}')



def test_touch_controls_fit_portrait_and_landscape():
    for aspect in (.3, 9 / 16, 1, 16 / 9):
        layout = mobile._touch_control_layout(aspect)
        joystick_x = layout['joystick_position'][0]
        jump_x = layout['jump_position'][0]
        joystick_half_width = layout['joystick_scale'] / 2
        jump_half_width = layout['jump_scale'] / 2

        assert joystick_x - joystick_half_width >= -aspect / 2
        assert jump_x + jump_half_width <= aspect / 2
        assert joystick_x + joystick_half_width < jump_x - jump_half_width


def test_disabled_by_default_is_noop():
    mobile.enabled = False
    assert mobile.virtual_keys(['escape']) is None
    assert mobile.touch_controls() is None


if __name__ == '__main__':
    test_label_for()
    test_key_layout_adapts_to_aspect_ratio()
    test_key_layout_buttons_fit_and_do_not_overlap()
    test_key_layout_empty_and_invalid_inputs()
    test_touch_controls_fit_portrait_and_landscape()
    test_disabled_by_default_is_noop()
    print('passed')
