// Test-only regression export; never install it in a release addon.
#include "box2d_physics_server_2d.h"
#include <godot_cpp/core/defs.hpp>
#include <godot_cpp/godot.hpp>
#include <cstdint>
#include <cstdio>

extern "C" GDE_EXPORT int quality_box2d_attached_probe() {
    auto *server = Box2DPhysicsServer2D::get_singleton();
    if (!server) return -1;
    const RID space = server->_space_create();
    const RID body = server->_body_create();
    const RID shape = server->_circle_shape_create();
    const RID other = server->_circle_shape_create();
    server->_shape_set_data(shape, real_t(1));
    server->_shape_set_data(other, real_t(2));
    server->_space_set_active(space, false);
    server->_body_set_space(body, space);
    server->_body_add_shape(body, shape, Transform2D(), false);
    auto *object = server->get_body(body);
    int bits = 0;
    const auto &first = object->get_shapes()[0];
    if (first.get_shape_ids().size() == 1) {
        const b2ShapeId native = first.get_shape_ids()[0];
        if (b2Shape_IsValid(native) && b2Shape_GetUserData(native) == &first) bits |= 1;
        auto previous = reinterpret_cast<std::uintptr_t>(&first);
        bool moved = false, valid = true, matches = true;
        for (int i = 0; i < 128; ++i) {
            server->_body_add_shape(body, shape, Transform2D(), false);
            const auto &current = object->get_shapes()[0];
            auto address = reinterpret_cast<std::uintptr_t>(&current);
            if (address != previous) {
                moved = true;
                valid = valid && b2Shape_IsValid(native);
                // The old address is only compared, never dereferenced.
                matches = matches && b2Shape_IsValid(native) && b2Shape_GetUserData(native) == &current;
            }
            previous = address;
        }
        if (moved) bits |= 2;
        if (valid) bits |= 4;
        if (moved && matches) bits |= 8;
        std::printf("QUALITY_BOX2D_ATTACHED growth_observed=%d identity_matches=%d\n", moved, matches);
    }
    // Independent attached world: removal shifts the second live native shape.
    const RID shifted_body = server->_body_create();
    server->_body_set_space(shifted_body, space);
    server->_body_add_shape(shifted_body, shape, Transform2D(), false);
    server->_body_add_shape(shifted_body, other, Transform2D(), false);
    auto *shifted = server->get_body(shifted_body);
    if (shifted->get_shapes()[1].get_shape_ids().size() == 1) {
        const b2ShapeId native = shifted->get_shapes()[1].get_shape_ids()[0];
        const auto old_address = reinterpret_cast<std::uintptr_t>(&shifted->get_shapes()[1]);
        server->_body_remove_shape(shifted_body, 0);
        const auto &current = shifted->get_shapes()[0];
        if (reinterpret_cast<std::uintptr_t>(&current) != old_address && b2Shape_IsValid(native)) bits |= 16;
        if (b2Shape_IsValid(native) && b2Shape_GetUserData(native) == &current) bits |= 32;
    }
    // Resource-based removal uses the other central reindex caller.
    server->_body_add_shape(shifted_body, shape, Transform2D(), false);
    server->_body_add_shape(shifted_body, other, Transform2D(), false);
    shifted->remove_shape(server->get_shape(other));
    if (shifted->get_shapes().size() == 1 && shifted->get_shapes()[0].get_shape_ids().size() == 1) {
        const auto &current = shifted->get_shapes()[0];
        const b2ShapeId native = current.get_shape_ids()[0];
        if (b2Shape_IsValid(native) && b2Shape_GetUserData(native) == &current) bits |= 64;
    }
    server->_free_rid(shifted_body);
    server->_free_rid(body);
    server->_free_rid(shape);
    server->_free_rid(other);
    server->_free_rid(space);
    return bits;
}
