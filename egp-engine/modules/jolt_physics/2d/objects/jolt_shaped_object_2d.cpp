/**************************************************************************/
/*  jolt_shaped_object_2d.cpp                                             */
/**************************************************************************/
/*                         This file is part of:                          */
/*                             GODOT ENGINE                               */
/*                        https://godotengine.org                         */
/**************************************************************************/
/* Copyright (c) 2014-present Godot Engine contributors (see AUTHORS.md). */
/* Copyright (c) 2007-2014 Juan Linietsky, Ariel Manzur.                  */
/*                                                                        */
/* Permission is hereby granted, free of charge, to any person obtaining  */
/* a copy of this software and associated documentation files (the        */
/* "Software"), to deal in the Software without restriction, including    */
/* without limitation the rights to use, copy, modify, merge, publish,    */
/* distribute, sublicense, and/or sell copies of the Software, and to     */
/* permit persons to whom the Software is furnished to do so, subject to  */
/* the following conditions:                                              */
/*                                                                        */
/* The above copyright notice and this permission notice shall be         */
/* included in all copies or substantial portions of the Software.        */
/*                                                                        */
/* THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,        */
/* EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF     */
/* MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. */
/* IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY   */
/* CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT,   */
/* TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE      */
/* SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.                 */
/**************************************************************************/

#include "jolt_shaped_object_2d.h"

#include "../../misc/jolt_type_conversions.h"
#include "../jolt_physics_server_2d.h"
#include "../misc/jolt_2d_conversions.h"
#include "../shapes/jolt_shape_2d.h"
#include "../spaces/jolt_godot_broad_phase_2d.h"
#include "../spaces/jolt_space_2d.h"

#include <Jolt/Physics/Collision/Shape/EmptyShape.h>
#include <Jolt/Physics/Collision/Shape/MutableCompoundShape.h>
#include <Jolt/Physics/Collision/Shape/OffsetCenterOfMassShape.h>
#include <Jolt/Physics/Collision/Shape/StaticCompoundShape.h>

bool JoltShapedObject2D::_is_big() const {
	// Mostly catches WorldBoundaryShape2D, which must stay out of the normal broad-phase layers (as in 3D).
	// The 3D module's threshold is 1000 m; this compares the same length in pixels.
	const Size2 size = get_rect().size;
	return MAX(size.x, size.y) >= JoltUnits2D::length_to_godot(1000.0f);
}

JPH::ShapeRefC JoltShapedObject2D::_try_build_shape(bool p_optimize_compound) {
	int built_shapes = 0;

	for (JoltShapeInstance2D &shape : shapes) {
		if (shape.is_enabled() && shape.try_build()) {
			built_shapes += 1;
		}
	}

	if (unlikely(built_shapes == 0)) {
		return nullptr;
	}

	JPH::ShapeRefC result = built_shapes == 1 ? _try_build_single_shape() : _try_build_compound_shape(p_optimize_compound);
	if (unlikely(result == nullptr)) {
		return nullptr;
	}

	// Areas have no mass, so their shape keeps Jolt's own centre and needs no decorator.
	if (is_area()) {
		return result;
	}

	// A restore builds around the snapshot's centre of mass, which _restore_shape put here: the rects it is worked out
	// from can have moved since the shape of the snapshot was built.
	if (!restoring_shape) {
		built_center_of_mass_local = calculate_center_of_mass_local();
	}

	// Godot's centre of mass is in the object's frame before its scale; Jolt's frame has the scale applied.
	return JoltShape2D::with_center_of_mass(result, transform_linear.basis_xform(built_center_of_mass_local));
}

JPH::ShapeRefC JoltShapedObject2D::_try_build_single_shape() {
	for (uint32_t shape_index = 0; shape_index < shapes.size(); ++shape_index) {
		const JoltShapeInstance2D &sub_shape = shapes[shape_index];

		if (!sub_shape.is_enabled() || !sub_shape.is_built()) {
			continue;
		}

		Transform2D sub_shape_transform;
		JPH::ShapeRefC jolt_sub_shape = _build_shape_in_object(sub_shape, shape_index, sub_shape_transform);
		if (jolt_sub_shape == nullptr) {
			continue;
		}

		if (sub_shape_transform != Transform2D()) {
			jolt_sub_shape = JoltShape2D::with_transform(jolt_sub_shape, sub_shape_transform);
		}

		return jolt_sub_shape;
	}

	return nullptr;
}

