#pragma once

#include <cstdint>
#include <filesystem>
#include <initializer_list>
#include <set>
#include <span>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>
#include <variant>
#include <vector>

namespace egp {

namespace fs = std::filesystem;

class Json {
public:
    using Array = std::vector<Json>;
    using Object = std::vector<std::pair<std::string, Json>>;
    using Value = std::variant<std::nullptr_t, bool, std::int64_t, std::uint64_t,
        float, double, std::string, Array, Object>;

    Json() = default;
    Json(bool value) : value_(value) {}
    Json(float value) : value_(value) {}
    Json(double value) : value_(value) {}
    template<class T> requires (std::is_integral_v<T> && !std::is_same_v<T, bool>)
    Json(T value) : value_(static_cast<std::conditional_t<std::is_signed_v<T>,
        std::int64_t, std::uint64_t>>(value)) {}
    Json(const char* value) : value_(std::string(value)) {}
    Json(std::string_view value) : value_(std::string(value)) {}
    Json(std::string value) : value_(std::move(value)) {}
    Json(std::initializer_list<Json> values) : value_(Array(values)) {}

    static Json array() { return Json(Array{}); }
    static Json object() { return Json(Object{}); }
    Json& operator[](std::string_view key);
    const Json& at(std::string_view key) const;
    Json& operator[](std::size_t index) { return std::get<Array>(value_).at(index); }
    const Json& operator[](std::size_t index) const { return std::get<Array>(value_).at(index); }
    bool contains(std::string_view key) const;
    std::size_t size() const;
    void push(Json value) { std::get<Array>(value_).push_back(std::move(value)); }
    const Value& value() const { return value_; }

private:
    explicit Json(Array values) : value_(std::move(values)) {}
    explicit Json(Object values) : value_(std::move(values)) {}
    Value value_ = nullptr;
};

enum class Format { glb, gltf, both };
enum class Writer { rapidjson, yyjson };

struct Options {
    Format format = Format::glb;
    Writer writer = Writer::yyjson;
    bool meshopt = false;
    bool recursive = false;
    bool strict = false;
    bool allow_missing_textures = false;
    unsigned jobs = 0;
    std::vector<fs::path> texture_roots;
    fs::path output;
    fs::path report;
};

struct Image {
    std::string mime;
    std::vector<std::uint8_t> bytes;
};

struct BufferView {
    std::vector<std::uint8_t> bytes;
    std::vector<std::uint8_t> compressed;
    std::size_t count = 0;
    int target = 0;
    int stride = 0;
    int compression_stride = 0;
    const char* mode = nullptr;
};

struct Asset {
    explicit Asset(bool compressed) : use_meshopt(compressed) {}

    Json nodes = Json::array();
    Json roots = Json::array();
    Json meshes = Json::array();
    Json materials = Json::array();
    Json textures = Json::array();
    Json samplers = Json::array();
    Json skins = Json::array();
    Json animations = Json::array();
    Json cameras = Json::array();
    Json lights = Json::array();
    Json accessors = Json::array();
    std::vector<Image> images;
    std::vector<BufferView> views;
    std::set<std::string> extensions;
    std::set<std::string> required_extensions;
    bool use_meshopt;

    int add_float_accessor(std::span<const float> data, int components, std::string_view type,
        bool bounds = false, int target = 0, bool mesh = false);
    int add_u16_accessor(std::span<const std::uint16_t> data, int components, std::string_view type,
        int target = 0, bool mesh = false);
    int add_indices(std::span<const std::uint32_t> data, std::size_t vertices, bool preserve_order);

private:
    int add_accessor(std::span<const std::uint8_t> bytes, std::size_t count, int component_type,
        std::string_view type, int target, int stride, const char* compression_mode,
        std::vector<std::uint8_t> compressed);
};

class WorkerPool;

struct Job {
    fs::path input;
    fs::path destination;
    fs::path stem;
};

struct Result {
    std::string error;
    std::vector<std::string> losses;
    double parse_ms = 0;
    double material_ms = 0;
    double geometry_ms = 0;
    double animation_ms = 0;
    double write_ms = 0;
    double total_ms = 0;
    std::uint64_t geometry_bytes = 0;
    std::uint64_t texture_bytes = 0;
    std::uint64_t output_bytes = 0;
};

Result convert(const Job& job, const Options& options, WorkerPool& pool);
std::string utf8(const fs::path& path);
std::string to_json(const Json& json, Writer writer);
std::uint64_t write_asset(const Asset& asset, const fs::path& directory,
    const fs::path& stem, bool glb, Writer writer);

} // namespace egp
