#pragma once

#include <optional>
#include <string>

namespace egp::documents {
struct AuthoringImage;
}

namespace egp::data {

// Trusted images from encode_authoring use v1 when scene.roles is absent
// and v2 when scene.roles is present with at least one node binding.
// Other pairings, invalid UTF-8, nonfinite numbers and reported write errors
// return std::nullopt without exposing partial text.
[[nodiscard]] std::optional<std::string> write_authoring_json(const documents::AuthoringImage &image);

} // namespace egp::data
