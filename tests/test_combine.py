from ursina import Entity, Mesh
from ursina.scene import instance as scene
from ursina.scripts.combine import combine
from ursina.ursinastuff import _test


def test_combine_ignores_incomplete_triangle_indices():
    combine_parent = Entity(add_to_scene_entities=False)
    child = Entity(
        parent=combine_parent,
        model=Mesh(
            vertices=[
                (0, 0, 0),
                (1, 0, 0),
                (0, 1, 0),
                (1, 1, 0),
                (2, 1, 0),
            ],
            mode='line',
        ),
    )

    try:
        combined = combine(combine_parent, auto_destroy=False)
        assert _test(combined.triangles == [(0, 1, 2)])
    finally:
        scene.entities.remove(child)
        child.removeNode()
        combine_parent.removeNode()