JPH::ShapeRefC JoltShapedObject2D::_try_build_compound_shape(bool p_optimize) {
	JPH::StaticCompoundShapeSettings static_compound_shape_settings;
	JPH::MutableCompoundShapeSettings mutable_compound_shape_settings;
	JPH::CompoundShapeSettings *compound_shape_settings = p_optimize ? static_cast<JPH::CompoundShapeSettings *>(&static_compound_shape_settings) : static_cast<JPH::CompoundShapeSettings *>(&mutable_compound_shape_settings);

	compound_shape_settings->mSubShapes.reserve(shapes.size());

	for (uint32_t shape_index = 0; shape_index < shapes.size(); ++shape_index) {
		const JoltShapeInstance2D &sub_shape = shapes[shape_index];

		if (!sub_shape.is_enabled() || !sub_shape.is_built()) {
			continue;
		}

		Transform2D sub_shape_transform;
		const JPH::ShapeRefC jolt_sub_shape = _build_shape_in_object(sub_shape, shape_index, sub_shape_transform);
		if (jolt_sub_shape == nullptr) {
			continue;
		}

		compound_shape_settings->AddShape(JoltConv2D::vec_to_jolt(sub_shape_transform.get_origin()), JoltConv2D::rot_to_jolt(JoltMath2D::get_rotation(sub_shape_transform)), jolt_sub_shape);
	}

	const JPH::ShapeSettings::ShapeResult shape_result = p_optimize ? static_compound_shape_settings.Create(space->get_temp_allocator()) : mutable_compound_shape_settings.Create();
	ERR_FAIL_COND_V_MSG(shape_result.HasError(), nullptr, vformat("Failed to create compound shape for '%s'. It returned the following error: '%s'.", to_string(), to_godot(shape_result.GetError())));

	return shape_result.Get();
}

Transform2D JoltShapedObject2D::_get_shape_transform_in_object(const JoltShapeInstance2D &p_shape) const {
	return transform_linear * p_shape.get_transform_scaled();
}

JPH::ShapeRefC JoltShapedObject2D::_build_shape_in_object(const JoltShapeInstance2D &p_shape, uint32_t p_index, Transform2D &r_placement) const {
	const Transform2D full_transform = _get_shape_transform_in_object(p_shape);

	real_t rotation = real_t(0.0);
	const JPH::ShapeRefC built = p_shape.get_shape()->try_build_with_basis(full_transform, rotation);
	ERR_FAIL_NULL_V_MSG(built, nullptr, vformat("Failed to build the shape at index %d in '%s' under the transform %s.", p_index, to_string(), String(full_transform)));

	r_placement = JoltMath2D::make_transform(rotation, full_transform.get_origin());

	// Without a scale or skew this is the shape's own build, which the instance has already tagged with its id.
	const JPH::DecoratedShape *instance_shape = static_cast<const JPH::DecoratedShape *>(p_shape.get_jolt_ref());
	if (instance_shape->GetInnerShape() == built) {
		return p_shape.get_jolt_ref();
	}

	return JoltShape2D::with_instance_overrides(built, uint64_t(p_shape.get_id()));
}

void JoltShapedObject2D::_enqueue_shapes_changed() {
	if (space != nullptr) {
		space->enqueue_shapes_changed(&shapes_changed_element);
	}
}

void JoltShapedObject2D::_dequeue_shapes_changed() {
	if (space != nullptr) {
		space->dequeue_shapes_changed(&shapes_changed_element);
	}
}

void JoltShapedObject2D::_enqueue_needs_optimization() {
	if (space != nullptr) {
		space->enqueue_needs_optimization(&needs_optimization_element);
	}
}

