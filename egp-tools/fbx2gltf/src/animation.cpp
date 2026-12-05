#include "animation.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <map>
#include <memory>
#include <numbers>
#include <stdexcept>

namespace egp {
namespace {

std::string_view view(ufbx_string string) {
    return string.length ? std::string_view(string.data, string.length) : std::string_view();
}

std::array<float, 16> matrix_values(const ufbx_matrix& matrix) {
    std::array<float, 16> values{};
    for (std::size_t column = 0; column < 4; ++column) {
        for (std::size_t row = 0; row < 3; ++row) {
            values[column * 4 + row] = static_cast<float>(matrix.cols[column].v[row]);
        }
    }
    values[15] = 1.0f;
    return values;
}

// Match ufbx's two-key blend around the implicit zero target, including extrapolation.
void morph_weights(const ufbx_blend_channel& channel, double value, std::span<float> weights) {
    const auto& keys = channel.keyframes;
    std::ptrdiff_t negative = -1;
    for (std::size_t i = 0; i < keys.count && keys[i].target_weight < 0.0; ++i) {
        negative = static_cast<std::ptrdiff_t>(i);
    }

    std::ptrdiff_t previous = -1;
    std::ptrdiff_t next = -1;
    const auto key_weight = [&](std::ptrdiff_t index) {
        return index >= 0 ? keys[static_cast<std::size_t>(index)].target_weight : 0.0;
    };

    if (value > 0.0) {
        previous = negative;
        for (std::size_t i = static_cast<std::size_t>(negative + 1); i < keys.count; ++i) {
            previous = next;
            next = static_cast<std::ptrdiff_t>(i);
            if (key_weight(next) > value) break;
        }
    } else {
        if (static_cast<std::size_t>(negative + 1) < keys.count) previous = negative + 1;
        for (std::ptrdiff_t i = negative; i >= 0; --i) {
            previous = next;
            next = i;
            if (key_weight(next) < value) break;
        }
    }

    const double difference = key_weight(next) - key_weight(previous);
    if (difference == 0.0) return;
    const double amount = (value - key_weight(previous)) / difference;
    if (previous >= 0) weights[static_cast<std::size_t>(previous)] = static_cast<float>(1.0 - amount);
    if (next >= 0) weights[static_cast<std::size_t>(next)] = static_cast<float>(amount);
}

} // namespace

SkinData prepare_skin(const ufbx_mesh& mesh, const NodeIndices& nodes, std::vector<std::string>& losses) {
    SkinData result;
    if (!mesh.skin_deformers.count) return result;

    const std::string label = "Mesh '" + std::string(view(mesh.name)) + "'";
    const auto& source = *mesh.skin_deformers[0];
    if (mesh.skin_deformers.count > 1) {
        losses.push_back(label + " has multiple skin deformers. Exported the first skin.");
    }
    if (source.skinning_method == UFBX_SKINNING_METHOD_DUAL_QUATERNION ||
        source.skinning_method == UFBX_SKINNING_METHOD_BLENDED_DQ_LINEAR) {
        losses.push_back(label + " uses dual-quaternion skinning. Exported linear skinning.");
    }

    bool missing_joint = false;
    bool incompatible_bind = false;
    std::unordered_map<const ufbx_node*, int> joint_indices;
    std::vector<int> cluster_joints(source.clusters.count, -1);
    for (std::size_t i = 0; i < source.clusters.count; ++i) {
        const auto& cluster = *source.clusters[i];
        const auto node = nodes.find(cluster.bone_node);
        if (node == nodes.end()) {
            missing_joint = true;
            continue;
        }
        const auto values = matrix_values(cluster.geometry_to_bone);
        const auto [joint, inserted] = joint_indices.try_emplace(cluster.bone_node,
            static_cast<int>(result.joints.size()));
        cluster_joints[i] = joint->second;
        if (inserted) {
            if (result.joints.size() > std::numeric_limits<std::uint16_t>::max()) {
                losses.push_back(label + " exceeds the glTF joint index limit. Exported a static mesh.");
                return {};
            }
            result.joints.push_back(node->second);
            result.inverse_binds.insert(result.inverse_binds.end(), values.begin(), values.end());
        } else {
            const auto begin = result.inverse_binds.begin() + 16 * joint->second;
            incompatible_bind |= !std::equal(values.begin(), values.end(), begin);
        }
    }
    if (missing_joint) losses.push_back(label + " has skin weights referencing unavailable joints.");
    if (incompatible_bind) losses.push_back(label + " has different bind matrices for the same joint.");
    if (result.joints.empty()) return {};

    bool unweighted = false;
    bool invalid_weights = false;
    std::vector<std::pair<std::uint16_t, double>> weights;
    result.vertex_offsets.reserve(mesh.num_vertices + 1);
    for (std::size_t vertex = 0; vertex < mesh.num_vertices; ++vertex) {
        result.vertex_offsets.push_back(result.influences.size());
        weights.clear();
        if (vertex < source.vertices.count) {
            const auto& input = source.vertices[vertex];
            for (std::size_t i = 0; i < input.num_weights; ++i) {
                const auto& weight = source.weights[input.weight_begin + i];
                const int joint = cluster_joints.at(weight.cluster_index);
                if (!std::isfinite(weight.weight) || weight.weight < 0.0) {
                    invalid_weights = true;
                    continue;
                }
                if (joint >= 0 && weight.weight > 0.0) {
                    weights.emplace_back(static_cast<std::uint16_t>(joint), weight.weight);
                }
            }
        }

        std::sort(weights.begin(), weights.end());
        std::size_t count = 0;
        double total = 0.0;
        for (const auto& weight : weights) {
            const auto [joint, value] = weight;
            if (count && weights[count - 1].first == joint) {
                weights[count - 1].second += value;
            } else {
                weights[count++] = weight;
            }
            total += value;
        }
        weights.resize(count);

        if (weights.empty() || !std::isfinite(total)) {
            unweighted = true;
            result.influences.push_back({0, 1.0f});
            result.max_influences = std::max(result.max_influences, std::size_t{1});
            continue;
        }
        std::sort(weights.begin(), weights.end(), [](const auto& a, const auto& b) {
            if (a.second == b.second) return a.first < b.first;
            return a.second > b.second;
        });
        result.max_influences = std::max(result.max_influences, weights.size());
        for (const auto& [joint, weight] : weights) {
            result.influences.push_back({joint, static_cast<float>(weight / total)});
        }
    }
    result.vertex_offsets.push_back(result.influences.size());
    if (unweighted) losses.push_back(label + " has unweighted vertices. Assigned them to its first joint.");
    if (invalid_weights) losses.push_back(label + " has invalid joint weights. Dropped those weights.");
    if (result.max_influences > 8) {
        losses.push_back(label + " uses more than eight weights on a vertex. EGP imports up to eight.");
    }
    return result;
}

void add_skin_attributes(Asset& asset, Json& attributes, const SkinData& skin,
    std::span<const std::uint32_t> control_points) {
    constexpr int array_buffer = 34962;
    for (std::size_t first = 0; first < skin.max_influences; first += 4) {
        std::vector<std::uint16_t> joints(control_points.size() * 4);
        std::vector<float> weights(control_points.size() * 4);
        for (std::size_t i = 0; i < control_points.size(); ++i) {
            const auto vertex = static_cast<std::size_t>(control_points[i]);
            const auto base = skin.vertex_offsets.at(vertex);
            const auto end = skin.vertex_offsets.at(vertex + 1);
            for (std::size_t j = 0; j < 4 && base + first + j < end; ++j) {
                const auto& influence = skin.influences[base + first + j];
                joints[i * 4 + j] = influence.joint;
                weights[i * 4 + j] = influence.weight;
            }
        }

        const auto suffix = std::to_string(first / 4);
        attributes["JOINTS_" + suffix] = asset.add_u16_accessor(joints, 4, "VEC4", array_buffer, true);
        attributes["WEIGHTS_" + suffix] = asset.add_float_accessor(weights, 4, "VEC4", false, array_buffer, true);
    }
}

int add_skin(Asset& asset, const SkinData& skin) {
    if (skin.joints.empty()) return -1;
    auto output = Json::object();
    auto joints = Json::array();
    for (int joint : skin.joints) joints.push(joint);
    output["joints"] = std::move(joints);
    output["inverseBindMatrices"] = asset.add_float_accessor(skin.inverse_binds, 16, "MAT4");
    const auto index = static_cast<int>(asset.skins.size());
    asset.skins.push(std::move(output));
    return index;
}

MorphData prepare_morphs(const ufbx_mesh& mesh, std::vector<std::string>& losses) {
    MorphData result;
    std::set<std::string> names;
    bool invalid_target = false;
    for (const auto* deformer : mesh.blend_deformers) {
        for (const auto* channel : deformer->channels) {
            if (!channel->keyframes.count) continue;
            result.channels.push_back({channel, result.targets.size()});
            for (const auto& key : channel->keyframes) {
                const auto* shape = key.shape;
                std::string name(view(shape ? shape->name : channel->name));
                if (name.empty()) name = std::string(view(channel->name));
                if (name.empty()) name = "Morph";
                const std::string base = name;
                for (std::size_t suffix = 2; !names.insert(name).second; ++suffix) {
                    name = base + "_" + std::to_string(suffix);
                }
                result.targets.push_back({shape, std::move(name), static_cast<float>(key.effective_weight)});
                invalid_target |= !shape;
            }
        }
    }
    if (invalid_target) {
        losses.push_back("Mesh '" + std::string(view(mesh.name)) + "' has a morph target with no shape.");
    }
    return result;
}

Json add_morph_targets(Asset& asset, const MorphData& morph, std::span<const std::uint32_t> control_points) {
    constexpr int array_buffer = 34962;
    Json targets = Json::array();
    for (const auto& target : morph.targets) {
        auto json = Json::object();
        std::vector<float> positions(control_points.size() * 3);
        const auto* shape = target.shape;
        const bool has_normals = shape && shape->normal_offsets.count > 0;
        std::vector<float> normals(has_normals ? positions.size() : 0);
        for (std::size_t i = 0; shape && i < control_points.size(); ++i) {
            const auto index = ufbx_get_blend_shape_offset_index(shape, control_points[i]);
            if (index == UFBX_NO_INDEX) continue;
            const double weight = index < shape->offset_weights.count ? shape->offset_weights[index] : 1.0;
            for (std::size_t c = 0; c < 3; ++c) {
                positions[i * 3 + c] = static_cast<float>(shape->position_offsets[index].v[c] * weight);
                if (index < shape->normal_offsets.count) {
                    normals[i * 3 + c] = static_cast<float>(shape->normal_offsets[index].v[c] * weight);
                }
            }
        }
        json["POSITION"] = asset.add_float_accessor(positions, 3, "VEC3", true, array_buffer, true);
        if (has_normals) {
            json["NORMAL"] = asset.add_float_accessor(normals, 3, "VEC3", false, array_buffer, true);
        }
        targets.push(std::move(json));
    }
    return targets;
}

void set_morph_metadata(Json& mesh, const MorphData& morph) {
    if (morph.targets.empty()) return;
    auto names = Json::array();
    auto weights = Json::array();
    for (const auto& target : morph.targets) {
        names.push(target.name);
        weights.push(target.default_weight);
    }
    mesh["weights"] = std::move(weights);
    mesh["extras"]["targetNames"] = std::move(names);
}

namespace {

struct ClipWindow {
    double start;
    double end;
};

class SampleTimes {
public:
    explicit SampleTimes(ClipWindow window) : window_(window) {
        add(window_.start);
        add(window_.end);
    }

