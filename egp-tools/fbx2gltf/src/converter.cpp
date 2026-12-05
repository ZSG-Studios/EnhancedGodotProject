#include "converter.hpp"
#include "animation.hpp"
#include "materials.hpp"
#include "worker_pool.hpp"

#include <meshoptimizer.h>
#include <ufbx.h>

#include <algorithm>
#include <array>
#include <bit>
#include <chrono>
#include <cmath>
#include <cstring>
#include <future>
#include <limits>
#include <map>
#include <memory>
#include <numbers>
#include <stdexcept>
#include <unordered_map>

#include <windows.h>

namespace egp {
namespace {

using Clock = std::chrono::steady_clock;
using Bytes = std::vector<std::uint8_t>;

double elapsed(Clock::time_point started) {
    return std::chrono::duration<double, std::milli>(Clock::now() - started).count();
}

std::string str(ufbx_string value) { return {value.data, value.length}; }

template<class T>
std::span<const std::uint8_t> bytes(std::span<const T> values) {
    return {reinterpret_cast<const std::uint8_t*>(values.data()), values.size_bytes()};
}

std::size_t count_for(std::size_t size, int components) {
    if (size == 0 || components <= 0 || size % static_cast<unsigned>(components)) {
        throw std::runtime_error("Invalid glTF accessor dimensions");
    }
    return size / static_cast<unsigned>(components);
}

struct FbxThreads {
    explicit FbxThreads(WorkerPool& workers) : pool(workers) {}

    WorkerPool& pool;
    std::array<std::vector<std::future<void>>, UFBX_THREAD_GROUP_COUNT> groups;

    static void run(void* user, ufbx_thread_pool_context context, std::uint32_t group,
        std::uint32_t start, std::uint32_t count) noexcept {
        auto& self = *static_cast<FbxThreads*>(user);
        auto& futures = self.groups[group];
        const auto grain = std::max(1u, count / (2 * self.pool.count()));
        for (std::uint32_t offset = 0; offset < count; offset += std::min(grain, count - offset)) {
            const auto batch_count = std::min(grain, count - offset);
            auto task = [context, first = start + offset, batch_count] {
                for (auto index = first; index < first + batch_count; ++index) {
                    ufbx_thread_pool_run_task(context, index);
                }
            };
            try {
                if (futures.size() == futures.capacity()) futures.reserve(futures.size() * 2 + 1);
                futures.push_back(self.pool.submit(task));
            } catch (...) {
                task();
            }
        }
    }

