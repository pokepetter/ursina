from panda3d.bullet import BulletBoxShape, BulletConvexHullShape, BulletRigidBodyNode, BulletWorld
from panda3d.core import NodePath

from ursina import Cone, Vec3
from ursina.physics import ConvexHullCollider
from ursina.ursinastuff import _test


def test_convex_hull_collider_shape():
    shape = ConvexHullCollider(Cone())
    assert _test(isinstance(shape, BulletConvexHullShape))
    assert _test(shape.isConvex())
    bounds = shape.getShapeBounds()
    assert _test(bounds.getRadius() > 0)


def test_convex_hull_collider_on_moving_body():
    # a MeshCollider only works for bodies that don't move, so check that a falling body with a ConvexHullCollider lands on the ground.
    world = BulletWorld()
    world.setGravity(Vec3(0, -9.81, 0))
    root = NodePath('root')

    ground = BulletRigidBodyNode('ground')
    ground.addShape(BulletBoxShape(Vec3(10, .5, 10)))
    root.attachNewNode(ground).setPos(0, -.5, 0)
    world.attachRigidBody(ground)

    body = BulletRigidBodyNode('cone')
    body.setMass(1)
    body.addShape(ConvexHullCollider(Cone()))
    body_node_path = root.attachNewNode(body)
    body_node_path.setPos(0, 3, 0)
    world.attachRigidBody(body)

    for _ in range(240):
        world.doPhysics(1/60, 1, 1/60)

    # it should rest on top of the ground, not fall through it.
    assert _test(0 < body_node_path.getY(root) < 1)
    assert _test(body.getLinearVelocity().length() < .01)


if __name__ == '__main__':
    test_convex_hull_collider_shape()
    test_convex_hull_collider_on_moving_body()
