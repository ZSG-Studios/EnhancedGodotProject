"""Source and scalar CPU checks for the authored Forward+ reverse-Z sampler."""

from fractions import Fraction
import unittest

from test_forward_shadow_phases import compact
from test_shadow_scene import HEIGHT, ROOT, SCENE, WIDTH, scene_sections, transform


DRIVER = SCENE.with_name("ForwardShadowDepth.cs")
PAIR = SCENE.with_name("ForwardShadowPair.cs")
ENGINE = ROOT / "egp-engine"


def project_distance(distance, near, far):
    """Apply Godot's orthographic Z row, then the RD reverse-Z correction."""
    view_z = -distance
    clip_z = -2 * view_z / (far - near) - (far + near) / (far - near)
    return (1 - clip_z) / 2


def view_from_reverse_z(ndc_x, ndc_y, raw_depth, near, far, width, height):
    """Solve the corrected projection rows for camera-space coordinates."""
    return (
        ndc_x * width / 2,
        -ndc_y * height / 2,
        raw_depth * (far - near) - far,
    )


def project_perspective_depth(view_z, near, far):
    """Apply perspective clip Z/W rows and the RD correction before division."""
    clip_w = -view_z
    if clip_w <= 0:
        raise ValueError("Perspective point must be in front of the eye")
    clip_z = -(far + near) * view_z / (far - near) - 2 * near * far / (far - near)
    return (clip_w - clip_z) / (2 * clip_w)


def scalar_depth(raw, near, far, orthogonal):
    """Recover positive axial distance with the independent bokeh scalar formulas."""
    signed_depth = 2 * raw - 1
    if orthogonal:
        return (far + near - signed_depth * (far - near)) / 2
    return 2 * near * far / (far + near + signed_depth * (far - near))


class ForwardShadowDepthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.code = compact(DRIVER.read_text(encoding="utf-8"))
        cls.pair = compact(PAIR.read_text(encoding="utf-8"))
        kind, camera = scene_sections(SCENE.read_text(encoding="utf-8"))["Camera"]
        cls.camera_kind = kind
        cls.camera = camera
        cls.near = Fraction(camera["near"])
        cls.far = Fraction(camera["far"])
        cls.height = Fraction(camera["size"])
        cls.width = cls.height * Fraction(WIDTH, HEIGHT)

    def expect_order(self, source, *fragments):
        cursor = 0
        for fragment in fragments:
            match = source.find(compact(fragment), cursor)
            self.assertNotEqual(match, -1, fragment)
            cursor = match + len(compact(fragment))

    def test_fixed_camera_and_known_reverse_z_distances(self):
        self.assertEqual((self.camera_kind, self.camera["projection"], self.camera["keep_aspect"]),
                         ("Camera3D", "1", "1"))
        self.assertEqual((self.near, self.far, self.width, self.height), (Fraction(1, 10), 14, 8, 6))
        self.assertEqual(transform(self.camera), (1, 0, 0, 0, 0, 1, 0, -1, 0, 0, 8, 0))
        for distance, raw in (
            (self.near, Fraction(1)),
            (Fraction(141, 20), Fraction(1, 2)),
            (Fraction(13, 2), Fraction(75, 139)),  # caster top at world Y=1.5
            (Fraction(8), Fraction(60, 139)),  # receiver at world Y=0
            (self.far, Fraction(0)),
        ):
            with self.subTest(distance=distance):
                self.assertEqual(project_distance(distance, self.near, self.far), raw)
                view = view_from_reverse_z(0, 0, raw, self.near, self.far, self.width, self.height)
                self.assertEqual(view[2], -distance)

    def test_corrected_clip_corners_and_top_left_pixel_centers(self):
        for ndc_x, ndc_y, raw, expected in (
            (-1, -1, 1, (-4, 3, -self.near)),
            (1, 1, 0, (4, -3, -self.far)),
        ):
            with self.subTest(ndc_x=ndc_x, ndc_y=ndc_y):
                self.assertEqual(
                    view_from_reverse_z(ndc_x, ndc_y, raw, self.near, self.far, self.width, self.height), expected
                )

        # Independent view-to-world map for this fixed camera: right +X, up -Z, back +Y.
        for pixel_y, expected_z in ((132, Fraction(-23, 96)), (204, Fraction(121, 96))):
            ndc_x = Fraction(2 * 208 + 1, WIDTH) - 1
            ndc_y = Fraction(2 * pixel_y + 1, HEIGHT) - 1
            for raw, expected_y in ((Fraction(60, 139), 0), (Fraction(75, 139), Fraction(3, 2))):
                with self.subTest(pixel_y=pixel_y, raw=raw):
                    x, y, z = view_from_reverse_z(ndc_x, ndc_y, raw, self.near, self.far, self.width, self.height)
                    self.assertEqual((x, 8 + z, -y), (Fraction(33, 96), expected_y, expected_z))

    def test_exact_reverse_z_projection_and_scalar_inverse(self):
        near, far = self.near, Fraction(self.far)
        for distance, ortho_raw, perspective_raw in (
            (Fraction(1, 10), 1, 1),
            (Fraction(141, 20), Fraction(1, 2), Fraction(1, 141)),
            (Fraction(8), Fraction(60, 139), Fraction(3, 556)),
            (Fraction(14), 0, 0),
        ):
            with self.subTest(distance=distance):
                self.assertEqual(project_distance(distance, near, far), ortho_raw)
                self.assertEqual(project_perspective_depth(-distance, near, far), perspective_raw)
                self.assertEqual(scalar_depth(ortho_raw, near, far, orthogonal=True), distance)
                self.assertEqual(scalar_depth(perspective_raw, near, far, orthogonal=False), distance)
        self.assertEqual(scalar_depth(Fraction(1, 2), near, far, orthogonal=True), Fraction(141, 20))
        self.assertEqual(scalar_depth(Fraction(1, 2), near, far, orthogonal=False), Fraction(28, 141))

    def test_asymmetric_perspective_view_position_is_axial(self):
        near, far = self.near, self.far
        left, right, bottom, top = -near, 3 * near, -2 * near, near
        x, y, z = Fraction(6), Fraction(-2), Fraction(-8)
        clip_w = -z
        clip_x = (2 * near * x + (right + left) * z) / (right - left)
        clip_y = (2 * near * y + (top + bottom) * z) / (top - bottom)
        ndc_x, ndc_y = clip_x / clip_w, -clip_y / clip_w
        raw = project_perspective_depth(z, near, far)
        self.assertEqual((ndc_x, ndc_y, raw), (Fraction(-1, 8), Fraction(-1, 6), Fraction(3, 556)))

        # Interpolate on the asymmetric near plane, then scale along the ray.
        distance = scalar_depth(raw, near, far, orthogonal=False)
        near_x = left + (ndc_x + 1) * (right - left) / 2
        near_y = bottom + (1 - ndc_y) * (top - bottom) / 2
        reconstructed = (near_x * distance / near, near_y * distance / near, -distance)
        self.assertEqual(reconstructed, (x, y, z))
        self.assertEqual(distance, 8)
        self.assertEqual(sum(component ** 2 for component in reconstructed), 104)

    def test_perspective_eye_plane_and_outside_depth_range(self):
        for view_z in (Fraction(0), Fraction(1)):
            with self.subTest(view_z=view_z), self.assertRaises(ValueError):
                project_perspective_depth(view_z, self.near, self.far)
        self.assertGreater(project_perspective_depth(-self.near / 2, self.near, self.far), 1)
        self.assertLess(project_perspective_depth(-2 * self.far, self.near, self.far), 0)

    def test_engine_projection_source_matches_scalar_model(self):
        projection = compact((ENGINE / "core/math/projection.cpp").read_text(encoding="utf-8"))
        self.expect_order(
            projection,
            "void Projection::set_perspective(real_t p_fovy_degrees, real_t p_aspect,",
            "columns[2][2] = -(p_z_far + p_z_near) / deltaZ;",
            "columns[2][3] = -1;",
            "columns[3][2] = -2 * p_z_near * p_z_far / deltaZ;",
            "columns[3][3] = 0;",
            "void Projection::set_orthogonal(real_t p_left, real_t p_right, real_t p_bottom, "
            "real_t p_top, real_t p_znear, real_t p_zfar)",
            "columns[2][2] = -2 / (p_zfar - p_znear);",
            "columns[3][2] = -((p_zfar + p_znear) / (p_zfar - p_znear));",
            "void Projection::set_depth_correction(bool p_flip_y, bool p_reverse_z, bool p_remap_z)",
            "m[5] = p_flip_y ? real_t(-1) : real_t(1);",
            "m[10] = p_remap_z ? (p_reverse_z ? real_t(-0.5) : real_t(0.5)) : "
            "(p_reverse_z ? real_t(-1) : real_t(1));",
            "m[14] = p_remap_z ? real_t(0.5) : real_t(0);",
        )
        header = compact((ENGINE / "core/math/projection.h").read_text(encoding="utf-8"))
        self.assertIn(compact("set_depth_correction(bool p_flip_y = true, bool p_reverse_z = true, "
                              "bool p_remap_z = true)"), header)
        scene_data = ENGINE / "servers/rendering/renderer_rd/storage_rd/render_scene_data_rd.cpp"
        self.expect_order(
            compact(scene_data.read_text(encoding="utf-8")),
            "Projection RenderSceneDataRD::get_cam_projection() const",
            "correction.set_depth_correction(flip_y);",
            "return correction * cam_projection;",
        )

    def test_managed_sampler_uses_corrected_projection_and_unmodified_depth(self):
        self.expect_order(
            self.code,
            "if ((uint)x >= Size.X || (uint)y >= Size.Y) throw new ArgumentOutOfRangeException();",
            "var clip = new Vector4(2f * (x + 0.5f) / Size.X - 1f, 2f * (y + 0.5f) / Size.Y - 1f, "
            "ReverseZ.Span[y * Size.X + x], 1f);",
            "var view = ClipFromView.Inverse() * clip;",
            'Require(view.IsFinite() && view.W != 0, "Invalid inverse projection.");',
            "var point = WorldFromView * (new Vector3(view.X, view.Y, view.Z) / view.W);",
            'Require(point.IsFinite(), "Invalid world position.");',
            "camera.Basis.X.IsEqualApprox(Vector3.Right) && camera.Basis.Y.IsEqualApprox(Vector3.Forward) && "
            "camera.Basis.Z.IsEqualApprox(Vector3.Up)",
            "(projection * new Vector4(-4, 3, -0.1f, 1)).IsEqualApprox(new Vector4(-1, -1, 1, 1)) && "
            "(projection * new Vector4(4, -3, -14, 1)).IsEqualApprox(new Vector4(1, 1, 0, 1))",
            "var projection = scene.GetCamProjection();",
            "CheckCamera(projection, camera);",
            'Require(float.IsFinite(z) && z > 0 && z <= 1, "Invalid or uncovered depth pixel.");',
        )

    def section(self, source, start, end):
        _, found, remainder = source.partition(compact(start))
        self.assertTrue(found, start)
        section, found, _ = remainder.partition(compact(end))
        self.assertTrue(found, end)
        return section

    def test_depth_arm_acquires_the_viewport_render_target_before_publish(self):
        target_of = self.section(self.code, "private static Rid TargetOf(", "private Rid _expectedTarget;")
        self.expect_order(
            target_of, "Rid viewportRid = viewport.GetViewportRid();",
            'Require(viewportRid.IsValid, "Missing viewport RID.");',
            "Rid target = RenderingServer.ViewportGetRenderTarget(viewportRid);",
            'Require(target.IsValid, "Missing viewport render target.");', "return target;",
        )
        observer_arm = self.section(self.code, "public void Arm(", "public async Task CompleteAsync(")
        self.assertIn(compact("_pending = _effect.Arm(ticket, draw.Viewport);"), observer_arm)
        arm = self.section(self.code, "public Task<Capture> Arm(", "public void Abandon()")
        self.expect_order(
            arm, "Ticket ticket, SubViewport viewport)",
            "Require(GodotObject.IsInstanceValid(viewport) && "
            "checked((long)viewport.GetInstanceId()) == ticket.ViewportGeneration,",
            "Rid expectedTarget = TargetOf(viewport);",
            "if (Interlocked.CompareExchange(ref _state, 1, 0) != 0)",
            "_expectedTarget = expectedTarget;", "_ticket = ticket;",
            "Volatile.Write(ref _state, 2);", "return _result.Task;",
        )

    def test_depth_dispatch_refuses_an_invalid_or_different_target_before_transfer(self):
        callback = self.section(self.code, "public override void _RenderCallback(", "private void Read(")
        self.expect_order(
            callback, "Interlocked.CompareExchange(ref _state, 3, 2);",
            "Require(effectCallbackType == PostTransparent,",
            "Require(_expectedCounter is null || counter == _expectedCounter,",
            "var buffers = renderData.GetRenderSceneBuffers() as RenderSceneBuffersRD",
            "Rid dispatchTarget = buffers.GetRenderTarget();",
            'Require(dispatchTarget.IsValid && dispatchTarget == _expectedTarget, '
            '"Depth callback belongs to a different render target.");',
            "Vector2I size = buffers.GetInternalSize();", "CheckCamera(projection, camera);",
            "RenderingServer.GetRenderingDevice()", "Rid depth = buffers.GetDepthLayer(0, false);",
            "Read(device, depth, size, projection, camera, sourceFormat, counter, dispatchTarget);",
            "catch (Exception error) { _result.TrySetException(error); }",
        )
        require = self.section(self.code, "private static void Require(", "private static void ReleaseAll(")
        self.assertIn(compact("if (!ok) throw new InvalidOperationException(message);"), require)

    def test_depth_delivery_carries_dispatch_target_and_revalidates_current_owner(self):
        self.assertIn(compact("long FramesDrawnAtDispatch, Rid DispatchTarget)"), self.code)
        read = self.section(self.code, "private void Read(", "void Release()")
        self.assertIn(compact("long counter, Rid dispatchTarget)"), read)
        received = self.section(self.code, "void Received(", "void Dispatch()")
        self.expect_order(
            received, "if (Interlocked.CompareExchange(ref _state, 5, 3) == 3)",
            "_result.TrySetResult(new Capture(_ticket, size, projection, camera, values, "
            "sourceFormat, counter, dispatchTarget));",
            "else _result.TrySetCanceled();",
        )
        for lookup in ("TargetOf(", "GetRenderTarget(", "ViewportGetRenderTarget("):
            self.assertNotIn(compact(lookup), received)
        self.assertIn(compact("rd.BufferGetDataAsync(output, Callable.From<byte[]>(Received), 0, ByteCount)"),
                      self.code)

        complete = self.section(self.code, "public async Task CompleteAsync(", "public Capture Take(")
        self.expect_order(
            complete, "capture = await task.WaitAsync(_deadline, _cancel);",
            "capture.FramesDrawnAtDispatch == draw.FramesDrawnBeforeRequest && "
            "capture.DispatchTarget.IsValid && capture.DispatchTarget == effect._expectedTarget && "
            "capture.DispatchTarget == TargetOf(draw.Viewport) &&",
            '"Depth delivery belongs to another draw or camera.");',
            "Detach();", "_color = observation;", "_paired = capture;",
        )

    def test_depth_invalidation_drain_and_detach(self):
        take = self.section(self.code, "public Capture Take(", "public async Task AbortAsync(")
        self.expect_order(
            take, "var expected = _color;", "_color = null;", "_paired = null;",
            "_cancel.ThrowIfCancellationRequested();",
            'Require(!_aborted && ReferenceEquals(observation, expected), "Wrong or expired color observation.");',
            "return capture;",
        )
        abort = self.section(self.code, "public async Task AbortAsync(", "private void Detach()")
        self.expect_order(
            abort, "_color = null;", "_paired = null;", "_aborted = true;", "_effect?.Abandon();",
            "if (_pending is { } task) await task;",
            "catch (Exception error) { drainFailure = error; }",
            "try { Detach(); }",
            "catch (Exception cleanup) when (drainFailure is not null)",
            "throw new AggregateException(drainFailure, cleanup);",
            "ExceptionDispatchInfo.Capture(drainFailure).Throw();",
        )
        detach = self.section(self.code, "private void Detach()", "private long? _expectedCounter;")
        self.expect_order(
            detach, "var owner = _draw;", "var compositor = _compositor;", "var effect = _effect;",
            "_draw = null;", "_compositor = null;", "_effect = null;", "_pending = null;",
            "_reported = null;", "ReleaseAll(", "owner.Camera.Compositor == compositor)",
            "owner.Camera.Compositor = null;", "() => compositor?.Dispose()", "() => effect?.Dispose()",
        )
        arm = self.section(self.code, "public void Arm(", "public async Task CompleteAsync(")
        self.assertIn(compact("Require(!_aborted && _draw is null && _paired is null,"), arm)
        complete = self.section(self.code, "public async Task CompleteAsync(", "public Capture Take(")
        self.expect_order(complete, "await task.WaitAsync(_deadline, _cancel);",
                          "Require(!_aborted && ReferenceEquals(draw, _draw)", "Detach();", "_paired = capture;")

    def test_depth_release_paths_preserve_ownership_and_failures(self):
        release_all = self.section(self.code, "private static void ReleaseAll(", "private static void CheckCamera(")
        self.expect_order(
            release_all, "foreach (var release in steps)", "try { release(); }",
            "catch (Exception error) { (failures ??= new()).Add(error); }",
            'if (failures is not null) throw new AggregateException("Depth cleanup failed.", failures);',
        )
        format_check = self.section(self.code, "using (var format = device.TextureGetFormat(depth)",
                                    "private void Read(")
        self.expect_order(format_check, "sourceFormat = format.Format; }", "Read(device, depth,")
        release = self.section(self.code, "void Release()", "void Received(")
        self.expect_order(release, "ReleaseAll(", *(f"rd.FreeRid({rid});" for rid in
                                                   ("set", "pipeline", "sampler", "output", "shader")))
        self.assertEqual(self.code.count(compact(".FreeRid(")), 5)
        self.assertNotIn(compact("rd.Dispose("), self.code)
        self.assertEqual(self.code.count(compact("Release();")), 2)

        received = self.section(self.code, "void Received(", "void Dispatch()")
        self.expect_order(
            received, "try { Release();", "Require(data.Length == ByteCount,",
            "if (Interlocked.CompareExchange(ref _state, 5, 3) == 3)", "_result.TrySetResult(",
            "else _result.TrySetCanceled();", "catch (Exception error)", "_result.TrySetException(error);",
        )
        self.expect_order(
            self.code, "void Dispatch()", "using var source", "using var uniforms",
            "finally { rd.ComputeListEnd(); } }",
            "try { Dispatch(); bool queued = rd.BufferGetDataAsync(output, Callable.From<byte[]>(Received),",
            'Require(queued, "Depth readback rejected."); } catch (Exception submission)',
            "try { Release(); }",
            "catch (Exception cleanup) { throw new AggregateException(submission, cleanup); }",
            "throw;",
        )

    def test_pair_consumption_retains_and_then_releases_live_owner(self):
        complete = self.section(self.pair, "public async Task CompleteAsync(", "public UnverifiedObservation TakeUnverified(")
        self.expect_order(
            complete, "await _depth.CompleteAsync(draw, color);", "ReferenceEquals(draw, _armed)",
            "var depth = _depth.Take(color);", "Require(MatchesTarget(_request, depth),",
            "_collectorTurn = Engine.GetProcessFrames();", "_candidate = new UnverifiedObservation(",
            "_color = color;", "_completing = false;",
        )
        self.assertNotIn(compact("_armed = null;"), complete)
        take = self.section(self.pair, "public UnverifiedObservation TakeUnverified(", "public async Task AbortAsync(")
        self.expect_order(
            take, "var owner = _armed;", "_candidate = null;", "_armed = null;",
            "var expected = _color;", "_color = null;", "try { CheckOwner();",
            "ReferenceEquals(color, expected) && owner is not null",
            "_collectorTurn == Engine.GetProcessFrames()",
            "GodotObject.IsInstanceValid(owner.Viewport) && !owner.Viewport.IsQueuedForDeletion()",
            "GodotObject.IsInstanceValid(owner.Camera) && !owner.Camera.IsQueuedForDeletion()",
            "Describe(owner) == observation.Producer",
            'if (observation.Producer.Phase == "restored") _invalid = true;',
            "return observation;", "catch { _invalid = true; throw; }",
        )
        owner = self.section(self.pair, "private void CheckOwner()", "private static Request Describe(")
        self.expect_order(owner, "_cancel.ThrowIfCancellationRequested();", "Require(!_invalid,")
        describe = self.section(self.pair, "private static Request Describe(", "public void Arm(")
        self.expect_order(
            describe, "viewport.GetCamera3D() == camera", "camera.GetViewport() == viewport",
            "RenderingServer.ViewportGetRenderTarget(viewportRid)", "RenderingServer.ViewportGetTexture(viewportRid)",
            "return new Request(", "target, texture, 0, viewport.Size",
        )
        _, _, abort = self.pair.partition(compact("public async Task AbortAsync("))
        self.expect_order(
            abort, "_invalid = true;", "_candidate = null;", "_color = null;",
            "var pending = _armed ?? draw;", "_armed = null;", "await _depth.AbortAsync(pending);",
        )


if __name__ == "__main__":
    unittest.main()
