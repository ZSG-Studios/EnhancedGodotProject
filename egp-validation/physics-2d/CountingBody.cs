using Godot;

// A RigidBody2D that counts its _IntegrateForces calls (P3). In its own file so Godot gives it a script path.
public partial class CountingBody : RigidBody2D
{
    public int Integrations;

    public override void _IntegrateForces(PhysicsDirectBodyState2D state) => Integrations++;
}