    static void wait(void* user, ufbx_thread_pool_context, std::uint32_t group, std::uint32_t) noexcept {
        auto& self = *static_cast<FbxThreads*>(user);
        for (auto& future : self.groups[group]) self.pool.join(future);
        self.groups[group].clear();
    }
};

using Scene = std::unique_ptr<ufbx_scene, decltype(&ufbx_free_scene)>;

std::string fbx_error(const ufbx_error& error) {
    std::array<char, 2048> message{};
    ufbx_format_error(message.data(), message.size(), &error);
    return message.data();
}

Scene load(const fs::path& path, WorkerPool& pool) {
    ufbx_load_opts opts{};
    opts.target_axes = ufbx_axes_right_handed_y_up;
    opts.target_camera_axes = ufbx_axes_right_handed_y_up;
    opts.target_light_axes = ufbx_axes_right_handed_y_up;
    opts.target_unit_meters = 1.0;
    opts.space_conversion = UFBX_SPACE_CONVERSION_MODIFY_GEOMETRY;
    opts.geometry_transform_handling = UFBX_GEOMETRY_TRANSFORM_HANDLING_HELPER_NODES;
    opts.inherit_mode_handling = UFBX_INHERIT_MODE_HANDLING_HELPER_NODES;
    opts.generate_missing_normals = true;
    opts.clean_skin_weights = true;
    opts.use_blender_pbr_material = true;
    opts.node_depth_limit = 512;
    FbxThreads threads(pool);
    if (pool.count() > 1) {
        opts.thread_opts.pool.user = &threads;
        opts.thread_opts.pool.run_fn = FbxThreads::run;
        opts.thread_opts.pool.wait_fn = FbxThreads::wait;
    }
    const auto name = utf8(path);
    ufbx_error error{};
    Scene scene(ufbx_load_file_len(name.data(), name.size(), &opts, &error), ufbx_free_scene);
    if (!scene) throw std::runtime_error(fbx_error(error));
    return scene;
}

Json vector_json(ufbx_vec3 value) { return Json{value.x, value.y, value.z}; }

Json node_json(const ufbx_node& node, const NodeIndices& indices) {
    Json data = Json::object();
    if (node.name.length) data["name"] = str(node.name);
    const auto& [position, rotation, scale] = node.local_transform;
    if (position.x != 0 || position.y != 0 || position.z != 0) data["translation"] = vector_json(position);
    if (rotation.x != 0 || rotation.y != 0 || rotation.z != 0 || rotation.w != 1) {
        data["rotation"] = Json{rotation.x, rotation.y, rotation.z, rotation.w};
    }
    if (scale.x != 1 || scale.y != 1 || scale.z != 1) data["scale"] = vector_json(scale);
    if (node.children.count) {
        Json children = Json::array();
        for (const auto* child : node.children) children.push(indices.at(child));
        data["children"] = std::move(children);
    }
    return data;
}

void camera(Asset& asset, Json& node, const ufbx_camera& source) {
    Json value = Json::object();
    if (source.name.length) value["name"] = str(source.name);
    if (source.projection_mode == UFBX_PROJECTION_MODE_ORTHOGRAPHIC) {
        value["type"] = "orthographic";
        auto& projection = value["orthographic"];
        projection["xmag"] = source.orthographic_size.x * 0.5;
        projection["ymag"] = source.orthographic_size.y * 0.5;
        projection["znear"] = source.near_plane;
        projection["zfar"] = source.far_plane;
    } else {
        value["type"] = "perspective";
        auto& projection = value["perspective"];
        if (source.aspect_ratio > 0) projection["aspectRatio"] = source.aspect_ratio;
        projection["yfov"] = source.field_of_view_deg.y * std::numbers::pi / 180.0;
        projection["znear"] = source.near_plane;
        if (source.far_plane > source.near_plane) projection["zfar"] = source.far_plane;
    }
    node["camera"] = asset.cameras.size();
    asset.cameras.push(std::move(value));
}

void light(Asset& asset, Json& node, const ufbx_light& source, std::vector<std::string>& losses) {
    Json value = Json::object();
    const auto name = str(source.name);
    if (!name.empty()) value["name"] = name;
    switch (source.type) {
    case UFBX_LIGHT_POINT: value["type"] = "point"; break;
    case UFBX_LIGHT_DIRECTIONAL: value["type"] = "directional"; break;
    case UFBX_LIGHT_SPOT: {
        value["type"] = "spot";
        const auto outer = std::clamp(source.outer_angle * std::numbers::pi / 360.0, 0.000001, std::numbers::pi / 2.0);
        const auto inner = std::clamp(source.inner_angle * std::numbers::pi / 360.0, 0.0, outer - 0.0000001);
        value["spot"]["innerConeAngle"] = inner;
        value["spot"]["outerConeAngle"] = outer;
        break;
    }
    default:
        losses.push_back("Light '" + name + "': unsupported non-punctual light");
        return;
    }
    if (source.type != UFBX_LIGHT_DIRECTIONAL && source.decay != UFBX_LIGHT_DECAY_QUADRATIC) {
        losses.push_back("Light '" + name + "': converted FBX falloff to glTF inverse-square falloff");
    }
    value["color"] = vector_json(source.color);
    value["intensity"] = source.cast_light ? source.intensity : 0.0;
    node["extensions"]["KHR_lights_punctual"]["light"] = asset.lights.size();
    asset.lights.push(std::move(value));
    asset.extensions.insert("KHR_lights_punctual");
}

struct Primitive {
    const ufbx_mesh* mesh;
    const ufbx_mesh_part* part;
    int material_index;
    int tangent_uv;
    int mode;
    bool preserve_order;
    bool bind_points;
};

struct VertexStream {
    std::string attribute;
    unsigned offset;
    int components;
    const char* type;
};

struct Geometry {
    std::vector<float> vertices;
    std::vector<std::uint32_t> indices;
    std::vector<VertexStream> streams;
    unsigned stride = 0;
};

void store(float* destination, ufbx_vec3 value) {
    destination[0] = static_cast<float>(value.x);
    destination[1] = static_cast<float>(value.y);
    destination[2] = static_cast<float>(value.z);
}

void color(float* destination, ufbx_vec4 value) {
    destination[0] = static_cast<float>(std::clamp(value.x, 0.0, 1.0));
    destination[1] = static_cast<float>(std::clamp(value.y, 0.0, 1.0));
    destination[2] = static_cast<float>(std::clamp(value.z, 0.0, 1.0));
    destination[3] = static_cast<float>(std::clamp(value.w, 0.0, 1.0));
}

ufbx_vec3 normal(ufbx_vec3 value) {
    auto length = std::hypot(value.x, value.y, value.z);
    if (length == 0.0) return ufbx_vec3{0.0, 1.0, 0.0};
    return ufbx_vec3{value.x / length, value.y / length, value.z / length};
}

std::size_t vertex_remap(const Geometry& geometry, std::vector<std::uint32_t>& map) {
    const auto stride = geometry.stride;
    if (stride * sizeof(float) <= 256) {
        return meshopt_generateVertexRemap(map.data(), nullptr, map.size(), geometry.vertices.data(), map.size(),
            stride * sizeof(float));
    }
    auto hash = [&](std::uint32_t i) {
        const float* row = geometry.vertices.data() + static_cast<std::size_t>(i) * stride;
        std::size_t value = 14695981039346656037ull;
        for (unsigned j = 0; j < stride; ++j) value = (value ^ std::bit_cast<std::uint32_t>(row[j])) * 1099511628211ull;
        return value;
    };
    auto equal = [&](std::uint32_t a, std::uint32_t b) {
        return std::memcmp(geometry.vertices.data() + static_cast<std::size_t>(a) * stride,
            geometry.vertices.data() + static_cast<std::size_t>(b) * stride, stride * sizeof(float)) == 0;
    };
    std::unordered_map<std::uint32_t, std::uint32_t, decltype(hash), decltype(equal)> unique(0, hash, equal);
    unique.reserve(map.size());
    for (std::size_t vertex = 0; vertex < map.size(); ++vertex) {
        auto [it, inserted] = unique.try_emplace(static_cast<std::uint32_t>(vertex), static_cast<std::uint32_t>(unique.size()));
        map[vertex] = it->second;
    }
    return unique.size();
}

Geometry geometry_for(const Primitive& input, WorkerPool& pool) {
    const auto& mesh = *input.mesh;
    auto& part = *input.part;
    Geometry output;
    const unsigned corners_per_face = input.mode == 4 ? 3 : input.mode == 1 ? 2 : 1;
    std::vector<std::uint32_t> corners;
    corners.reserve(input.mode == 4 ? part.num_triangles * 3 : input.mode == 1 ? part.num_line_faces * 2 : part.num_point_faces);
    for (auto face_index : part.face_indices) {
        if (mesh.face_hole.count && mesh.face_hole[face_index]) continue;
        auto face = mesh.faces[face_index];
        if (input.mode == 4 && face.num_indices >= 3) {
            if (face.num_indices == 3) {
                for (unsigned i = 0; i < 3; ++i) corners.push_back(face.index_begin + i);
            } else {
                const auto offset = corners.size();
                const auto count = 3ull * (face.num_indices - 2);
                corners.resize(offset + count);
                const auto triangles = ufbx_triangulate_face(corners.data() + offset, count, &mesh, face);
                if (!triangles) throw std::runtime_error("Could not triangulate mesh '" + str(mesh.name) + "'");
                corners.resize(offset + 3ull * triangles);
            }
        } else if (input.mode != 4 && face.num_indices == corners_per_face) {
            for (unsigned i = 0; i < corners_per_face; ++i) corners.push_back(face.index_begin + i);
        }
    }
    if (corners.empty()) return output;
    if (corners.size() > std::numeric_limits<std::uint32_t>::max()) {
        throw std::runtime_error("Mesh exceeds the 32-bit vertex index limit");
    }

    auto stream = [&](std::string name, int components, const char* type) {
        const auto offset = output.stride;
        output.streams.push_back({std::move(name), offset, components, type});
        output.stride += static_cast<unsigned>(components);
        return offset;
    };
    const unsigned position_offset = stream("POSITION", 3, "VEC3");
    const unsigned normal_offset = mesh.vertex_normal.exists ? stream("NORMAL", 3, "VEC3") : 0;
    std::vector<std::pair<const ufbx_vertex_vec2*, unsigned>> uvs;
    unsigned tangent_uv_offset = 0;
    for (std::size_t index = 0; index < mesh.uv_sets.count; ++index) {
        const auto& uv = mesh.uv_sets[index].vertex_uv;
        if (!uv.exists) continue;
        auto offset = stream("TEXCOORD_" + std::to_string(index), 2, "VEC2");
        uvs.emplace_back(&uv, offset);
        if (input.tangent_uv >= 0 && index == static_cast<std::size_t>(input.tangent_uv)) tangent_uv_offset = offset;
    }
    const ufbx_vertex_vec3* tangent = &mesh.vertex_tangent;
    const ufbx_vertex_vec3* bitangent = &mesh.vertex_bitangent;
    if (input.tangent_uv >= 0 && static_cast<std::size_t>(input.tangent_uv) < mesh.uv_sets.count) {
        const auto& set = mesh.uv_sets[static_cast<std::size_t>(input.tangent_uv)];
        tangent = &set.vertex_tangent;
        bitangent = &set.vertex_bitangent;
    }
    const bool from_fbx = normal_offset && tangent->exists && bitangent->exists;
    const bool generate = !from_fbx && input.mode == 4 && normal_offset && tangent_uv_offset;
    const unsigned tangent_offset = from_fbx || generate ? stream("TANGENT", 4, "VEC4") : 0;
    std::vector<std::pair<const ufbx_vertex_vec4*, unsigned>> colors;
    unsigned color_set = 0;
    for (const auto& set : mesh.color_sets) {
        if (set.vertex_color.exists) {
            colors.emplace_back(&set.vertex_color, stream("COLOR_" + std::to_string(color_set++), 4, "VEC4"));
        }
    }
    const auto control_offset = output.stride;
    if (input.bind_points) ++output.stride;
    output.vertices.resize(corners.size() * output.stride);
    auto read_corner = [&](std::size_t i) {
        auto index = corners[i];
        float* row = output.vertices.data() + i * output.stride;
        store(row + position_offset, ufbx_get_vertex_vec3(&mesh.vertex_position, index));
        if (normal_offset) store(row + normal_offset, normal(ufbx_get_vertex_vec3(&mesh.vertex_normal, index)));
        for (const auto& [uv, offset] : uvs) {
            auto v = ufbx_get_vertex_vec2(uv, index);
            row[offset] = static_cast<float>(v.x);
            row[offset + 1] = static_cast<float>(1.0 - v.y);
        }
        for (const auto& [value, offset] : colors) color(row + offset, ufbx_get_vertex_vec4(value, index));
        if (input.bind_points) row[control_offset] = std::bit_cast<float>(mesh.vertex_indices[index]);
        if (from_fbx) {
            const auto n = normal(ufbx_get_vertex_vec3(&mesh.vertex_normal, index));
            auto t = ufbx_get_vertex_vec3(tangent, index);
            const auto b = ufbx_get_vertex_vec3(bitangent, index);
            const auto projection = n.x * t.x + n.y * t.y + n.z * t.z;
            t = normal(ufbx_vec3{t.x - n.x * projection, t.y - n.y * projection, t.z - n.z * projection});
            const auto orientation = (n.y * t.z - n.z * t.y) * b.x +
                (n.z * t.x - n.x * t.z) * b.y + (n.x * t.y - n.y * t.x) * b.z;
            store(row + tangent_offset, t);
            row[tangent_offset + 3] = orientation < 0 ? 1.0f : -1.0f;
        }
    };
    constexpr std::size_t chunk_size = 16 * 1024;
    pool.parallel((corners.size() + chunk_size - 1) / chunk_size, [&](std::size_t chunk) {
        const auto start = chunk * chunk_size;
        const auto end = std::min(corners.size(), start + chunk_size);
        for (auto i = start; i < end; ++i) read_corner(i);
    });

    if (generate) {
        std::vector<float> tangents(corners.size() * 4);
        const auto stride = output.stride * sizeof(float);
        meshopt_generateTangents(tangents.data(), nullptr, corners.size(), output.vertices.data(), corners.size(), stride,
            output.vertices.data() + normal_offset, stride, output.vertices.data() + tangent_uv_offset, stride,
            meshopt_TangentCompatible);
        for (std::size_t i = 0; i < corners.size(); ++i) {
            std::copy_n(tangents.data() + i * 4, 4, output.vertices.data() + i * output.stride + tangent_offset);
        }
    }

    std::vector<std::uint32_t> remap(corners.size());
    const auto vertex_count = vertex_remap(output, remap);
    output.indices = remap;
    if (!input.preserve_order && input.mode == 4) {
        meshopt_optimizeVertexCache(output.indices.data(), output.indices.data(), output.indices.size(), vertex_count);
    }
    std::vector<std::uint32_t> fetch(vertex_count);
    meshopt_optimizeVertexFetchRemap(fetch.data(), output.indices.data(), output.indices.size(), vertex_count);
    std::vector<float> sorted(vertex_count * output.stride);
    std::vector<bool> copied(vertex_count);
    for (std::size_t i = 0; i < corners.size(); ++i) {
        auto index = fetch[remap[i]];
        if (!copied[index]) {
            std::copy_n(output.vertices.data() + i * output.stride, output.stride,
                sorted.data() + static_cast<std::size_t>(index) * output.stride);
            copied[index] = true;
        }
    }
    for (auto& index : output.indices) index = fetch[index];
    output.vertices = std::move(sorted);
    return output;
}

Json finish_primitive(Asset& asset, const Primitive& input, const Geometry& geometry, const SkinData& skin, const MorphData& morph) {
    Json item = Json::object();
    Json attributes = Json::object();
    const auto vertices = geometry.vertices.size() / geometry.stride;
    std::vector<float> values;
    for (const auto& stream : geometry.streams) {
        values.clear();
        values.reserve(vertices * static_cast<unsigned>(stream.components));
        for (std::size_t i = 0; i < vertices; ++i) {
            const auto* begin = geometry.vertices.data() + i * geometry.stride + stream.offset;
            values.insert(values.end(), begin, begin + stream.components);
        }
        attributes[stream.attribute] = asset.add_float_accessor(values, stream.components, stream.type,
            stream.attribute == "POSITION", 34962, true);
    }
    if (input.bind_points) {
        std::vector<std::uint32_t> control_points;
        control_points.reserve(vertices);
        for (std::size_t index = 0; index < vertices; ++index) {
            control_points.push_back(std::bit_cast<std::uint32_t>(geometry.vertices[(index + 1) * geometry.stride - 1]));
        }
        if (!skin.joints.empty()) add_skin_attributes(asset, attributes, skin, control_points);
        if (!morph.targets.empty()) item["targets"] = add_morph_targets(asset, morph, control_points);
    }
    item["attributes"] = std::move(attributes);
    item["indices"] = asset.add_indices(geometry.indices, vertices, input.preserve_order || input.mode != 4);
    if (input.material_index >= 0) item["material"] = input.material_index;
    if (input.mode != 4) item["mode"] = input.mode;
    return item;
}

struct MeshVariant {
    const ufbx_mesh* source;
    SkinData skin;
    MorphData morph;
    std::vector<Primitive> parts;
    std::vector<const ufbx_node*> nodes;
};

std::vector<int> mesh_key(const ufbx_node& node, const ufbx_mesh& mesh) {
    std::vector<int> key;
    key.reserve(node.materials.count + 1);
    key.push_back(static_cast<int>(mesh.element_id));
    for (const auto* material : node.materials) key.push_back(material ? static_cast<int>(material->element_id) : -1);
    return key;
}

class Stage {
public:
    explicit Stage(const fs::path& destination) : destination_(destination) {
        fs::create_directories(destination.parent_path());
        if (fs::exists(destination)) throw std::runtime_error("Output already exists: " + utf8(destination));
        static std::atomic_uint64_t sequence{0};
        for (;;) {
            path = destination.parent_path() / (".fbx2gltf-stage-" + std::to_string(GetCurrentProcessId()) +
                "-" + std::to_string(sequence.fetch_add(1)));
            if (fs::create_directory(path)) break;
        }
    }

