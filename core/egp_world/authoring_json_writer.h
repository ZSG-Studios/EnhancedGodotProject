#pragma once

#include <optional>
#include <string>

namespace egp::documents {
struct AuthoringImage;
}

namespace egp::data {

// Trusted version-1 images from encode_authoring. No partial text on failure.
[[nodiscard]] std::optional<std::string> write_authoring_json(const documents::AuthoringImage &image);

} // namespace egp::data