void JoltShapedObject2D::_dequeue_needs_optimization() {
	if (space != nullptr) {
		space->dequeue_needs_optimization(&needs_optimization_element);
	}
}

void JoltShapedObject2D::invalidate_contact_cache() {
	set_contact_cache_invalid(true);
}

void JoltShapedObject2D::set_contact_cache_invalid(bool p_invalid) {
	if (space == nullptr) {
		return;
	}

	if (p_invalid) {
		space->enqueue_contact_cache_invalidation(&contact_cache_element);
	} else {
		space->dequeue_contact_cache_invalidation(&contact_cache_element);
	}
}

void JoltShapedObject2D::_shapes_changed() {
	commit_shapes(false);
}

void JoltShapedObject2D::_shapes_committed() {
	_update_object_layer();
}

void JoltShapedObject2D::_space_changing() {
	JoltObject2D::_space_changing();

	// GodotCollisionObject2D::_set_space: the shapes leave the old broad phase.
	_unregister_godot_shapes();

	_dequeue_shapes_changed();
	_dequeue_needs_optimization();
	set_contact_cache_invalid(false);

	previous_jolt_shape = nullptr;

	if (in_space()) {
		jolt_settings = new JPH::BodyCreationSettings(jolt_body->GetBodyCreationSettings());
	}
}

Transform2D JoltShapedObject2D::_decompose(const Transform2D &p_transform, Transform2D &r_linear, const String &p_context) {
	const real_t rotation = JoltMath2D::get_rotation(p_transform);
	const Transform2D rotation_origin = JoltMath2D::make_transform(rotation, p_transform.get_origin());
	r_linear = JoltMath2D::make_transform(-rotation, Vector2()) * Transform2D(p_transform.columns[0], p_transform.columns[1], Vector2());

	if (unlikely(Math::is_zero_approx(p_transform.determinant()))) {
		WARN_PRINT(vformat("%s The transform has a zero scale (%v), which leaves no shape. A scale of (1, 1) is used instead.", p_context, p_transform.get_scale()));
		r_linear = Transform2D();
	}

	return rotation_origin;
}

void JoltShapedObject2D::_set_transform_linear(const Transform2D &p_linear) {
	if (p_linear == transform_linear) {
		return;
	}

	transform_linear = p_linear;
	_shapes_changed();
}

void JoltShapedObject2D::_remove_shape_at(uint32_t p_index) {
	// GodotCollisionObject2D::remove_shape(int): the shapes from p_index on leave the broad phase, so their indices can
	// change; they enter it again at the next update.
	if (space != nullptr) {
		for (uint32_t i = p_index; i < shapes.size(); i++) {
			_remove_godot_shape_item(shapes[i]);
		}
	}

	shapes.remove_at(p_index);
}

bool JoltShapedObject2D::_is_godot_static() const {
	return false;
}

void JoltShapedObject2D::_queue_godot_shape_update() {
	if (server != nullptr) {
		server->queue_godot_shape_update(&godot_shape_update_element);
	}
}

void JoltShapedObject2D::_remove_godot_shape_item(JoltShapeInstance2D &p_shape) {
	if (p_shape.get_broad_phase_id() != 0) {
		space->get_godot_broad_phase().remove(p_shape.get_broad_phase_id());
		p_shape.set_broad_phase_id(0);
	}
}

void JoltShapedObject2D::_unregister_godot_shapes() {
	if (space == nullptr) {
		return;
	}

	for (JoltShapeInstance2D &shape : shapes) {
		_remove_godot_shape_item(shape);
	}
}

void JoltShapedObject2D::_godot_static_changed() {
	// GodotCollisionObject2D::_set_static.
	if (space == nullptr) {
		return;
	}

	const bool is_static = _is_godot_static();
	for (const JoltShapeInstance2D &shape : shapes) {
		if (shape.get_broad_phase_id() != 0) {
			space->get_godot_broad_phase().set_static(shape.get_broad_phase_id(), is_static);
		}
	}
}

