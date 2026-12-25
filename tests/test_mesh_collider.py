from ursina import Entity, Ursina, Vec3, destroy, raycast
from ursina.ursinastuff import _test


def test_mesh_collider_has_every_triangle():
    app = Ursina(window_type='none')
    passed = True
    # the first time a model is loaded it's a Mesh, after that it's a NodePath
    for _ in range(2):
        plane = Entity(model='plane', collider='mesh')
        passed &= _test(len(plane.collider.collision_polygons) == 2)
        for x, z in ((-.4, .2), (.4, -.2)):
            passed &= _test(raycast(Vec3(x, 1, z), Vec3(0, -1, 0)).hit)
        destroy(plane)
    app.destroy()
    assert passed


if __name__ == '__main__':
    test_mesh_collider_has_every_triangle()