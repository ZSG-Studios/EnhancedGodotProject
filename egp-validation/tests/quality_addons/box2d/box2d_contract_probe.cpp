// Test-only: add to egp-addon-box2d in the frozen fixture graph, never release.
// Executes real server/shape methods in the loaded production translation units.
#include "box2d_physics_server_2d.h"
#include <godot_cpp/core/defs.hpp>
#include <godot_cpp/godot.hpp>
#include <thread>
#include <cstdio>

extern "C" GDE_EXPORT int quality_box2d_contract_probe() {
    Box2DPhysicsServer2D *server = Box2DPhysicsServer2D::get_singleton();
    if (!server) return -1;
    int passed = 0;

    RID owner_shape = server->_circle_shape_create();
    server->_free_rid(owner_shape);
    if (server->get_shape(owner_shape) == nullptr) passed |= 1;

    // No attached shapes/world: predecessor failure is deterministic without a race/crash.
    RID deferred_shape = server->_circle_shape_create();
    std::thread finalizer_equivalent([server, deferred_shape]() { server->_free_rid(deferred_shape); });
    finalizer_equivalent.join();
    if (server->get_shape(deferred_shape) != nullptr) passed |= 2;
    server->_flush_queries();
    if (server->get_shape(deferred_shape) == nullptr) passed |= 4;

    RID body_rid = server->_body_create();
    RID shape_rid = server->_rectangle_shape_create();
    server->_body_set_state(body_rid, PhysicsServer2D::BODY_STATE_TRANSFORM,
        Transform2D(Math::deg_to_rad(real_t(30.0)), Vector2()));
    server->_body_add_shape(body_rid, shape_rid,
        Transform2D(0.0, Vector2(2.0, 1.0), 0.0, Vector2()), false);
    server->_body_set_shape_as_one_way_collision(body_rid, 0, true, 0.0, Vector2(0.0, 1.0));
    const Box2DShapeInstance &instance = server->get_body(body_rid)->get_shapes()[0];
    const Vector2 normal(0.8, 0.6);
    if (instance.should_filter_one_way_collision(normal) &&
        instance.should_filter_one_way_collision(Vector2(), normal, 0.0)) passed |= 8;
    if (!instance.should_filter_one_way_collision(-normal) &&
        !instance.should_filter_one_way_collision(Vector2(), -normal, 0.0)) passed |= 16;
    server->_body_set_state(body_rid, PhysicsServer2D::BODY_STATE_TRANSFORM, Transform2D());
    if (!instance.should_filter_one_way_collision(Vector2(0.0, -1.0)) &&
        instance.should_filter_one_way_collision(Vector2(0.0, 1.0))) passed |= 32;
    server->_free_rid(body_rid);
    server->_free_rid(shape_rid);
    return passed;
}

namespace {
bool filters_both(const Box2DShapeInstance &instance, const Vector2 &normal, bool expected) {
    return instance.should_filter_one_way_collision(normal) == expected &&
        instance.should_filter_one_way_collision(Vector2(), normal, 0.0) == expected;
}
struct QualityRidToken { RID shape; };
}

