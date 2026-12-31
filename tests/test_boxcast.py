from ursina import Entity, Ursina, Vec3, boxcast
from ursina.ursinastuff import _test


def test_boxcast_does_not_depend_on_previous_boxcast():
    app = Ursina(window_type='none')
    beside = Entity(model='cube', collider='box', scale=.1, position=(.4, -1, 0))
    in_front = Entity(model='cube', collider='box', scale=.1, position=(0, -1, .4))
    passed = True
    # 1 wide and .2 deep, so it should only reach the one beside it
    for previous_direction in (Vec3.down, Vec3.right, Vec3.forward, Vec3.left, Vec3(1, 1, 1)):
        boxcast(Vec3(0, 0, 0), previous_direction, distance=2)
        hit_info = boxcast(Vec3(0, 0, 0), Vec3.down, distance=2, thickness=(1, .2))
        passed &= _test(beside in hit_info.entities)
        passed &= _test(in_front not in hit_info.entities)

    # it shouldn't keep pointing right when cast to the left afterwards
    left_block = Entity(model='cube', collider='box', scale=.1, position=(-1, 0, 0))
    boxcast(Vec3(0, 0, 0), Vec3.right, distance=2)
    passed &= _test(left_block in boxcast(Vec3(0, 0, 0), Vec3.left, distance=2).entities)

    # rounding errors shouldn't turn the box when it's cast straight down
    for almost_down in (Entity(rotation_z=360).down, Entity(rotation_z=180).up, Vec3(.01, -1, 0)):
        hit_info = boxcast(Vec3(0, 0, 0), almost_down, distance=2, thickness=(1, .2))
        passed &= _test(beside in hit_info.entities)
        passed &= _test(in_front not in hit_info.entities)

    # the box should stay level when it's cast along a slope
    beside.position = (1, -1, .4)
    in_front.enabled = False
    passed &= _test(boxcast(Vec3(0, 0, 0), Vec3(1, -1, 0), distance=2, thickness=(1, .2)).hit)
    app.destroy()
    assert passed


if __name__ == '__main__':
    test_boxcast_does_not_depend_on_previous_boxcast()
