using Godot;
using System;
using System.Runtime.InteropServices;
using Environment = System.Environment;

namespace QualityAddons;

public static class Box2DCases
{
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    private delegate int ContractProbe();
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate IntPtr CreateToken();
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int TokenOwned(IntPtr token);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate void TokenAction(IntPtr token);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate void FlushQueries();

    public static void Run(Action<string, bool> check)
    {
        string path = Environment.GetEnvironmentVariable("EGP_QUALITY_BOX2D_LIBRARY")
            ?? throw new InvalidOperationException("EGP_QUALITY_BOX2D_LIBRARY must name the frozen instrumented addon");
        string platform = OS.GetName() == "Windows" ? "windows" : "linux";
        // Open the exact project copy already loaded by Godot, preserving its binding state.
        path = ProjectSettings.GlobalizePath("res://addons/gde_box2d/bin/" + platform + "/" + System.IO.Path.GetFileName(path));
        IntPtr library = NativeLibrary.Load(path);
        try
        {
            var probe = Marshal.GetDelegateForFunctionPointer<ContractProbe>(
                NativeLibrary.GetExport(library, "quality_box2d_contract_probe"));
            int result = probe();
            check("owner_thread_free_is_immediate", result >= 0 && (result & 1) != 0);
            check("foreign_thread_free_waits_for_owner", result >= 0 && (result & 2) != 0);
            check("owner_flush_drains_foreign_free", result >= 0 && (result & 4) != 0);
            check("rotated_scaled_one_way_filters_both_paths", result >= 0 && (result & 8) != 0);
            check("rotated_scaled_one_way_opposite_side_control", result >= 0 && (result & 16) != 0);
            check("unrotated_one_way_control", result >= 0 && (result & 32) != 0);
            var directions = Marshal.GetDelegateForFunctionPointer<ContractProbe>(NativeLibrary.GetExport(library, "quality_box2d_direction_probe"));
            int directionResult = directions();
            string[] labels = { "direction_default_control", "direction_positive_x", "direction_negative_x", "direction_normalized",
                "direction_rotated_scaled", "direction_reverse_y", "direction_move_constructor_and_assignment", "direction_raw_growth",
                "direction_ordered_remove_shift", "direction_shape_replacement", "direction_release_slot_reuse_control", "direction_owner_isolation" };
            for (int i = 0; i < labels.Length; ++i) check(labels[i], directionResult >= 0 && (directionResult & (1 << i)) != 0);
            var create = Marshal.GetDelegateForFunctionPointer<CreateToken>(NativeLibrary.GetExport(library, "quality_box2d_callback_token_create"));
            var owned = Marshal.GetDelegateForFunctionPointer<TokenOwned>(NativeLibrary.GetExport(library, "quality_box2d_callback_token_owned"));
            var request = Marshal.GetDelegateForFunctionPointer<TokenAction>(NativeLibrary.GetExport(library, "quality_box2d_callback_token_request"));
            var destroy = Marshal.GetDelegateForFunctionPointer<TokenAction>(NativeLibrary.GetExport(library, "quality_box2d_callback_token_destroy"));
            var flush = Marshal.GetDelegateForFunctionPointer<FlushQueries>(NativeLibrary.GetExport(library, "quality_box2d_flush_owner_queries"));
            RunCallbackLifetime(false, check, create, owned, request, destroy, flush);
            RunCallbackLifetime(true, check, create, owned, request, destroy, flush);
        }
        finally { NativeLibrary.Free(library); }

        GodotObject server = Engine.GetSingleton("Box2DPhysicsServer2D")
            ?? throw new InvalidOperationException("Select Box2D as the fixture's 2D physics engine");
        Rid space = PhysicsServer2D.SpaceCreate();
        Rid body = PhysicsServer2D.BodyCreate();
        try
        {
            PhysicsServer2D.SpaceSetActive(space, false);
            PhysicsServer2D.BodySetMode(body, PhysicsServer2D.BodyMode.Rigid);
            PhysicsServer2D.BodySetSpace(body, space);
            int callbacks = 0;
            PhysicsServer2D.BodySetForceIntegrationCallback(body,
                Callable.From<PhysicsDirectBodyState2D>(_ =>
                {
                    ++callbacks;
                    // Bounded predecessor failure: only the first callback attempts reentry.
                    if (callbacks == 1) server.Call("space_step", space, 1.0f / 60.0f);
                }));
            server.Call("space_step", space, 1.0f / 60.0f);
            check("nested_manual_step_rejected", callbacks == 1);
            int afterFirstStep = callbacks;
            server.Call("space_step", space, 1.0f / 60.0f);
            check("next_outer_manual_step_still_runs", callbacks == afterFirstStep + 1);
            int beforeZeroStep = callbacks;
            server.Call("space_step", space, 0.0f);
            check("zero_manual_step_rejected", callbacks == beforeZeroStep);
        }
        finally
        {
            PhysicsServer2D.BodySetForceIntegrationCallback(body, default);
            PhysicsServer2D.FreeRid(body);
            PhysicsServer2D.FreeRid(space);
        }
    }