extern "C" GDE_EXPORT int quality_box2d_direction_probe() {
    auto *server = Box2DPhysicsServer2D::get_singleton();
    if (!server) return -1;
    int passed = 0;
    RID body = server->_body_create(), shape = server->_rectangle_shape_create();
    RID other_shape = server->_rectangle_shape_create();
    server->_body_add_shape(body, shape, Transform2D(), true);
    auto instance = [&]() -> const Box2DShapeInstance & { return server->get_body(body)->get_shapes()[0]; };
    auto horizontal = [&](bool positive) {
        return filters_both(instance(), Vector2(1, 0), positive) && filters_both(instance(), Vector2(-1, 0), !positive);
    };
    server->_body_set_shape_as_one_way_collision(body, 0, true, 0, Vector2(0, 1));
    if (filters_both(instance(), Vector2(0, -1), false) && filters_both(instance(), Vector2(0, 1), true)) passed |= 1;
    server->_body_set_shape_as_one_way_collision(body, 0, true, 0, Vector2(1, 0));
    if (horizontal(true)) passed |= 2;
    server->_body_set_shape_as_one_way_collision(body, 0, true, 0, Vector2(-1, 0));
    if (horizontal(false)) passed |= 4;
    server->_body_set_shape_as_one_way_collision(body, 0, true, 0, Vector2(5, 0));
    if (horizontal(true)) passed |= 8;
    server->_body_set_state(body, PhysicsServer2D::BODY_STATE_TRANSFORM, Transform2D(Math::deg_to_rad(real_t(30)), Vector2()));
    server->_body_set_shape_transform(body, 0, Transform2D(0, Vector2(2, 1), 0, Vector2()));
    if (filters_both(instance(), Vector2(1, 0), true) && filters_both(instance(), Vector2(-1, 0), false)) passed |= 16;
    server->_body_set_state(body, PhysicsServer2D::BODY_STATE_TRANSFORM, Transform2D());
    server->_body_set_shape_transform(body, 0, Transform2D());
    server->_body_set_shape_as_one_way_collision(body, 0, true, 0, Vector2(0, -1));
    if (filters_both(instance(), Vector2(0, -1), true) && filters_both(instance(), Vector2(0, 1), false)) passed |= 32;
    server->_body_set_shape_as_one_way_collision(body, 0, true, 0, Vector2(-1, 0));
    {
        auto &slot = const_cast<Box2DShapeInstance &>(instance());
        Box2DShapeInstance moved(std::move(slot));
        bool constructor_ok = filters_both(moved, Vector2(1, 0), false) && filters_both(moved, Vector2(-1, 0), true);
        slot = std::move(moved);
        if (constructor_ok && horizontal(false)) passed |= 64;
    }
    const void *before_growth = &instance();
    for (int i = 0; i < 64; ++i) server->_body_add_shape(body, shape, Transform2D(), true);
    if (horizontal(false)) passed |= 128;
    std::printf("QUALITY_BOX2D_REALLOCATION observed=%d\n", before_growth != &instance());
    server->_body_set_shape_as_one_way_collision(body, 1, true, 0, Vector2(-1, 0));
    server->_body_remove_shape(body, 0);
    if (horizontal(false)) passed |= 256;
    server->_body_set_shape(body, 0, other_shape);
    if (horizontal(false)) passed |= 512;
    server->_body_clear_shapes(body);
    server->_body_add_shape(body, shape, Transform2D(), true);
    server->get_body(body)->set_shape_one_way_collision(0, true, 0);
    if (filters_both(instance(), Vector2(0, -1), false) && filters_both(instance(), Vector2(0, 1), true)) passed |= 1024;
    RID second = server->_body_create();
    server->_body_add_shape(second, shape, Transform2D(), true);
    server->_body_set_shape_as_one_way_collision(body, 0, true, 0, Vector2(1, 0));
    server->_body_set_shape_as_one_way_collision(second, 0, true, 0, Vector2(-1, 0));
    const auto &second_instance = server->get_body(second)->get_shapes()[0];
    if (horizontal(true) && filters_both(second_instance, Vector2(1, 0), false) && filters_both(second_instance, Vector2(-1, 0), true)) passed |= 2048;
    server->_free_rid(body); server->_free_rid(second);
    server->_free_rid(shape); server->_free_rid(other_shape);
    server->_flush_queries();
    return passed;
}

extern "C" GDE_EXPORT void *quality_box2d_callback_token_create() {
    return new QualityRidToken{Box2DPhysicsServer2D::get_singleton()->_circle_shape_create()};
}
extern "C" GDE_EXPORT int quality_box2d_callback_token_owned(void *p_token) {
    return Box2DPhysicsServer2D::get_singleton()->get_shape(static_cast<QualityRidToken *>(p_token)->shape) != nullptr;
}
extern "C" GDE_EXPORT void quality_box2d_callback_token_request(void *p_token) {
    Box2DPhysicsServer2D::get_singleton()->_free_rid(static_cast<QualityRidToken *>(p_token)->shape);
}
extern "C" GDE_EXPORT void quality_box2d_callback_token_destroy(void *p_token) {
    auto *token = static_cast<QualityRidToken *>(p_token);
    if (Box2DPhysicsServer2D::get_singleton()->get_shape(token->shape))
        Box2DPhysicsServer2D::get_singleton()->_free_rid(token->shape);
    delete token;
}
extern "C" GDE_EXPORT void quality_box2d_flush_owner_queries() {
    Box2DPhysicsServer2D::get_singleton()->_flush_queries();
}