void JoltShapedObject2D::_space_changed() {
	JoltObject2D::_space_changed();

	// GodotCollisionObject2D::_set_space: the shapes enter the new broad phase at once, and a body's mass is shared
	// again by their rects.
	godot_shape_changed();
}

void JoltShapedObject2D::update_godot_shapes() {
	if (space == nullptr) {
		return;
	}

	JoltGodotBroadPhase2D &broad_phase = space->get_godot_broad_phase();
	const Transform2D object_transform = get_transform_scaled();

	for (uint32_t i = 0; i < shapes.size(); i++) {
		JoltShapeInstance2D &shape = shapes[i];
		if (shape.is_disabled()) {
			continue;
		}

		// GodotCollisionObject2D::_update_shapes: grown by 5% of the previous rect, so it depends on the last update.
		const Rect2 &previous = shape.get_godot_aabb();
		const Rect2 aabb = shape.get_shape()->get_godot_aabb(object_transform * shape.get_transform_scaled()).grow((previous.size.x + previous.size.y) * real_t(0.5) * real_t(0.05));
		shape.set_godot_aabb(aabb);

		if (shape.get_broad_phase_id() == 0) {
			const bool is_static = _is_godot_static();
			shape.set_broad_phase_id(broad_phase.create(this, static_cast<int>(i), aabb, is_static));
			broad_phase.set_static(shape.get_broad_phase_id(), is_static);
		}
		broad_phase.move(shape.get_broad_phase_id(), aabb);
	}
}

void JoltShapedObject2D::update_godot_shapes_with_motion(const Vector2 &p_motion) {
	if (space == nullptr) {
		return;
	}

	JoltGodotBroadPhase2D &broad_phase = space->get_godot_broad_phase();
	const Transform2D object_transform = get_transform_scaled();

	for (uint32_t i = 0; i < shapes.size(); i++) {
		JoltShapeInstance2D &shape = shapes[i];
		if (shape.is_disabled()) {
			continue;
		}

		// GodotCollisionObject2D::_update_shapes_with_motion: the rect and the rect moved by the motion, not grown.
		const Rect2 rect = shape.get_shape()->get_godot_aabb(object_transform * shape.get_transform_scaled());
		const Rect2 aabb = rect.merge(Rect2(rect.position + p_motion, rect.size));
		shape.set_godot_aabb(aabb);

		if (shape.get_broad_phase_id() == 0) {
			const bool is_static = _is_godot_static();
			shape.set_broad_phase_id(broad_phase.create(this, static_cast<int>(i), aabb, is_static));
			broad_phase.set_static(shape.get_broad_phase_id(), is_static);
		}
		broad_phase.move(shape.get_broad_phase_id(), aabb);
	}
}

void JoltShapedObject2D::godot_shape_changed() {
	update_godot_shapes();
}

void JoltShapedObject2D::_collision_filter_set() {
	// GodotCollisionObject2D::set_collision_layer/mask: _shape_changed. Then, unlike Godot, the shapes' pairs are checked
	// against the new layers at once instead of keeping stale pairs until a move (COMPAT_OVERLOADS.md).
	godot_shape_changed();

	if (space == nullptr) {
		return;
	}

	for (const JoltShapeInstance2D &shape : shapes) {
		if (shape.get_broad_phase_id() != 0) {
			space->get_godot_broad_phase().recheck_pairs(shape.get_broad_phase_id());
		}
	}
}

void JoltShapedObject2D::append_godot_paired_objects(LocalVector<JoltShapedObject2D *> &r_objects) const {
	if (space == nullptr) {
		return;
	}

	const JoltGodotBroadPhase2D &broad_phase = space->get_godot_broad_phase();
	for (const JoltShapeInstance2D &shape : shapes) {
		if (shape.get_broad_phase_id() == 0) {
			continue;
		}

		broad_phase.append_paired_objects(shape.get_broad_phase_id(), r_objects);
	}
}

Rect2 JoltShapedObject2D::get_shape_godot_aabb(int p_index) const {
	ERR_FAIL_INDEX_V(p_index, get_shape_count(), Rect2());
	return shapes[p_index].get_godot_aabb();
}

