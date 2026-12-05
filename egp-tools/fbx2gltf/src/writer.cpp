#include "converter.hpp"

#include <rapidjson/stringbuffer.h>
#include <rapidjson/writer.h>
#include <yyjson.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <limits>
#include <memory>
#include <stdexcept>

namespace egp {

Json& Json::operator[](std::string_view key) {
    if (std::holds_alternative<std::nullptr_t>(value_)) value_ = Object{};
    auto& object = std::get<Object>(value_);
    auto found = std::find_if(object.begin(), object.end(), [&](const auto& item) { return item.first == key; });
    if (found == object.end()) {
        object.emplace_back(key, Json{});
        return object.back().second;
    }
    return found->second;
}

const Json& Json::at(std::string_view key) const {
    const auto& object = std::get<Object>(value_);
    auto found = std::find_if(object.begin(), object.end(), [&](const auto& item) { return item.first == key; });
    if (found == object.end()) throw std::out_of_range(std::string(key));
    return found->second;
}

bool Json::contains(std::string_view key) const {
    const auto* object = std::get_if<Object>(&value_);
    return object && std::any_of(object->begin(), object->end(), [&](const auto& item) { return item.first == key; });
}

std::size_t Json::size() const {
    if (const auto* array = std::get_if<Array>(&value_)) return array->size();
    if (const auto* object = std::get_if<Object>(&value_)) return object->size();
    return 0;
}

std::string utf8(const fs::path& path) {
    auto string = path.generic_u8string();
    return {reinterpret_cast<const char*>(string.data()), string.size()};
}

namespace {

using RapidWriter = rapidjson::Writer<rapidjson::StringBuffer, rapidjson::UTF8<>, rapidjson::UTF8<>,
    rapidjson::CrtAllocator, rapidjson::kWriteValidateEncodingFlag>;

void rapid_value(RapidWriter& writer, const Json& json) {
    const auto success = std::visit([&](const auto& value) -> bool {
        using T = std::decay_t<decltype(value)>;
        if constexpr (std::is_same_v<T, std::nullptr_t>) return writer.Null();
        else if constexpr (std::is_same_v<T, bool>) return writer.Bool(value);
        else if constexpr (std::is_same_v<T, std::int64_t>) return writer.Int64(value);
        else if constexpr (std::is_same_v<T, std::uint64_t>) return writer.Uint64(value);
        else if constexpr (std::is_floating_point_v<T>) return writer.Double(value);
        else if constexpr (std::is_same_v<T, std::string>) {
            return writer.String(value.data(), static_cast<rapidjson::SizeType>(value.size()));
        } else if constexpr (std::is_same_v<T, Json::Array>) {
            writer.StartArray();
            for (const auto& child : value) rapid_value(writer, child);
            return writer.EndArray();
        } else {
            writer.StartObject();
            for (const auto& [key, child] : value) {
                if (!writer.Key(key.data(), static_cast<rapidjson::SizeType>(key.size()))) {
                    throw std::runtime_error("Invalid UTF-8 in JSON key");
                }
                rapid_value(writer, child);
            }
            return writer.EndObject();
        }
    }, json.value());
    if (!success) throw std::runtime_error("Invalid text or number in glTF JSON");
}

yyjson_mut_val* yy_value(yyjson_mut_doc* document, const Json& json) {
    auto* result = std::visit([&](const auto& value) -> yyjson_mut_val* {
        using T = std::decay_t<decltype(value)>;
        if constexpr (std::is_same_v<T, std::nullptr_t>) return yyjson_mut_null(document);
        else if constexpr (std::is_same_v<T, bool>) return yyjson_mut_bool(document, value);
        else if constexpr (std::is_same_v<T, std::int64_t>) return yyjson_mut_sint(document, value);
        else if constexpr (std::is_same_v<T, std::uint64_t>) return yyjson_mut_uint(document, value);
        else if constexpr (std::is_floating_point_v<T>) return yyjson_mut_real(document, value);
        else if constexpr (std::is_same_v<T, std::string>) return yyjson_mut_strn(document, value.data(), value.size());
        else if constexpr (std::is_same_v<T, Json::Array>) {
            auto* array = yyjson_mut_arr(document);
            for (const auto& child : value) {
                if (!yyjson_mut_arr_append(array, yy_value(document, child))) throw std::bad_alloc();
            }
            return array;
        } else {
            auto* object = yyjson_mut_obj(document);
            for (const auto& [key, child] : value) {
                if (!yyjson_mut_obj_add(object, yyjson_mut_strn(document, key.data(), key.size()),
                    yy_value(document, child))) throw std::bad_alloc();
            }
            return object;
        }
    }, json.value());
    if (!result) throw std::bad_alloc();
    return result;
}

constexpr std::uint64_t aligned4(std::uint64_t value) { return (value + 3) & ~std::uint64_t(3); }

class Binary {
public:
    std::uint64_t add(std::span<const std::uint8_t> bytes) {
        auto offset = size;
        slices.push_back(bytes);
        size += aligned4(bytes.size());
        return offset;
    }

