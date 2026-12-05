#pragma once

#include <memory>

#include <ufbx.h>

#include "converter.hpp"

namespace egp {

class Materials {
public:
    Materials(Asset& asset, const Options& options, const fs::path& source, std::vector<std::string>& losses);
    ~Materials();

    int add(const ufbx_material* material, const ufbx_mesh* mesh);
    bool is_blended(int material) const;
    int tangent_uv(int material) const;
    const std::vector<int>& variants(std::uint32_t source_material) const;

private:
    struct State;
    std::unique_ptr<State> state_;
};

} // namespace egp