    void add(double absolute, ufbx_baked_key_flags flags = ufbx_baked_key_flags{}) {
        if (!std::isfinite(absolute) || absolute < window_.start || absolute > window_.end) return;
        const float relative = static_cast<float>(absolute - window_.start);
        if (!std::isfinite(relative)) throw std::runtime_error("Animation clip exceeds glTF time range");
        const bool left = (flags & UFBX_BAKED_KEY_STEP_LEFT) != 0;
        const bool right = (flags & UFBX_BAKED_KEY_STEP_RIGHT) != 0;
        if (!left && !right) {
            times[relative] = absolute;
            return;
        }
        // A glTF channel has one interpolation mode. Use adjacent float times for mixed jumps.
        if ((left && absolute == window_.start) || (right && absolute == window_.end)) return;
        const float limit = std::numeric_limits<float>::infinity();
        const float adjusted = right && relative == 0.0f ? std::numeric_limits<float>::min() :
            std::nextafter(relative, left ? -limit : limit);
        if (adjusted < 0.0f || adjusted > static_cast<float>(window_.end - window_.start)) return;
        const double evaluation = std::nextafter(absolute, left ? -limit : limit);
        times.try_emplace(adjusted, evaluation);
    }

    template<class Keys>
    void add_keys(const Keys& keys) {
        for (const auto& key : keys) add(key.time, key.flags);
    }