    void write(std::ostream& file) const {
        for (auto slice : slices) {
            file.write(reinterpret_cast<const char*>(slice.data()), static_cast<std::streamsize>(slice.size()));
            file.write("\0\0\0", static_cast<std::streamsize>(aligned4(slice.size()) - slice.size()));
        }
    }

    std::uint64_t size = 0;

private:
    std::vector<std::span<const std::uint8_t>> slices;
};

std::ofstream output_file(const fs::path& file) {
    std::ofstream output;
    output.exceptions(std::ios::badbit | std::ios::failbit);
    output.open(file, std::ios::binary | std::ios::trunc);
    return output;
}

void word(std::ostream& file, std::uint64_t value) {
    std::array<char, 4> bytes{};
    for (unsigned i = 0; i < bytes.size(); ++i) bytes[i] = static_cast<char>(value >> (i * 8));
    file.write(bytes.data(), bytes.size());
}

std::string uri(const fs::path& path) {
    std::string result;
    constexpr std::string_view hex = "0123456789ABCDEF";
    for (unsigned char c : utf8(path)) {
        if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
            c == '/' || c == '-' || c == '.' || c == '_' || c == '~') {
            result += static_cast<char>(c);
        } else {
            result += '%';
            result += hex[c >> 4];
            result += hex[c & 15];
        }
    }
    return result;
}

Json buffer_view(unsigned buffer, std::uint64_t offset, std::uint64_t size, int target = 0, int stride = 0) {
    Json view = Json::object();
    view["buffer"] = buffer;
    view["byteOffset"] = offset;
    view["byteLength"] = size;
    if (target) view["target"] = target;
    if (stride) view["byteStride"] = stride;
    return view;
}

} // namespace

std::string to_json(const Json& json, Writer writer) {
    if (writer == Writer::yyjson) {
        const std::unique_ptr<yyjson_mut_doc, decltype(&yyjson_mut_doc_free)> document(yyjson_mut_doc_new(nullptr), yyjson_mut_doc_free);
        if (!document) throw std::bad_alloc();
        yyjson_mut_doc_set_root(document.get(), yy_value(document.get(), json));
        std::size_t size = 0;
        std::unique_ptr<char, decltype(&std::free)> output(yyjson_mut_write(document.get(), 0, &size), std::free);
        if (!output) throw std::runtime_error("Invalid text or number in glTF JSON");
        return {output.get(), size};
    }
    rapidjson::StringBuffer output;
    RapidWriter rapid(output);
    rapid_value(rapid, json);
    return {output.GetString(), output.GetSize()};
}

