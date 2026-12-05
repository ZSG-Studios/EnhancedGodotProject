#pragma once

#include "converter.hpp"
#include "ufbx.h"

#include <unordered_map>

namespace egp {

using NodeIndices = std::unordered_map<const ufbx_node*, int>;
using MaterialIndices = std::unordered_map<const ufbx_material*, std::vector<int>>;

struct SkinInfluence {
    std::uint16_t joint;
    float weight;
};

struct SkinData {
    std::vector<int> joints;
    std::vector<float> inverse_binds;
    std::vector<std::size_t> vertex_offsets;
    std::vector<SkinInfluence> influences;
    std::size_t max_influences = 0;
};

struct MorphTarget {
    const ufbx_blend_shape* shape;
    std::string name;
    float default_weight;
};

struct MorphRange {
    const ufbx_blend_channel* channel;
    std::size_t first;
};

struct MorphData {
    std::vector<MorphTarget> targets;
    std::vector<MorphRange> channels;
};

SkinData prepare_skin(const ufbx_mesh& mesh, const NodeIndices& nodes, std::vector<std::string>& losses);
void add_skin_attributes(Asset& asset, Json& attributes, const SkinData& skin,
    std::span<const std::uint32_t> control_points);
int add_skin(Asset& asset, const SkinData& skin);

MorphData prepare_morphs(const ufbx_mesh& mesh, std::vector<std::string>& losses);
Json add_morph_targets(Asset& asset, const MorphData& morph, std::span<const std::uint32_t> control_points);
void set_morph_metadata(Json& mesh, const MorphData& morph);

void add_animations(Asset& asset, const ufbx_scene& scene, const NodeIndices& nodes,
    std::vector<std::string>& losses, const MaterialIndices& materials = {}, const NodeIndices& morph_nodes = {});

} // namespace egp