    private static void RunCallbackLifetime(bool active, Action<string, bool> check, CreateToken create,
        TokenOwned owned, TokenAction request, TokenAction destroy, FlushQueries flush)
    {
        string prefix = active ? "active_callback_" : "manual_callback_";
        GodotObject server = Engine.GetSingleton("Box2DPhysicsServer2D");
        Rid space = PhysicsServer2D.SpaceCreate(), body = PhysicsServer2D.BodyCreate();
        Rid second = PhysicsServer2D.BodyCreate(), area = PhysicsServer2D.AreaCreate(), joint = PhysicsServer2D.JointCreate();
        IntPtr token = create();
        bool spaceRequested = false, deferredDuring = false, membershipsDuring = false;
        int callbacks = 0;
        try
        {
            PhysicsServer2D.SpaceSetActive(space, active);
            PhysicsServer2D.BodySetMode(body, PhysicsServer2D.BodyMode.Rigid);
            PhysicsServer2D.BodySetSpace(body, space);
            PhysicsServer2D.BodySetSpace(second, space);
            PhysicsServer2D.AreaSetSpace(area, space);
            PhysicsServer2D.JointMakePin(joint, Vector2.Zero, body, second);
            PhysicsServer2D.BodySetForceIntegrationCallback(body, Callable.From<PhysicsDirectBodyState2D>(_ =>
            {
                ++callbacks;
                if (callbacks != 1) return;
                request(token);
                deferredDuring = owned(token) == 1;
                // Never destroy the predecessor's live space: generic harmless-shape
                // deferral must work before the destructive current-space probe proceeds.
                if (deferredDuring)
                {
                    PhysicsServer2D.FreeRid(space);
                    spaceRequested = true;
                    membershipsDuring = PhysicsServer2D.BodyGetSpace(body) == space &&
                        PhysicsServer2D.BodyGetSpace(second) == space && PhysicsServer2D.AreaGetSpace(area) == space &&
                        PhysicsServer2D.JointGetType(joint) == PhysicsServer2D.JointType.Pin;
                }
            }));
            if (active) flush(); else server.Call("space_step", space, 1.0f / 60.0f);
            check(prefix + "owner_free_is_deferred", deferredDuring);
            check(prefix + "queued_shape_reclaimed_after_unwind", owned(token) == 0);
            check(prefix + "space_memberships_live_during_callback", spaceRequested && membershipsDuring);
            check(prefix + "space_detaches_members_after_unwind", spaceRequested &&
                !PhysicsServer2D.BodyGetSpace(body).IsValid && !PhysicsServer2D.BodyGetSpace(second).IsValid &&
                !PhysicsServer2D.AreaGetSpace(area).IsValid && PhysicsServer2D.JointGetType(joint) == PhysicsServer2D.JointType.Max);
            check(prefix + "single_callback_control", callbacks == 1);
        }
        finally
        {
            PhysicsServer2D.BodySetForceIntegrationCallback(body, default);
            PhysicsServer2D.FreeRid(joint); PhysicsServer2D.FreeRid(area);
            PhysicsServer2D.FreeRid(second); PhysicsServer2D.FreeRid(body);
            if (!spaceRequested) PhysicsServer2D.FreeRid(space);
            destroy(token);
        }
    }
}