    ~Stage() {
        if (!path.empty()) {
            std::error_code ignored;
            fs::remove_all(path, ignored);
        }
    }

    void publish() {
        fs::rename(path, destination_);
        path.clear();
    }

    fs::path path;

private:
    fs::path destination_;
};

void encode(BufferView& view) {
    if (!view.mode) return;
    const std::string_view mode = view.mode;
    if (mode != "ATTRIBUTES") return;
    const auto stride = static_cast<std::size_t>(view.compression_stride);
    view.compressed.resize(meshopt_encodeVertexBufferBound(view.count, stride));
    const auto size = meshopt_encodeVertexBufferLevel(view.compressed.data(), view.compressed.size(),
        view.bytes.data(), view.count, stride, 2, 0);
    if (!size) throw std::runtime_error("Meshoptimizer could not encode a vertex stream");
    view.compressed.resize(size);
}

void assemble(Asset& asset, const ufbx_scene& scene, const Job& job, const Options& options,
    WorkerPool& pool, Result& result) {
    auto material_started = Clock::now();
    using OwnedMesh = std::unique_ptr<ufbx_mesh, decltype(&ufbx_free_mesh)>;
    std::vector<OwnedMesh> generated;
    std::unordered_map<const ufbx_element*, const ufbx_mesh*> baked_surfaces;
    Materials materials(asset, options, job.input, result.losses);
    NodeIndices indices;
    std::vector<const ufbx_node*> nodes;
    for (const auto* node : scene.nodes) {
        if (node->is_root) continue;
        indices.emplace(node, static_cast<int>(nodes.size()));
        nodes.push_back(node);
    }
    for (const auto* node : nodes) asset.nodes.push(node_json(*node, indices));
    std::vector<MeshVariant> variants;
    std::map<std::vector<int>, std::size_t> variants_by_key;
    MaterialIndices material_indices;
    for (const auto* node : nodes) {
        auto index = indices.at(node);
        auto& json = asset.nodes[static_cast<std::size_t>(index)];
        if (!node->parent || node->parent->is_root) asset.roots.push(index);
        if (node->camera) camera(asset, json, *node->camera);
        if (node->light) light(asset, json, *node->light, result.losses);
        if (!node->visible) {
            json["extensions"]["KHR_node_visibility"]["visible"] = false;
            asset.extensions.insert("KHR_node_visibility");
        }
        if (node->all_attribs.count > 1) {
            result.losses.push_back("Node '" + str(node->name) + "': multiple FBX attachments on a single node");
        }
        auto* mesh = static_cast<const ufbx_mesh*>(node->mesh);
        if (!mesh && node->attrib) {
            if (auto* surface = ufbx_as_nurbs_surface(node->attrib)) {
                if (auto found = baked_surfaces.find(node->attrib); found != baked_surfaces.end()) {
                    mesh = found->second;
                } else {
                    ufbx_error error{};
                    OwnedMesh tessellated(ufbx_tessellate_nurbs_surface(surface, nullptr, &error), ufbx_free_mesh);
                    if (!tessellated) throw std::runtime_error("NURBS tessellation: " + fbx_error(error));
                    mesh = tessellated.get();
                    generated.push_back(std::move(tessellated));
                    baked_surfaces.emplace(node->attrib, mesh);
                    result.losses.push_back("Node '" + str(node->name) + "': tessellated NURBS surface");
                }
            } else if (!node->camera && !node->light && !node->bone && node->attrib_type != UFBX_ELEMENT_EMPTY) {
                result.losses.push_back("Node '" + str(node->name) + "': unsupported FBX attachment type " +
                    std::to_string(node->attrib_type));
            }
        }
        if (!mesh || !mesh->num_indices) continue;
        auto key = mesh_key(*node, *mesh);
        if (mesh != node->mesh) key.front() = static_cast<int>(node->attrib->element_id);
        auto [where, inserted] = variants_by_key.try_emplace(std::move(key), variants.size());
        if (inserted) {
            MeshVariant variant{mesh, prepare_skin(*mesh, indices, result.losses), prepare_morphs(*mesh, result.losses), {}, {}};
            if (mesh->cache_deformers.count) result.losses.push_back("Mesh '" + str(mesh->name) + "': point cache requires source-app baking");
            if (mesh->subdivision_render_levels && mesh->subdivision_display_mode != UFBX_SUBDIVISION_DISPLAY_DISABLED) {
                result.losses.push_back("Mesh '" + str(mesh->name) + "': exported subdivision control cage");
            }
            for (const auto& part : mesh->material_parts) {
                if (!part.num_triangles && !part.num_line_faces && !part.num_point_faces) continue;
                const auto* material = part.index < node->materials.count ? node->materials[part.index] :
                    (part.index < mesh->materials.count ? mesh->materials[part.index] : nullptr);
                const auto material_index = materials.add(material, mesh);
                if (material && material_index >= 0) material_indices[material].push_back(material_index);
                const auto tangent_uv = materials.tangent_uv(material_index);
                const auto preserve_order = materials.is_blended(material_index);
                const auto bind_points = !variant.skin.joints.empty() || !variant.morph.targets.empty();
                if (part.num_triangles) variant.parts.push_back({mesh, &part, material_index, tangent_uv, 4, preserve_order, bind_points});
                if (part.num_line_faces) variant.parts.push_back({mesh, &part, material_index, tangent_uv, 1, true, bind_points});
                if (part.num_point_faces) variant.parts.push_back({mesh, &part, material_index, tangent_uv, 0, true, bind_points});
            }
            variants.push_back(std::move(variant));
        }
        variants[where->second].nodes.push_back(node);
    }
    result.material_ms = elapsed(material_started);

    auto geometry_started = Clock::now();
    NodeIndices morph_nodes;
    std::vector<std::pair<std::size_t, const Primitive*>> work;
    std::vector<Json> primitives(variants.size(), Json::array());
    for (std::size_t index = 0; index < variants.size(); ++index) {
        for (const auto& part : variants[index].parts) work.emplace_back(index, &part);
    }
    for (std::size_t start = 0; start < work.size();) {
        const auto batch = std::min<std::size_t>(work.size() - start, pool.count());
        std::vector<Geometry> geometries(batch);
        pool.parallel(batch, [&](std::size_t offset) {
            geometries[offset] = geometry_for(*work[start + offset].second, pool);
        });
        for (std::size_t offset = 0; offset < batch; ++offset) {
            const auto& [index, part] = work[start + offset];
            if (!geometries[offset].indices.empty()) {
                const auto& variant = variants[index];
                primitives[index].push(finish_primitive(asset, *part, geometries[offset], variant.skin, variant.morph));
            }
        }
        start += batch;
    }
    for (std::size_t index = 0; index < variants.size(); ++index) {
        const auto& variant = variants[index];
        if (!primitives[index].size()) continue;
        Json mesh = Json::object();
        if (variant.source->name.length) mesh["name"] = str(variant.source->name);
        mesh["primitives"] = std::move(primitives[index]);
        set_morph_metadata(mesh, variant.morph);
        const auto mesh_index = asset.meshes.size();
        asset.meshes.push(std::move(mesh));
        const auto skin = variant.skin.joints.empty() ? -1 : add_skin(asset, variant.skin);
        for (const auto* node : variant.nodes) {
            auto& json = asset.nodes[static_cast<std::size_t>(indices.at(node))];
            if (skin < 0) {
                json["mesh"] = mesh_index;
                continue;
            }
            const auto attachment_index = asset.nodes.size();
            if (!json.contains("children")) json["children"] = Json::array();
            json["children"].push(attachment_index);
            Json attachment = Json::object();
            if (node->name.length) attachment["name"] = str(node->name) + " Mesh";
            attachment["mesh"] = mesh_index;
            attachment["skin"] = skin;
            asset.nodes.push(std::move(attachment));
            morph_nodes.emplace(node, static_cast<int>(attachment_index));
        }
    }
    if (asset.skins.size() && asset.roots.size() > 1) {
        Json common_root = Json::object();
        common_root["children"] = std::move(asset.roots);
        asset.roots = Json::array();
        asset.roots.push(asset.nodes.size());
        asset.nodes.push(std::move(common_root));
    }
    if (asset.use_meshopt) pool.parallel(asset.views.size(), [&](std::size_t index) { encode(asset.views[index]); });
    result.geometry_ms = elapsed(geometry_started);

    auto animation_started = Clock::now();
    add_animations(asset, scene, indices, result.losses, material_indices, morph_nodes);
    result.animation_ms = elapsed(animation_started);
}

} // namespace

int Asset::add_accessor(std::span<const std::uint8_t> raw, std::size_t count, int component_type,
    std::string_view type, int target, int stride, const char* compression_mode, Bytes compressed) {
    const int index = static_cast<int>(accessors.size());
    Json accessor = Json::object();
    accessor["bufferView"] = views.size();
    accessor["componentType"] = component_type;
    accessor["count"] = count;
    accessor["type"] = type;
    accessors.push(std::move(accessor));
    const int compression_stride = compression_mode ? static_cast<int>(raw.size() / count) : 0;
    views.push_back({Bytes(raw.begin(), raw.end()), std::move(compressed), count, target, stride, compression_stride, compression_mode});
    return index;
}

int Asset::add_float_accessor(std::span<const float> data, int components, std::string_view type,
    bool bounds, int target, bool mesh) {
    const auto count = count_for(data.size(), components);
    if (!std::all_of(data.begin(), data.end(), [](float value) { return std::isfinite(value); })) {
        throw std::runtime_error("FBX contains non-finite geometry or animation values");
    }
    const auto index = add_accessor(bytes(data), count, 5126, type, target, 0,
        use_meshopt && mesh ? "ATTRIBUTES" : nullptr, {});
    if (bounds) {
        Json minimum = Json::array();
        Json maximum = Json::array();
        for (int component = 0; component < components; ++component) {
            auto offset = static_cast<std::size_t>(component);
            float low = data[offset], high = data[offset];
            for (; offset < data.size(); offset += static_cast<unsigned>(components)) {
                low = std::min(low, data[offset]);
                high = std::max(high, data[offset]);
            }
            minimum.push(low);
            maximum.push(high);
        }
        auto& accessor = accessors[static_cast<std::size_t>(index)];
        accessor["min"] = std::move(minimum);
        accessor["max"] = std::move(maximum);
    }
    return index;
}

int Asset::add_u16_accessor(std::span<const std::uint16_t> data, int components, std::string_view type,
    int target, bool mesh) {
    const auto count = count_for(data.size(), components);
    const auto mode = use_meshopt && mesh && (components % 2 == 0) ? "ATTRIBUTES" : nullptr;
    return add_accessor(bytes(data), count, 5123, type, target, 0, mode, {});
}

int Asset::add_indices(std::span<const std::uint32_t> data, std::size_t vertices, bool preserve_order) {
    if (data.empty()) throw std::runtime_error("Empty glTF index stream");
    Bytes compressed;
    const char* mode = nullptr;
    if (use_meshopt) {
        mode = preserve_order ? "INDICES" : "TRIANGLES";
        auto bound = preserve_order ? meshopt_encodeIndexSequenceBound(data.size(), vertices) :
            meshopt_encodeIndexBufferBound(data.size(), vertices);
        compressed.resize(bound);
        auto size = preserve_order ? meshopt_encodeIndexSequence(compressed.data(), bound, data.data(), data.size()) :
            meshopt_encodeIndexBuffer(compressed.data(), bound, data.data(), data.size());
        if (!size) throw std::runtime_error("Meshoptimizer could not encode an index stream");
        compressed.resize(size);
    }
    if (vertices <= std::numeric_limits<std::uint16_t>::max()) {
        std::vector<std::uint16_t> narrow;
        narrow.reserve(data.size());
        for (auto index : data) narrow.push_back(static_cast<std::uint16_t>(index));
        return add_accessor(bytes(std::span<const std::uint16_t>(narrow)), data.size(), 5123, "SCALAR", 34963, 0, mode, std::move(compressed));
    }
    if (vertices >= std::numeric_limits<std::uint32_t>::max()) throw std::runtime_error("Too many indexable vertices");
    return add_accessor(bytes(data), data.size(), 5125, "SCALAR", 34963, 0, mode, std::move(compressed));
}

Result convert(const Job& job, const Options& options, WorkerPool& pool) {
    Result result;
    const auto started = Clock::now();
    try {
        Stage stage(job.destination);
        const auto parse_started = Clock::now();
        auto scene = load(job.input, pool);
        result.parse_ms = elapsed(parse_started);
        for (const auto& warning : scene->metadata.warnings) {
            result.losses.push_back("FBX: " + str(warning.description));
        }
        Asset asset(options.meshopt);
        assemble(asset, *scene, job, options, pool, result);
        if (options.strict && !result.losses.empty()) {
            throw std::runtime_error("Strict conversion rejected " + std::to_string(result.losses.size()) + " fidelity warning(s)");
        }
        for (const auto& view : asset.views) {
            if (view.target) result.geometry_bytes += view.compressed.empty() ? view.bytes.size() : view.compressed.size();
        }
        for (const auto& image : asset.images) result.texture_bytes += image.bytes.size();
        const auto write_started = Clock::now();
        if (options.format != Format::gltf) {
            result.output_bytes += write_asset(asset, stage.path, job.stem, true, options.writer);
        }
        if (options.format != Format::glb) {
            result.output_bytes += write_asset(asset, stage.path, job.stem, false, options.writer);
        }
        stage.publish();
        result.write_ms = elapsed(write_started);
    } catch (const std::exception& error) {
        result.error = error.what();
    }
    result.total_ms = elapsed(started);
    return result;
}

} // namespace egp