void JoltShapedObject2D::set_shape_godot_aabb(int p_index, const Rect2 &p_aabb) {
	ERR_FAIL_INDEX(p_index, get_shape_count());
	shapes[p_index].set_godot_aabb(p_aabb);
}

uint32_t JoltShapedObject2D::get_shape_broad_phase_id(int p_index) const {
	ERR_FAIL_INDEX_V(p_index, get_shape_count(), 0);
	return shapes[p_index].get_broad_phase_id();
}

void JoltShapedObject2D::set_shape_broad_phase_id(int p_index, uint32_t p_id) {
	ERR_FAIL_INDEX(p_index, get_shape_count());
	shapes[p_index].set_broad_phase_id(p_id);
}

JoltShapedObject2D::JoltShapedObject2D(ObjectType p_object_type) :
		JoltObject2D(p_object_type),
		shapes_changed_element(this),
		needs_optimization_element(this),
		contact_cache_element(this),
		godot_shape_update_element(this) {
	jolt_settings->mAllowSleeping = true;
	jolt_settings->mFriction = 1.0f;
	jolt_settings->mRestitution = 0.0f;
	jolt_settings->mLinearDamping = 0.0f;
	jolt_settings->mAngularDamping = 0.0f;
	jolt_settings->mGravityFactor = 0.0f; // Gravity is integrated by the adapter from area overrides (PLAN-B D8).
}

JoltShapedObject2D::~JoltShapedObject2D() {
	if (jolt_settings != nullptr) {
		delete jolt_settings;
		jolt_settings = nullptr;
	}
}

Transform2D JoltShapedObject2D::get_transform() const {
	if (!in_space()) {
		return JoltConv2D::transform_to_godot(jolt_settings->mPosition, jolt_settings->mRotation);
	} else {
		return JoltConv2D::transform_to_godot(jolt_body->GetPosition(), jolt_body->GetRotation());
	}
}

Vector2 JoltShapedObject2D::get_position() const {
	if (!in_space()) {
		return JoltConv2D::vec_to_godot(jolt_settings->mPosition);
	} else {
		return JoltConv2D::vec_to_godot(jolt_body->GetPosition());
	}
}

real_t JoltShapedObject2D::get_rotation() const {
	if (!in_space()) {
		return JoltConv2D::rot_to_godot(jolt_settings->mRotation);
	} else {
		return JoltConv2D::rot_to_godot(jolt_body->GetRotation());
	}
}

Vector2 JoltShapedObject2D::get_center_of_mass() const {
	ERR_FAIL_COND_V_MSG(!in_space(), Vector2(), vformat("Failed to retrieve center of mass of '%s'. Doing so without a physics space is not supported when using Jolt Physics 2D. If this relates to a node, try adding the node to a scene tree first.", to_string()));
	return JoltConv2D::vec_to_godot(jolt_body->GetCenterOfMassPosition());
}

Vector2 JoltShapedObject2D::calculate_center_of_mass_local() const {
	if (has_custom_center_of_mass()) {
		return get_center_of_mass_custom();
	}

	real_t total_area = real_t(0.0);
	Vector2 weighted_origin;

	for (const JoltShapeInstance2D &instance : shapes) {
		if (instance.is_disabled()) {
			continue;
		}

		// GodotBody2D::update_mass_properties weights each shape by the area of its broad-phase rect.
		const real_t shape_area = instance.get_godot_aabb().get_area();
		total_area += shape_area;
		weighted_origin += instance.get_transform_unscaled().get_origin() * shape_area;
	}

	return total_area > real_t(0.0) ? weighted_origin / total_area : Vector2();
}

Vector2 JoltShapedObject2D::get_center_of_mass_relative() const {
	return get_center_of_mass() - get_position();
}

Vector2 JoltShapedObject2D::get_center_of_mass_local() const {
	ERR_FAIL_NULL_V_MSG(space, Vector2(), vformat("Failed to retrieve local center of mass of '%s'. Doing so without a physics space is not supported when using Jolt Physics 2D. If this relates to a node, try adding the node to a scene tree first.", to_string()));
	return transform_linear.affine_inverse().basis_xform(get_transform().xform_inv(get_center_of_mass()));
}