std::uint64_t write_asset(const Asset& asset, const fs::path& directory, const fs::path& stem, bool glb, Writer writer) {
    Json root = Json::object();
    root["asset"]["version"] = "2.0";
    root["asset"]["generator"] = "egp-fbx2gltf " EGP_CONVERTER_VERSION;
    if (asset.roots.size()) {
        Json scene = Json::object();
        scene["nodes"] = asset.roots;
        root["scenes"] = Json::array();
        root["scenes"].push(std::move(scene));
        root["scene"] = 0;
    }
    const std::pair<const char*, const Json&> arrays[] = {
        {"nodes", asset.nodes}, {"meshes", asset.meshes}, {"accessors", asset.accessors},
        {"materials", asset.materials}, {"textures", asset.textures}, {"samplers", asset.samplers},
        {"skins", asset.skins}, {"animations", asset.animations}, {"cameras", asset.cameras},
    };
    for (const auto& [name, array] : arrays) if (array.size()) root[name] = array;
    if (asset.lights.size()) root["extensions"]["KHR_lights_punctual"]["lights"] = asset.lights;

    Json views = Json::array();
    Binary binary;
    std::uint64_t fallback_size = 0;
    for (const auto& view : asset.views) {
        if (view.compressed.empty()) {
            const auto offset = binary.add(view.bytes);
            views.push(buffer_view(0, offset, view.bytes.size(), view.target, view.stride));
        } else {
            auto encoded = buffer_view(1, fallback_size, view.bytes.size(), view.target, view.stride);
            fallback_size += aligned4(view.bytes.size());
            auto& extension = encoded["extensions"]["EXT_meshopt_compression"];
            extension = buffer_view(0, binary.add(view.compressed), view.compressed.size(), 0, view.compression_stride);
            extension["count"] = view.count;
            extension["mode"] = view.mode;
            views.push(std::move(encoded));
        }
    }

    std::uint64_t total = 0;
    Json images = Json::array();
    if (!glb && !asset.images.empty()) fs::create_directory(directory / "textures");
    for (const auto& image : asset.images) {
        Json item = Json::object();
        if (glb) {
            item["bufferView"] = views.size();
            item["mimeType"] = image.mime;
            views.push(buffer_view(0, binary.add(image.bytes), image.bytes.size()));
        } else {
            const auto path = fs::path("textures") / ("image-" + std::to_string(images.size()) +
                (image.mime == "image/jpeg" ? ".jpg" : ".png"));
            auto output = output_file(directory / path);
            output.write(reinterpret_cast<const char*>(image.bytes.data()), static_cast<std::streamsize>(image.bytes.size()));
            output.close();
            item["uri"] = uri(path);
            total += image.bytes.size();
        }
        images.push(std::move(item));
    }
    if (images.size()) root["images"] = std::move(images);
    if (views.size()) root["bufferViews"] = std::move(views);

    auto binary_path = stem;
    binary_path += ".bin";
    if (binary.size) {
        Json buffer = Json::object();
        buffer["byteLength"] = binary.size;
        if (!glb) buffer["uri"] = uri(binary_path);
        root["buffers"] = Json::array();
        root["buffers"].push(std::move(buffer));
    }
    auto used = asset.extensions;
    auto required = asset.required_extensions;
    if (fallback_size) {
        Json fallback = Json::object();
        fallback["byteLength"] = fallback_size;
        fallback["extensions"]["EXT_meshopt_compression"]["fallback"] = true;
        root["buffers"].push(std::move(fallback));
        used.insert("EXT_meshopt_compression");
        required.insert("EXT_meshopt_compression");
    }
    for (const auto& name : required) used.insert(name);
    if (!used.empty()) {
        root["extensionsUsed"] = Json::array();
        for (const auto& name : used) root["extensionsUsed"].push(name);
    }
    if (!required.empty()) {
        root["extensionsRequired"] = Json::array();
        for (const auto& name : required) root["extensionsRequired"].push(name);
    }

    auto json = to_json(root, writer);
    auto output_path = stem;
    output_path += glb ? ".glb" : ".gltf";
    auto output = output_file(directory / output_path);
    if (glb) {
        const auto json_length = aligned4(json.size());
        total = 12 + 8 + json_length + (binary.size ? 8 + binary.size : 0);
        if (total > std::numeric_limits<std::uint32_t>::max()) {
            throw std::runtime_error("GLB exceeds the 32-bit container size limit. Use --format gltf.");
        }
        word(output, 0x46546C67);
        word(output, 2);
        word(output, total);
        word(output, json_length);
        word(output, 0x4E4F534A);
        output.write(json.data(), static_cast<std::streamsize>(json.size()));
        output.write("   ", static_cast<std::streamsize>(json_length - json.size()));
        if (binary.size) {
            word(output, binary.size);
            word(output, 0x004E4942);
            binary.write(output);
        }
    } else {
        output.write(json.data(), static_cast<std::streamsize>(json.size()));
        output.put('\n');
        if (binary.size) {
            auto bin = output_file(directory / binary_path);
            binary.write(bin);
            bin.close();
        }
        total += json.size() + 1 + binary.size;
    }
    output.close();
    return total;
}

} // namespace egp