    std::map<float, double> times;

private:
    ClipWindow window_;
};

class Clip {
public:
    Clip(Asset& asset, ClipWindow interval) : window(interval), asset_(asset) {}

    const ClipWindow window;
    Json channels = Json::array();
    Json samplers = Json::array();

    void add(const SampleTimes& samples, std::span<const float> values, int components,
        std::string_view type, Json target, std::string_view interpolation = "LINEAR") {
        if (samples.times.empty()) return;
        std::vector<float> times;
        times.reserve(samples.times.size());
        for (const auto& pair : samples.times) times.push_back(pair.first);
        const auto [cached, inserted] = timelines_.try_emplace(std::move(times), -1);
        if (inserted) cached->second = asset_.add_float_accessor(cached->first, 1, "SCALAR", true);

        auto channel = Json::object();
        channel["sampler"] = samplers.size();
        channel["target"] = std::move(target);
        channels.push(std::move(channel));

        auto sampler = Json::object();
        sampler["input"] = cached->second;
        sampler["output"] = asset_.add_float_accessor(values, components, type);
        sampler["interpolation"] = interpolation;
        samplers.push(std::move(sampler));
    }

    Json finish(std::string_view name) {
        auto result = Json::object();
        if (!name.empty()) result["name"] = name;
        result["channels"] = std::move(channels);
        result["samplers"] = std::move(samplers);
        return result;
    }

private:
    Asset& asset_;
    std::map<std::vector<float>, int> timelines_;
};

Json target_node(int node, std::string_view path) {
    auto target = Json::object();
    target["node"] = node;
    target["path"] = path;
    return target;
}

Json target_pointer(std::string path) {
    auto target = Json::object();
    target["path"] = "pointer";
    target["extensions"] = Json::object();
    target["extensions"]["KHR_animation_pointer"] = Json::object();
    target["extensions"]["KHR_animation_pointer"]["pointer"] = std::move(path);
    return target;
}

template<class Keys, class Evaluate>
auto evaluate_at(const Keys& keys, double time, Evaluate evaluate) {
    // The unflagged key is the authored value when a step has coincident side keys.
    auto key = std::lower_bound(keys.begin(), keys.end(), time,
        [](const auto& item, double sample) { return item.time < sample; });
    for (; key != keys.end() && key->time == time; ++key) {
        if (!(key->flags & (UFBX_BAKED_KEY_STEP_LEFT | UFBX_BAKED_KEY_STEP_RIGHT))) return key->value;
    }
    return evaluate(keys, time);
}

ufbx_vec3 evaluate_vec3(const ufbx_baked_vec3_list& keys, double time) {
    return evaluate_at(keys, time, ufbx_evaluate_baked_vec3);
}

template<class Convert>
void add_vec3_track(Clip& clip, ufbx_baked_vec3_list keys, int components, Json target, Convert convert) {
    if (!keys.count) return;
    SampleTimes times(clip.window);
    times.add_keys(keys);
    std::vector<float> values;
    values.reserve(times.times.size() * static_cast<std::size_t>(components));
    for (const auto& time : times.times) {
        const auto value = convert(evaluate_vec3(keys, time.second));
        for (int i = 0; i < components; ++i) values.push_back(static_cast<float>(value.v[i]));
    }
    clip.add(times, values, components, components == 1 ? "SCALAR" : "VEC3", std::move(target));
}

void add_transform_tracks(Clip& clip, const ufbx_baked_node& track, int node) {
    const auto identity = [](ufbx_vec3 value) { return value; };
    add_vec3_track(clip, track.translation_keys, 3, target_node(node, "translation"), identity);
    add_vec3_track(clip, track.scale_keys, 3, target_node(node, "scale"), identity);
    if (!track.rotation_keys.count) return;

    SampleTimes times(clip.window);
    times.add_keys(track.rotation_keys);
    std::vector<float> values;
    values.reserve(times.times.size() * 4);
    ufbx_quat previous = ufbx_identity_quat;
    for (const auto& time : times.times) {
        const auto value = ufbx_quat_normalize(evaluate_at(track.rotation_keys, time.second, ufbx_evaluate_baked_quat));
        const double dot = previous.x * value.x + previous.y * value.y + previous.z * value.z + previous.w * value.w;
        for (std::size_t i = 0; i < 4; ++i) {
            previous.v[i] = dot < 0.0 ? -value.v[i] : value.v[i];
            values.push_back(static_cast<float>(previous.v[i]));
        }
    }
    clip.add(times, values, 4, "VEC4", target_node(node, "rotation"));
}

const ufbx_baked_prop* find_property(ufbx_baked_anim& bake, std::uint32_t element, std::string_view name) {
    if (const auto* tracks = ufbx_find_baked_element_by_element_id(&bake, element)) {
        for (const auto& track : tracks->props) {
            if (view(track.name) == name && track.keys.count) return &track;
        }
    }
    return nullptr;
}

void add_morph_turns(SampleTimes& times, ClipWindow window, const ufbx_baked_prop& prop,
    const ufbx_blend_channel& channel) {
    if (prop.keys.count < 2) return;
    for (std::size_t i = 1; i < prop.keys.count; ++i) {
        const auto& first = prop.keys[i - 1];
        const auto& last = prop.keys[i];
        if (!(last.time > first.time) || last.time <= window.start || first.time >= window.end) continue;
        if ((first.flags & UFBX_BAKED_KEY_STEP_LEFT) || (last.flags & UFBX_BAKED_KEY_STEP_RIGHT)) continue;
        const double low = first.value.x / 100.0;
        const double high = last.value.x / 100.0;
        if (low == high) continue;
        const auto add_crossing = [&](double threshold) {
            const double amount = (threshold - low) / (high - low);
            if (amount > 0.0 && amount < 1.0) times.add(std::lerp(first.time, last.time, amount));
        };
        add_crossing(0.0);
        for (const auto& key : channel.keyframes) add_crossing(key.target_weight);
    }
}

void add_morph_tracks(Clip& clip, ufbx_baked_anim& bake, const MorphData& morph, int node) {
    if (morph.channels.empty()) return;
    std::vector<const ufbx_baked_prop*> properties;
    properties.reserve(morph.channels.size());
    SampleTimes times(clip.window);
    bool animated = false;
    for (const auto& range : morph.channels) {
        const auto* property = find_property(bake, range.channel->element_id, UFBX_DeformPercent);
        properties.push_back(property);
        if (!property) continue;
        animated = true;
        times.add_keys(property->keys);
        add_morph_turns(times, clip.window, *property, *range.channel);
    }
    if (!animated) return;

    std::vector<float> weights(times.times.size() * morph.targets.size());
    std::size_t frame = 0;
    for (const auto& time : times.times) {
        for (std::size_t ch = 0; ch < morph.channels.size(); ++ch) {
            const auto& range = morph.channels[ch];
            const auto* prop = properties[ch];
            auto values = std::span(weights).subspan(frame * morph.targets.size() + range.first,
                range.channel->keyframes.count);
            if (prop) {
                morph_weights(*range.channel, evaluate_vec3(prop->keys, time.second).x / 100.0, values);
            } else {
                for (std::size_t i = 0; i < values.size(); ++i) values[i] = morph.targets[range.first + i].default_weight;
            }
        }
        ++frame;
    }
    clip.add(times, weights, 1, "SCALAR", target_node(node, "weights"));
}

using PropertySet = std::set<const ufbx_baked_prop*>;

template<std::size_t Components, class Evaluate>
void add_pointer(Asset& asset, Clip& clip, PropertySet& used, std::string path,
    std::initializer_list<const ufbx_baked_prop*> source, Evaluate evaluate,
    std::string_view interpolation = "LINEAR") {
    SampleTimes times(clip.window);
    bool animated = false;
    for (const auto* prop : source) {
        if (prop) {
            animated = true;
            used.insert(prop);
            times.add_keys(prop->keys);
        }
    }
    if (!animated) return;

    std::vector<float> values;
    values.reserve(times.times.size() * Components);
    for (const auto& [_, time] : times.times) {
        const auto value = evaluate(time);
        for (std::size_t i = 0; i < Components; ++i) values.push_back(static_cast<float>(value[i]));
    }
    constexpr auto type = Components == 1 ? "SCALAR" : (Components == 3 ? "VEC3" : "VEC4");
    clip.add(times, values, static_cast<int>(Components), type, target_pointer(std::move(path)), interpolation);
    asset.extensions.insert("KHR_animation_pointer");
}

const ufbx_baked_prop* preferred_property(ufbx_baked_anim& bake, const ufbx_element& element,
    std::initializer_list<std::string_view> names) {
    for (auto name : names) {
        if (const auto* result = find_property(bake, element.element_id, name)) return result;
    }
    return nullptr;
}

double number(const Json& value) {
    if (const auto* item = std::get_if<double>(&value.value())) return *item;
    if (const auto* item = std::get_if<float>(&value.value())) return *item;
    if (const auto* item = std::get_if<std::int64_t>(&value.value())) return static_cast<double>(*item);
    if (const auto* item = std::get_if<std::uint64_t>(&value.value())) return static_cast<double>(*item);
    throw std::runtime_error("Expected a numeric glTF property");
}

std::set<int> instance_indices(const Asset& asset, const NodeIndices& nodes,
    const ufbx_node_list& instances, bool light) {
    std::set<int> result;
    for (const auto* node : instances) {
        const auto index = nodes.find(node);
        if (index == nodes.end()) continue;
        const auto& json = asset.nodes[static_cast<std::size_t>(index->second)];
        if (!light && json.contains("camera")) {
            result.insert(static_cast<int>(number(json.at("camera"))));
        } else if (light && json.contains("extensions")) {
            const auto& extensions = json.at("extensions");
            if (extensions.contains("KHR_lights_punctual")) {
                result.insert(static_cast<int>(number(extensions.at("KHR_lights_punctual").at("light"))));
            }
        }
    }
    return result;
}

double sample(const ufbx_baked_prop* track, double time, double fallback) {
    return track ? evaluate_vec3(track->keys, time).x : fallback;
}

double unit(double value) {
    return std::clamp(value, 0.0, 1.0);
}

void add_camera_tracks(Asset& asset, Clip& clip, PropertySet& used, const NodeIndices& nodes,
    ufbx_baked_anim& bake, const ufbx_camera& camera, double geometry_scale) {
    const auto indices = instance_indices(asset, nodes, camera.instances, false);
    const auto* near_plane = preferred_property(bake, camera.element, {"NearPlane"});
    const auto* far_plane = preferred_property(bake, camera.element, {"FarPlane"});
    const bool perspective = camera.projection_mode == UFBX_PROJECTION_MODE_PERSPECTIVE;
    const auto* fov = preferred_property(bake, camera.element, {"FieldOfView"});
    const auto* fov_y = preferred_property(bake, camera.element, {"FieldOfViewY"});
    const auto* focal = preferred_property(bake, camera.element, {"FocalLength"});
    const double degrees = std::numbers::pi / 180.0;

    for (int index : indices) {
        const auto mode = perspective ? "perspective" : "orthographic";
        const std::string path = "/cameras/" + std::to_string(index) + "/" + mode;
        auto& json = asset.cameras[static_cast<std::size_t>(index)][mode];
        const double static_near = number(json.at("znear"));
        if (near_plane) {
            add_pointer<1>(asset, clip, used, path + "/znear", {near_plane}, [&](double time) {
                return std::array{std::max(perspective ? 1e-6 : 0.0, sample(near_plane, time, 0.0) * geometry_scale)};
            });
        }
        if (far_plane) {
            if (!json.contains("zfar")) {
                json["zfar"] = std::max(static_near * 2.0, camera.far_plane);
            }
            add_pointer<1>(asset, clip, used, path + "/zfar", {far_plane, near_plane}, [&](double time) {
                const double min_far = sample(near_plane, time, static_near / geometry_scale) * geometry_scale;
                return std::array{std::max(min_far + 1e-5, sample(far_plane, time, 0.0) * geometry_scale)};
            });
        }
        if (!perspective) continue;

        const auto* prop = fov;
        if (camera.aperture_mode == UFBX_APERTURE_MODE_HORIZONTAL_AND_VERTICAL) prop = fov_y;
        if (camera.aperture_mode == UFBX_APERTURE_MODE_FOCAL_LENGTH) prop = focal;
        if (!prop) continue;

        add_pointer<1>(asset, clip, used, path + "/yfov", {prop}, [&](double time) {
            const double value = sample(prop, time, 0.0);
            double radians = value * degrees;
            if (camera.aperture_mode == UFBX_APERTURE_MODE_HORIZONTAL) {
                radians = 2.0 * std::atan(std::tan(radians * 0.5) / camera.aspect_ratio);
            } else if (camera.aperture_mode == UFBX_APERTURE_MODE_FOCAL_LENGTH) {
                radians = 2.0 * std::atan(camera.aperture_size_inch.y * 12.7 / std::max(1e-6, value));
            }
            return std::array{std::clamp(radians, 1e-6, std::numbers::pi - 1e-6)};
        });
    }
}

void add_light_tracks(Asset& asset, Clip& clip, PropertySet& used, const NodeIndices& nodes,
    ufbx_baked_anim& bake, const ufbx_light& light) {
    const auto indices = instance_indices(asset, nodes, light.instances, true);
    const auto* intensity = preferred_property(bake, light.element, {"Intensity"});
    const auto* color = preferred_property(bake, light.element, {"Color"});
    const auto* inner = preferred_property(bake, light.element, {"InnerAngle", "HotSpot"});
    const auto* outer = preferred_property(bake, light.element, {"OuterAngle", "ConeAngle", "Cone angle"});
    const double half_degrees = std::numbers::pi / 360.0;
    for (int index : indices) {
        const std::string path = "/extensions/KHR_lights_punctual/lights/" + std::to_string(index);
        auto& json = asset.lights[static_cast<std::size_t>(index)];
        if (intensity) {
            const double multiplier = light.intensity > 0.0 && json.contains("intensity") ?
                number(json.at("intensity")) / light.intensity : 1.0;
            if (!json.contains("intensity")) json["intensity"] = light.intensity;
            add_pointer<1>(asset, clip, used, path + "/intensity", {intensity}, [&](double time) {
                return std::array{std::max(0.0, sample(intensity, time, 0.0) * 0.01 * multiplier)};
            });
        }
        if (color) {
            if (!json.contains("color")) json["color"] = Json{light.color.x, light.color.y, light.color.z};
            add_pointer<3>(asset, clip, used, path + "/color", {color}, [&](double time) {
                const auto value = evaluate_vec3(color->keys, time);
                return std::array{unit(value.x), unit(value.y), unit(value.z)};
            });
        }
        if (!json.contains("spot") || (!inner && !outer)) continue;
        auto& cone = json["spot"];
        if (!cone.contains("innerConeAngle")) cone["innerConeAngle"] = 0.0;
        if (!cone.contains("outerConeAngle")) cone["outerConeAngle"] = std::numbers::pi / 4.0;
        const double base_inner = number(cone.at("innerConeAngle"));
        const double base_outer = number(cone.at("outerConeAngle"));
        const auto outer_for_time = [&](double time) {
            return std::clamp(sample(outer, time, base_outer / half_degrees) * half_degrees,
                1e-6, std::numbers::pi * 0.5);
        };
        add_pointer<1>(asset, clip, used, path + "/spot/innerConeAngle", {inner, outer}, [&](double time) {
            return std::array{std::clamp(sample(inner, time, base_inner / half_degrees) * half_degrees,
                0.0, outer_for_time(time) - 1e-6)};
        });
        if (outer) {
            add_pointer<1>(asset, clip, used, path + "/spot/outerConeAngle", {outer}, [&](double time) {
                return std::array{outer_for_time(time)};
            });
        }
    }
}

void add_material_tracks(Asset& asset, Clip& clip, PropertySet& used, ufbx_baked_anim& bake,
    const ufbx_material& material, const std::vector<int>& indices) {
    const auto* roughness = preferred_property(bake, material.element,
        {"main|roughness", "specular_roughness", "specularRoughness", "roughness"});
    const auto* metalness = preferred_property(bake, material.element,
        {"main|metalness", "base_metalness", "metalness", "metallic"});
    const auto* base_color = preferred_property(bake, material.element,
        {"main|baseColor", "base_color", "baseColor", "DiffuseColor", "Diffuse"});
    const auto* base_factor = preferred_property(bake, material.element,
        {"main|base", "base", "DiffuseFactor"});
    const auto& maps = material.pbr;
    for (int index : std::set<int>(indices.begin(), indices.end())) {
        const auto& json = asset.materials[static_cast<std::size_t>(index)];
        if (!json.contains("pbrMetallicRoughness")) continue;
        const auto& pbr = json.at("pbrMetallicRoughness");
        const std::string path = "/materials/" + std::to_string(index) + "/pbrMetallicRoughness";
        const auto factor = [](const ufbx_material_map& map, double default_value) {
            return map.has_value ? map.value_real : default_value;
        };
        if (roughness && !maps.glossiness.has_value && !maps.glossiness.texture) {
            add_pointer<1>(asset, clip, used, path + "/roughnessFactor", {roughness}, [&](double time) {
                return std::array{unit(sample(roughness, time, 1.0))};
            });
        }
        if (metalness) {
            add_pointer<1>(asset, clip, used, path + "/metallicFactor", {metalness}, [&](double time) {
                return std::array{unit(sample(metalness, time, 0.0))};
            });
        }
        if (base_color || base_factor) {
            const auto& base = pbr.at("baseColorFactor");
            const auto default_color = maps.base_color.has_value ? maps.base_color.value_vec3 :
                (material.fbx.diffuse_color.has_value ? material.fbx.diffuse_color.value_vec3 :
                ufbx_vec3{1.0, 1.0, 1.0});
            const double default_weight = factor(maps.base_factor, factor(material.fbx.diffuse_factor, 1.0));
            const double alpha = number(base[std::size_t{3}]);
            add_pointer<4>(asset, clip, used, path + "/baseColorFactor", {base_color, base_factor}, [&](double time) {
                const auto color = base_color ? evaluate_vec3(base_color->keys, time) : default_color;
                const double weight = sample(base_factor, time, default_weight);
                return std::array{unit(color.x * weight), unit(color.y * weight), unit(color.z * weight), alpha};
            });
        }
    }
}

void add_property_tracks(Asset& asset, Clip& clip, ufbx_baked_anim& bake, const ufbx_scene& scene,
    const NodeIndices& nodes, const MaterialIndices& materials, std::string_view clip_name,
    std::vector<std::string>& losses) {
    PropertySet used;
    for (const auto& entry : bake.elements) {
        const auto* element = scene.elements[entry.element_id];
        if (const auto* camera = ufbx_as_camera(element)) {
            add_camera_tracks(asset, clip, used, nodes, bake, *camera, scene.metadata.geometry_scale);
        } else if (const auto* light = ufbx_as_light(element)) {
            add_light_tracks(asset, clip, used, nodes, bake, *light);
        } else if (const auto* material = ufbx_as_material(element)) {
            const auto indices = materials.find(material);
            if (indices == materials.end()) continue;
            add_material_tracks(asset, clip, used, bake, *material, indices->second);
        } else if (const auto* node = ufbx_as_node(element)) {
            const auto index = nodes.find(node);
            const auto* visibility = find_property(bake, element->element_id, UFBX_Visibility);
            if (index != nodes.end() && visibility) {
                auto& json = asset.nodes[static_cast<std::size_t>(index->second)];
                json["extensions"]["KHR_node_visibility"]["visible"] = node->visible;
                asset.extensions.insert("KHR_node_visibility");
                const auto path = "/nodes/" + std::to_string(index->second) + "/extensions/KHR_node_visibility/visible";
                add_pointer<1>(asset, clip, used, path, {visibility}, [&](double time) {
                    return std::array{sample(visibility, time, node->visible ? 1.0 : 0.0) != 0.0 ? 1.0 : 0.0};
                }, "STEP");
            }
            continue;
        } else if (element->type != UFBX_ELEMENT_CONSTRAINT) {
            continue;
        }

        for (const auto& track : entry.props) {
            if (track.keys.count && !used.contains(&track)) {
                losses.push_back("Clip '" + std::string(clip_name) + "' did not export property '" +
                    std::string(view(element->name)) + "." + std::string(view(track.name)) + "'.");
            }
        }
    }
}

} // namespace

void add_animations(Asset& asset, const ufbx_scene& scene, const NodeIndices& nodes,
    std::vector<std::string>& losses, const MaterialIndices& materials, const NodeIndices& morph_nodes) {
    for (const auto* constraint : scene.constraints) {
        if (constraint->active) {
            losses.push_back("Active FBX constraint '" + std::string(view(constraint->name)) +
                "' requires baked transforms from the source application.");
        }
    }
    if (!scene.anim_stacks.count) return;

    std::unordered_map<const ufbx_mesh*, MorphData> morphs;
    for (const auto* mesh : scene.meshes) {
        if (mesh->blend_deformers.count) {
            std::vector<std::string> ignored;
            morphs.emplace(mesh, prepare_morphs(*mesh, ignored));
        }
    }

    for (const auto* stack : scene.anim_stacks) {
        if (!stack->anim) continue;
        ufbx_bake_opts options{};
        options.resample_rate = 60.0;
        options.minimum_sample_rate = 60.0;
        options.max_keyframe_segments = 1024;
        options.step_handling = UFBX_BAKE_STEP_HANDLING_IDENTICAL_TIME;
        ufbx_error error{};
        std::unique_ptr<ufbx_baked_anim, decltype(&ufbx_free_baked_anim)> bake(
            ufbx_bake_anim(&scene, stack->anim, &options, &error), ufbx_free_baked_anim);
        if (!bake) {
            char message[512]{};
            ufbx_format_error(message, sizeof(message), &error);
            losses.push_back("Could not bake clip '" + std::string(view(stack->name)) + "': " + message);
            continue;
        }
        ClipWindow window{bake->playback_time_begin, bake->playback_time_end};
        if (!(window.end > window.start)) window = {bake->key_time_min, bake->key_time_max};
        Clip clip(asset, window);

        for (const auto& track : bake->nodes) {
            const auto* node = scene.nodes[track.typed_id];
            if (const auto index = nodes.find(node); index != nodes.end()) {
                add_transform_tracks(clip, track, index->second);
            }
        }
        for (const auto* node : scene.nodes) {
            const auto index = nodes.find(node);
            const auto morph = morphs.find(node->mesh);
            if (index == nodes.end() || morph == morphs.end()) continue;
            const auto redirected = morph_nodes.find(node);
            const int gltf_node = redirected != morph_nodes.end() ? redirected->second : index->second;
            if (asset.nodes[static_cast<std::size_t>(gltf_node)].contains("mesh")) {
                add_morph_tracks(clip, *bake, morph->second, gltf_node);
            }
        }
        add_property_tracks(asset, clip, *bake, scene, nodes, materials, view(stack->name), losses);
        if (clip.channels.size()) asset.animations.push(clip.finish(view(stack->name)));
    }
}

} // namespace egp