Vector2 JoltShapedObject2D::get_linear_velocity() const {
	if (!in_space()) {
		return JoltConv2D::vec_to_godot(jolt_settings->mLinearVelocity);
	} else {
		return JoltConv2D::vec_to_godot(jolt_body->GetLinearVelocity());
	}
}

real_t JoltShapedObject2D::get_angular_velocity() const {
	if (!in_space()) {
		return JoltConv2D::angular_velocity_to_godot(jolt_settings->mAngularVelocity);
	} else {
		return JoltConv2D::angular_velocity_to_godot(jolt_body->GetAngularVelocity());
	}
}

Rect2 JoltShapedObject2D::get_rect() const {
	Rect2 result;
	bool first = true;

	for (const JoltShapeInstance2D &shape : shapes) {
		if (shape.is_disabled()) {
			continue;
		}

		if (first) {
			result = shape.get_rect();
			first = false;
		} else {
			result = result.merge(shape.get_rect());
		}
	}

	return get_transform_scaled().xform(result);
}

JPH::ShapeRefC JoltShapedObject2D::build_shapes(bool p_optimize_compound) {
	JPH::ShapeRefC new_shape = _try_build_shape(p_optimize_compound);

	if (new_shape == nullptr) {
		if (has_custom_center_of_mass()) {
			built_center_of_mass_local = calculate_center_of_mass_local();
			new_shape = new JPH::EmptyShape(JoltConv2D::vec_to_jolt(transform_linear.basis_xform(calculate_center_of_mass_local())));
		} else {
			built_center_of_mass_local = Vector2();
			new_shape = new JPH::EmptyShape();
		}
	}

	return new_shape;
}

void JoltShapedObject2D::_restore_shape(const Transform2D &p_linear, bool p_optimization_pending, const Vector2 &p_center_of_mass) {
	// The restored Jolt state already holds the snapshot's contacts and sleep: rebuilding the shape must not wake its
	// neighbours or drop their contact caches (restoring_shape), or the state would no longer equal the snapshot.
	restoring_shape = true;

	if (in_space() && (p_linear != transform_linear || p_optimization_pending != is_optimization_pending() || p_center_of_mass != built_center_of_mass_local)) {
		// Rebuild at the saved scale and skew, and of the saved kind: an optimized compound at once, or a mutable one with
		// its optimization queued for the next step, as at the snapshot. Jolt's restored contact cache names sub-shapes of
		// that kind. Jolt's state was restored for the shape it had, so the restore applies Jolt's saved state once more
		// after every object is rebuilt (JoltRollback2D), which puts back the exact position, rotation and motion.
		transform_linear = p_linear;
		built_center_of_mass_local = p_center_of_mass;
		commit_shapes(!p_optimization_pending);
		space->mark_restore_rebuilt_shape();
	} else {
		_set_transform_linear(p_linear);
	}

	restoring_shape = false;
}

void JoltShapedObject2D::_restore_shapes_changed(bool p_changed) {
	if (p_changed) {
		// Only whether a previous shape is kept matters until the end of the next step.
		if (previous_jolt_shape == nullptr) {
			previous_jolt_shape = jolt_shape;
		}
		_enqueue_shapes_changed();
	} else {
		previous_jolt_shape = nullptr;
		_dequeue_shapes_changed();
	}
}

