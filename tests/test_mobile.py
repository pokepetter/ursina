from ursina import mobile
from ursina.ursinastuff import _test


def test_label_for():
    passed = _test(mobile.label_for('up arrow') == 'UP')
    passed &= _test(mobile.label_for('right mouse') == 'RMB')
    passed &= _test(mobile.label_for('a') == 'A')
    assert passed


def test_strip_layout_rows():
    passed = _test(mobile.strip_layout(8)['rows'] == 1)
    passed &= _test(mobile.strip_layout(12)['rows'] == 1)
    passed &= _test(mobile.strip_layout(13)['rows'] == 2)
    passed &= _test(mobile.strip_layout(24)['rows'] == 2)
    passed &= _test(mobile.strip_layout(25)['rows'] == 3)
    passed &= _test(mobile.strip_layout(24)['s'] > mobile.strip_layout(8)['s'])    # more rows -> taller bar
    assert passed


def test_strip_layout_buttons_fit_and_do_not_overlap():
    passed = True
    for n in (1, 4, 10, 11, 20, 24, 30):
        layout = mobile.strip_layout(n)
        rects = layout['rects']
        passed &= _test(len(rects) == n)
        for xl, xr, zb, zt in rects:
            passed &= _test(-1 <= xl < xr <= 1 and -layout['hs'] / 2 <= zb < zt <= layout['hs'] / 2)
        for i, a in enumerate(rects):
            for b in rects[i + 1:]:
                overlap_x = a[0] < b[1] and b[0] < a[1]
                overlap_z = a[2] < b[3] and b[2] < a[3]
                passed &= _test(not (overlap_x and overlap_z))
    assert passed


def test_strip_hit():
    layout = mobile.strip_layout(12)
    passed = True
    for i, (xl, xr, zb, zt) in enumerate(layout['rects']):
        fx = (xl + xr) / 2
        fy = 1 - layout['s'] + (layout['hs'] / 2 - (zb + zt) / 2) / layout['hs'] * layout['s']
        passed &= _test(mobile.strip_hit(layout, fx, fy) == i)
    passed &= _test(mobile.strip_hit(layout, 0, .5) is None)                # a tap on the game view
    assert passed


def test_disabled_by_default_is_noop():
    mobile.enabled = False
    assert mobile.virtual_keys(['escape']) is None
    assert mobile.touch_controls() is None


if __name__ == '__main__':
    test_label_for()
    test_strip_layout_rows()
    test_strip_layout_buttons_fit_and_do_not_overlap()
    test_strip_hit()
    test_disabled_by_default_is_noop()
    print('passed')