void JoltShapedObject2D::commit_shapes(bool p_optimize_compound) {
	if (!in_space()) {
		_shapes_committed();
		return;
	}

	JPH::ShapeRefC new_shape = build_shapes(p_optimize_compound);
	if (new_shape == jolt_shape) {
		return;
	}

	if (previous_jolt_shape == nullptr) {
		previous_jolt_shape = jolt_shape;
	}

	jolt_shape = new_shape;

	space->get_body_iface().SetShape(jolt_body->GetID(), jolt_shape, false, JPH::EActivation::DontActivate);
	// SetShape also sets Jolt's contact-cache flag, which snapshots cannot see: keep the request here as well.
	invalidate_contact_cache();

	_enqueue_shapes_changed();

	// A body whose centre of mass differs from Jolt's wraps its compound in an OffsetCenterOfMassShape; the compound
	// inside still needs optimizing.
	const JPH::Shape *root_shape = jolt_shape;
	if (root_shape->GetSubType() == JPH::EShapeSubType::OffsetCenterOfMass) {
		root_shape = static_cast<const JPH::OffsetCenterOfMassShape *>(root_shape)->GetInnerShape();
	}

	if (!p_optimize_compound && root_shape->GetType() == JPH::EShapeType::Compound) {
		_enqueue_needs_optimization();
	} else {
		_dequeue_needs_optimization();
	}

	_shapes_committed();
}

void JoltShapedObject2D::add_shape(JoltShape2D *p_shape, const Transform2D &p_transform, bool p_disabled) {
	Transform2D shape_linear;
	const Transform2D transform_unscaled = _decompose(p_transform, shape_linear, vformat("Adding the shape at index %d to '%s'.", shapes.size(), to_string()));

	shapes.push_back(JoltShapeInstance2D(this, p_shape, transform_unscaled, shape_linear, p_disabled));

	_shapes_changed();
	_queue_godot_shape_update();
}

void JoltShapedObject2D::remove_shape(const JoltShape2D *p_shape) {
	// GodotCollisionObject2D::remove_shape removes every occurrence, first to last.
	for (uint32_t i = 0; i < shapes.size();) {
		if (shapes[i].get_shape() == p_shape) {
			_remove_shape_at(i);
		} else {
			i++;
		}
	}

	_shapes_changed();
	_queue_godot_shape_update();
}

void JoltShapedObject2D::remove_shape(int p_index) {
	ERR_FAIL_INDEX(p_index, get_shape_count());
	_remove_shape_at(p_index);

	_shapes_changed();
	_queue_godot_shape_update();
}

JoltShape2D *JoltShapedObject2D::get_shape(int p_index) const {
	ERR_FAIL_INDEX_V(p_index, get_shape_count(), nullptr);
	return shapes[p_index].get_shape();
}

void JoltShapedObject2D::set_shape(int p_index, JoltShape2D *p_shape) {
	ERR_FAIL_INDEX(p_index, get_shape_count());

	// Godot keeps the transform, disabled state and one-way settings when a shape is swapped.
	const JoltShapeInstance2D &old_shape = shapes[p_index];
	const Transform2D transform = old_shape.get_transform_unscaled();
	const Transform2D linear = old_shape.get_linear();
	const Rect2 godot_aabb = old_shape.get_godot_aabb();
	const uint32_t broad_phase_id = old_shape.get_broad_phase_id();
	const bool disabled = old_shape.is_disabled();
	const bool one_way = old_shape.is_one_way();
	const real_t one_way_margin = old_shape.get_one_way_margin();
	const Vector2 one_way_direction = old_shape.get_one_way_direction();

	shapes[p_index] = JoltShapeInstance2D(this, p_shape, transform, linear, disabled);
	shapes[p_index].set_godot_aabb(godot_aabb);
	shapes[p_index].set_broad_phase_id(broad_phase_id);
	shapes[p_index].set_one_way(one_way, one_way_margin, one_way_direction);

	_shapes_changed();
	_queue_godot_shape_update();
}

void JoltShapedObject2D::clear_shapes() {
	_unregister_godot_shapes();
	shapes.clear();

	_shapes_changed();
	_queue_godot_shape_update();
}

void JoltShapedObject2D::clear_previous_shape() {
	previous_jolt_shape = nullptr;
}

int JoltShapedObject2D::find_shape_index(uint32_t p_shape_instance_id) const {
	for (uint32_t i = 0; i < shapes.size(); ++i) {
		if (shapes[i].get_id() == p_shape_instance_id) {
			return static_cast<int>(i);
		}
	}

	return -1;
}

int JoltShapedObject2D::find_shape_index(const JPH::SubShapeID &p_sub_shape_id) const {
	ERR_FAIL_NULL_V(jolt_shape, -1);
	return find_shape_index(static_cast<uint32_t>(jolt_shape->GetSubShapeUserData(p_sub_shape_id)));
}

JoltShape2D *JoltShapedObject2D::find_shape(uint32_t p_shape_instance_id) const {
	const int shape_index = find_shape_index(p_shape_instance_id);
	return shape_index != -1 ? shapes[shape_index].get_shape() : nullptr;
}

JoltShape2D *JoltShapedObject2D::find_shape(const JPH::SubShapeID &p_sub_shape_id) const {
	const int shape_index = find_shape_index(p_sub_shape_id);
	return shape_index != -1 ? shapes[shape_index].get_shape() : nullptr;
}

const JoltShapeInstance2D *JoltShapedObject2D::get_shape_instance(int p_index) const {
	ERR_FAIL_INDEX_V(p_index, get_shape_count(), nullptr);
	return &shapes[p_index];
}

Transform2D JoltShapedObject2D::get_shape_transform_scaled(int p_index) const {
	ERR_FAIL_INDEX_V(p_index, get_shape_count(), Transform2D());
	return shapes[p_index].get_transform_scaled();
}

Transform2D JoltShapedObject2D::get_shape_transform_unscaled(int p_index) const {
	ERR_FAIL_INDEX_V(p_index, get_shape_count(), Transform2D());
	return shapes[p_index].get_transform_unscaled();
}

Vector2 JoltShapedObject2D::get_shape_scale(int p_index) const {
	ERR_FAIL_INDEX_V(p_index, get_shape_count(), Vector2());
	return shapes[p_index].get_scale();
}

void JoltShapedObject2D::set_shape_transform(int p_index, const Transform2D &p_transform) {
	ERR_FAIL_INDEX(p_index, get_shape_count());

	Transform2D new_linear;
	const Transform2D new_transform = _decompose(p_transform, new_linear, vformat("Setting the transform of the shape at index %d in '%s'.", p_index, to_string()));

	JoltShapeInstance2D &shape = shapes[p_index];

	if (shape.get_transform_unscaled() == new_transform && shape.get_linear() == new_linear) {
		return;
	}

	shape.set_transform(new_transform);
	shape.set_linear(new_linear);

	_shapes_changed();
	_queue_godot_shape_update();
}

bool JoltShapedObject2D::is_shape_disabled(int p_index) const {
	ERR_FAIL_INDEX_V(p_index, get_shape_count(), false);
	return shapes[p_index].is_disabled();
}

void JoltShapedObject2D::set_shape_disabled(int p_index, bool p_disabled) {
	ERR_FAIL_INDEX(p_index, get_shape_count());

	JoltShapeInstance2D &shape = shapes[p_index];

	if (shape.is_disabled() == p_disabled) {
		return;
	}

	// GodotCollisionObject2D::set_shape_disabled: a disabled shape leaves the broad phase at once; an enabled one enters
	// it at the next update.
	if (p_disabled) {
		shape.disable();
		if (space != nullptr) {
			_remove_godot_shape_item(shape);
		}
	} else {
		shape.enable();
	}

	_shapes_changed();
	_queue_godot_shape_update();
}

void JoltShapedObject2D::set_shape_one_way(int p_index, bool p_enabled, real_t p_margin, const Vector2 &p_direction) {
	ERR_FAIL_INDEX(p_index, get_shape_count());
	// The Jolt shape does not change: one-way contacts are filtered by the contact listener and the motion queries.
	shapes[p_index].set_one_way(p_enabled, p_margin, p_direction);

	// Godot tests one-way collision in every step's narrow phase, so a change applies at the next step. Jolt replays a
	// cached pair while the bodies stay put, without calling the listener again. Godot wakes nothing here, and neither
	// does this: a sleeping pair is not tested in either engine.
	invalidate_contact_cache();
}

bool JoltShapedObject2D::is_shape_one_way(int p_index) const {
	ERR_FAIL_INDEX_V(p_index, get_shape_count(), false);
	return shapes[p_index].is_one_way();
}
