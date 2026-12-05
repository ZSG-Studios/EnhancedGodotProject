#include "materials.hpp"

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <wincodec.h>
#include <wrl/client.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <limits>
#include <map>
#include <optional>
#include <set>
#include <stdexcept>
#include <string_view>

namespace egp {
namespace {

using Microsoft::WRL::ComPtr;

constexpr unsigned max_image_side = 32768;
constexpr std::size_t max_image_pixels = 64u * 1024u * 1024u;

std::string fbx_text(ufbx_string value) {
    return value.length ? std::string(value.data, value.length) : std::string{};
}

fs::path fbx_path(ufbx_string value) {
    auto name = fbx_text(value);
    std::replace(name.begin(), name.end(), '\\', '/');
    return fs::path(std::u8string(name.begin(), name.end()));
}

std::string path_text(const fs::path& path) {
    auto utf8 = path.u8string();
    return {utf8.begin(), utf8.end()};
}

double unit(double value) {
    return std::isfinite(value) ? std::clamp(value, 0.0, 1.0) : 0.0;
}

double value_of(const ufbx_material_map& map, double fallback) {
    return map.has_value && std::isfinite(map.value_real) ? map.value_real : fallback;
}

const ufbx_texture* texture_of(const ufbx_material_map& map) {
    return map.texture_enabled && !map.feature_disabled ? map.texture : nullptr;
}

bool is_max_physical_material(const ufbx_material& material) {
    if (material.shader_type == UFBX_SHADER_3DS_MAX_PHYSICAL_MATERIAL) return true;
    // An OSL shader binding can take precedence over the authored 3ds Max class in ufbx.
    const auto class_a = static_cast<std::uint32_t>(ufbx_find_int(&material.props, "3dsMax|ClassIDa", 0));
    const auto class_b = static_cast<std::uint32_t>(ufbx_find_int(&material.props, "3dsMax|ClassIDb", 0));
    return class_a == 0x3d6b1cecu && class_b == 0xdeadc001u;
}

std::array<double, 4> color_of(const ufbx_material_map& map, double fallback) {
    if (!map.has_value) return {fallback, fallback, fallback, 1.0};
    if (map.value_components == 1) {
        return {map.value_real, map.value_real, map.value_real, 1.0};
    }
    return {map.value_vec4.x, map.value_vec4.y, map.value_vec4.z,
            map.value_components == 4 ? map.value_vec4.w : 1.0};
}

void wic_check(HRESULT result, const char* operation) {
    if (FAILED(result)) throw std::runtime_error(operation);
}

struct Pixels {
    unsigned width;
    unsigned height;
    std::vector<std::uint8_t> rgba;

    Pixels(unsigned image_width, unsigned image_height) : width(image_width), height(image_height) {
        const auto size = static_cast<std::size_t>(width) * height;
        if (!width || !height || width > max_image_side || height > max_image_side || size > max_image_pixels) {
            throw std::runtime_error("image dimensions exceed the conversion limit");
        }
        rgba.resize(size * 4);
    }

    std::array<double, 4> sample(unsigned x, unsigned y, unsigned target_width, unsigned target_height) const {
        const double sx = std::clamp((x + 0.5) * width / target_width - 0.5, 0.0, static_cast<double>(width - 1));
        const double sy = std::clamp((y + 0.5) * height / target_height - 0.5, 0.0, static_cast<double>(height - 1));
        const auto left = static_cast<unsigned>(sx);
        const auto top = static_cast<unsigned>(sy);
        const auto right = std::min(left + 1, width - 1);
        const auto bottom = std::min(top + 1, height - 1);
        std::array<double, 4> result{};
        for (unsigned i = 0; i < result.size(); ++i) {
            const auto a = std::lerp(rgba[(static_cast<std::size_t>(top) * width + left) * 4 + i],
                                     rgba[(static_cast<std::size_t>(top) * width + right) * 4 + i], sx - left);
            const auto b = std::lerp(rgba[(static_cast<std::size_t>(bottom) * width + left) * 4 + i],
                                     rgba[(static_cast<std::size_t>(bottom) * width + right) * 4 + i], sx - left);
            result[i] = std::lerp(a, b, sy - top) / 255.0;
        }
        return result;
    }

    void put(unsigned x, unsigned y, const std::array<double, 4>& values) {
        const auto offset = (static_cast<std::size_t>(y) * width + x) * 4;
        for (unsigned i = 0; i < values.size(); ++i) {
            rgba[offset + i] = static_cast<std::uint8_t>(std::lround(unit(values[i]) * 255.0));
        }
    }
};

class Wic {
public:
    Wic() {
        const HRESULT initialized = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        if (initialized != RPC_E_CHANGED_MODE) wic_check(initialized, "initializing Windows image codecs");
        owns_com_ = SUCCEEDED(initialized);
        const HRESULT created = CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER,
                                                  IID_PPV_ARGS(factory_.GetAddressOf()));
        if (FAILED(created) && owns_com_) CoUninitialize();
        wic_check(created, "opening Windows image codecs");
    }

    ~Wic() {
        factory_.Reset();
        if (owns_com_) CoUninitialize();
    }

    Pixels decode(const std::vector<std::uint8_t>& bytes) const {
        if (bytes.size() > std::numeric_limits<DWORD>::max()) throw std::runtime_error("image file is too large");
        ComPtr<IWICStream> stream;
        ComPtr<IWICBitmapDecoder> decoder;
        ComPtr<IWICBitmapFrameDecode> frame;
        ComPtr<IWICFormatConverter> converter;
        wic_check(factory_->CreateStream(&stream), "creating an image stream");
        wic_check(stream->InitializeFromMemory(const_cast<BYTE*>(bytes.data()), static_cast<DWORD>(bytes.size())),
                  "reading the image stream");
        wic_check(factory_->CreateDecoderFromStream(stream.Get(), nullptr, WICDecodeMetadataCacheOnDemand, &decoder),
                  "unsupported or corrupt image format");
        wic_check(decoder->GetFrame(0, &frame), "reading the image frame");
        UINT width = 0, height = 0;
        wic_check(frame->GetSize(&width, &height), "reading image dimensions");
        Pixels pixels(width, height);
        wic_check(factory_->CreateFormatConverter(&converter), "creating an image format converter");
        wic_check(converter->Initialize(frame.Get(), GUID_WICPixelFormat32bppRGBA, WICBitmapDitherTypeNone,
                                       nullptr, 0.0, WICBitmapPaletteTypeCustom), "converting the image to RGBA");
        wic_check(converter->CopyPixels(nullptr, width * 4, static_cast<UINT>(pixels.rgba.size()), pixels.rgba.data()),
                  "decoding image pixels");
        return pixels;
    }

    Image encode(Pixels&& pixels) const {
        ComPtr<IStream> stream;
        ComPtr<IWICBitmapEncoder> encoder;
        ComPtr<IWICBitmapFrameEncode> frame;
        wic_check(CreateStreamOnHGlobal(nullptr, TRUE, &stream), "creating a PNG stream");
        wic_check(factory_->CreateEncoder(GUID_ContainerFormatPng, nullptr, &encoder), "opening the PNG encoder");
        wic_check(encoder->Initialize(stream.Get(), WICBitmapEncoderNoCache), "initializing the PNG encoder");
        wic_check(encoder->CreateNewFrame(&frame, nullptr), "creating the PNG frame");
        wic_check(frame->Initialize(nullptr), "initializing the PNG frame");
        wic_check(frame->SetSize(pixels.width, pixels.height), "setting PNG dimensions");
        WICPixelFormatGUID format = GUID_WICPixelFormat32bppBGRA;
        wic_check(frame->SetPixelFormat(&format), "setting the PNG pixel format");
        if (format != GUID_WICPixelFormat32bppBGRA) throw std::runtime_error("PNG encoder changed the BGRA format");
        for (std::size_t offset = 0; offset < pixels.rgba.size(); offset += 4) {
            std::swap(pixels.rgba[offset], pixels.rgba[offset + 2]);
        }
        wic_check(frame->WritePixels(pixels.height, pixels.width * 4, static_cast<UINT>(pixels.rgba.size()),
                                    pixels.rgba.data()), "writing PNG pixels");
        wic_check(frame->Commit(), "committing the PNG frame");
        wic_check(encoder->Commit(), "committing the PNG image");
        STATSTG stat{};
        wic_check(stream->Stat(&stat, STATFLAG_NONAME), "reading the PNG size");
        if (stat.cbSize.QuadPart > std::numeric_limits<ULONG>::max()) throw std::runtime_error("encoded PNG is too large");
        Image result{"image/png", std::vector<std::uint8_t>(static_cast<std::size_t>(stat.cbSize.QuadPart))};
        wic_check(stream->Seek({}, STREAM_SEEK_SET, nullptr), "rewinding the PNG stream");
        ULONG count = 0;
        wic_check(stream->Read(result.bytes.data(), static_cast<ULONG>(result.bytes.size()), &count), "reading encoded PNG bytes");
        if (count != result.bytes.size()) throw std::runtime_error("incomplete PNG stream");
        return result;
    }

private:
    ComPtr<IWICImagingFactory> factory_;
    bool owns_com_ = false;
};

Pixels decode_tga(const std::vector<std::uint8_t>& bytes) {
    if (bytes.size() < 18 || bytes[1] != 0) throw std::runtime_error("invalid or color-mapped TGA image");
    const unsigned type = bytes[2];
    const bool rle = type == 10 || type == 11;
    const bool grayscale = type == 3 || type == 11;
    const unsigned depth = bytes[16];
    const bool supported_depth = grayscale ? depth == 8 || depth == 16 : depth == 16 || depth == 24 || depth == 32;
    if (!(type == 2 || type == 3 || type == 10 || type == 11) || !supported_depth) {
        throw std::runtime_error("unsupported TGA pixel layout");
    }
    Pixels pixels(bytes[12] | (unsigned(bytes[13]) << 8), bytes[14] | (unsigned(bytes[15]) << 8));
    const unsigned attributes = bytes[17] & 0xf;
    const bool from_top = (bytes[17] & 0x20) != 0;
    const bool from_right = (bytes[17] & 0x10) != 0;
    std::size_t pos = 18 + bytes[0], written = 0;
    const auto count = pixels.rgba.size() / 4;
    const auto get_pixel = [&] {
        const auto stride = depth / 8;
        if (pos > bytes.size() || bytes.size() - pos < stride) throw std::runtime_error("truncated TGA image");
        const auto* input = bytes.data() + pos;
        pos += stride;
        std::array<std::uint8_t, 4> result{0, 0, 0, 255};
        if (grayscale) {
            result[0] = result[1] = result[2] = input[0];
            if (depth == 16) result[3] = input[1];
        } else if (depth == 16) {
            const unsigned packed = input[0] | (unsigned(input[1]) << 8);
            for (unsigned channel = 0; channel < 3; ++channel) {
                const auto value = (packed >> ((2 - channel) * 5)) & 31;
                result[channel] = static_cast<std::uint8_t>((value << 3) | (value >> 2));
            }
            if (attributes) result[3] = packed & 0x8000 ? 255 : 0;
        } else {
            result[0] = input[2];
            result[1] = input[1];
            result[2] = input[0];
            if (depth == 32 && attributes) result[3] = input[3];
        }
        return result;
    };
    while (written < count) {
        if (rle && pos >= bytes.size()) throw std::runtime_error("truncated TGA packet");
        const unsigned packet = rle ? bytes[pos++] : 0;
        const auto run = (packet & 0x7f) + 1;
        if (run > count - written) throw std::runtime_error("invalid TGA packet size");
        const bool repeated = (packet & 0x80) != 0;
        auto pixel = get_pixel();
        for (unsigned i = 0; i < run; ++i, ++written) {
            if (i != 0 && !repeated) pixel = get_pixel();
            const auto x = written % pixels.width;
            const auto y = written / pixels.width;
            const auto column = from_right ? pixels.width - 1 - x : x;
            const auto row = from_top ? y : pixels.height - 1 - y;
            std::copy(pixel.begin(), pixel.end(), pixels.rgba.data() + (row * pixels.width + column) * 4);
        }
    }
    return pixels;
}

bool is_tga(ufbx_string name) {
    const auto value = fbx_text(name);
    return value.size() >= 4 && _stricmp(value.c_str() + value.size() - 4, ".tga") == 0;
}

std::string image_type(const std::vector<std::uint8_t>& bytes) {
    constexpr std::array<std::uint8_t, 8> png{0x89, 'P', 'N', 'G', 13, 10, 26, 10};
    if (bytes.size() >= 33 && std::equal(png.begin(), png.end(), bytes.begin())) return "image/png";
    if (bytes.size() >= 4 && bytes[0] == 0xff && bytes[1] == 0xd8 && bytes[2] == 0xff) return "image/jpeg";
    return {};
}

bool png_has_alpha(const std::vector<std::uint8_t>& bytes) {
    if (bytes[25] == 4 || bytes[25] == 6) return true;
    for (std::size_t pos = 8; pos + 12 <= bytes.size();) {
        const std::uint32_t size = (std::uint32_t(bytes[pos]) << 24) | (std::uint32_t(bytes[pos + 1]) << 16) |
                                   (std::uint32_t(bytes[pos + 2]) << 8) | bytes[pos + 3];
        const std::string_view type(reinterpret_cast<const char*>(bytes.data() + pos + 4), 4);
        if (type == "IDAT") break;
        if (type == "tRNS") return true;
        if (size > bytes.size() - pos - 12) break;
        pos += 12 + size;
    }
    return false;
}

enum class Alpha { opaque, mask, blend };

struct Binding {
    int image = -1;
    int uv = 0;
    int wrap_s = 10497;
    int wrap_t = 10497;
    double x = 0;
    double y = 0;
    double sx = 1;
    double sy = 1;
    double rotation = 0;

    bool has_image() const { return image >= 0; }
    bool transformed() const { return x != 0 || y != 0 || sx != 1 || sy != 1 || rotation != 0; }

    bool same_coordinates(const Binding& other) const {
        const auto close_enough = [](double a, double b) { return std::abs(a - b) < 1e-7; };
        return uv == other.uv && wrap_s == other.wrap_s && wrap_t == other.wrap_t &&
               close_enough(x, other.x) && close_enough(y, other.y) && close_enough(sx, other.sx) && close_enough(sy, other.sy) &&
               close_enough(rotation, other.rotation);
    }
};

double blend_color(ufbx_blend_mode mode, double dst, double src) {
    switch (mode) {
    case UFBX_BLEND_TRANSLUCENT:
    case UFBX_BLEND_OVER:
    case UFBX_BLEND_REPLACE: return src;
    case UFBX_BLEND_ADDITIVE:
    case UFBX_BLEND_LINEAR_DODGE: return unit(dst + src);
    case UFBX_BLEND_MULTIPLY: return dst * src;
    case UFBX_BLEND_MULTIPLY_2X: return unit(2 * dst * src);
    case UFBX_BLEND_DARKEN: return std::min(dst, src);
    case UFBX_BLEND_LIGHTEN: return std::max(dst, src);
    case UFBX_BLEND_SCREEN: return 1 - (1 - dst) * (1 - src);
    case UFBX_BLEND_DIFFERENCE: return std::abs(dst - src);
    case UFBX_BLEND_EXCLUSION: return dst + src - 2 * src * dst;
    case UFBX_BLEND_SUBTRACT: return unit(dst - src);
    default: return -1;
    }
}

std::vector<std::uint8_t> read_image(const fs::path& path) {
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    const auto size = file.tellg();
    if (!file || size <= 0 || size > std::streamoff(512) * 1024 * 1024) {
        throw std::runtime_error("cannot read image " + path_text(path));
    }
    std::vector<std::uint8_t> bytes(static_cast<std::size_t>(size));
    file.seekg(0);
    if (!file.read(reinterpret_cast<char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()))) {
        throw std::runtime_error("cannot read image " + path_text(path));
    }
    return bytes;
}

// Compare Windows paths by identity before treating multiple spellings as ambiguous.
std::optional<fs::path> first_image(const std::vector<fs::path>& candidates) {
    std::optional<fs::path> found;
    for (const auto& candidate : candidates) {
        std::error_code error;
        if (candidate.empty() || !fs::is_regular_file(candidate, error)) continue;
        if (found && !fs::equivalent(*found, candidate, error)) {
            throw std::runtime_error("ambiguous image paths " + path_text(*found) + " and " + path_text(candidate));
        }
        found = candidate;
    }
    return found;
}

} // namespace

struct Materials::State {
    struct ImageEntry {
        Image value;
        int exported = -1;
    };

    Asset& asset;
    const Options& options;
    const fs::path source;
    std::vector<std::string>& losses;
    std::unique_ptr<Wic> wic;
    std::vector<ImageEntry> image_store;
    std::map<std::uint32_t, int> image_by_texture;
    std::map<std::pair<std::size_t, std::size_t>, std::vector<int>> images_by_hash;
    std::map<std::pair<int, int>, int> sampler_ids;
    std::map<std::pair<int, int>, int> texture_ids;
    std::map<std::pair<std::uint32_t, std::vector<std::string>>, int> material_ids;
    std::map<std::uint32_t, std::vector<int>> material_variants;
    std::vector<Alpha> alphas;
    std::vector<int> normal_uvs;
    std::map<int, Alpha> image_alphas;

    State(Asset& target, const Options& settings, const fs::path& file, std::vector<std::string>& diagnostics)
        : asset(target), options(settings), source(file), losses(diagnostics) {}

    Wic& images() {
        if (!wic) wic = std::make_unique<Wic>();
        return *wic;
    }

    const Image& image_at(int id) const {
        const auto& entry = image_store[id];
        return entry.exported >= 0 ? asset.images[entry.exported] : entry.value;
    }

    int export_image(int id) {
        auto& entry = image_store[id];
        if (entry.exported >= 0) return entry.exported;
        entry.exported = static_cast<int>(asset.images.size());
        asset.images.push_back(std::move(entry.value));
        return entry.exported;
    }

    int add_image(Image image) {
        const std::string_view contents(reinterpret_cast<const char*>(image.bytes.data()), image.bytes.size());
        auto& candidates = images_by_hash[{image.bytes.size(), std::hash<std::string_view>{}(contents)}];
        for (int id : candidates) {
            const auto& existing = image_at(id);
            if (existing.mime == image.mime && existing.bytes == image.bytes) return id;
        }
        const auto id = static_cast<int>(image_store.size());
        image_store.push_back({std::move(image)});
        candidates.push_back(id);
        return id;
    }

    std::vector<std::uint8_t> read_texture(const ufbx_texture& texture) const {
        ufbx_blob embedded = texture.content;
        if (!embedded.size && texture.video) embedded = texture.video->content;
        if (embedded.size) {
            const auto* bytes = static_cast<const std::uint8_t*>(embedded.data);
            return {bytes, bytes + embedded.size};
        }

        const auto folder = source.parent_path();
        const auto relative = fbx_path(texture.relative_filename);
        const auto resolved = fbx_path(texture.filename);
        const auto original = fbx_path(texture.absolute_filename);
        const auto base = !relative.empty() ? relative.filename() : (!resolved.empty() ? resolved.filename() : original.filename());
        auto fbx_media = source.stem();
        fbx_media += L".fbm";
        const auto local = [&folder](const fs::path& path) {
            return !path.empty() && !path.has_root_path() ? folder / path : fs::path{};
        };
        if (auto path = first_image({local(relative), local(resolved)})) return read_image(*path);
        if (!base.empty()) {
            if (auto path = first_image({folder / fbx_media / base})) return read_image(*path);
        }
        std::vector<fs::path> exact;
        std::vector<fs::path> basenames;
        for (const auto& root : options.texture_roots) {
            if (!relative.empty() && !relative.has_root_path()) exact.push_back(root / relative);
            if (!resolved.empty() && !resolved.has_root_path()) exact.push_back(root / resolved);
            if (!base.empty()) basenames.push_back(root / base);
        }
        if (auto path = first_image(exact)) return read_image(*path);
        if (auto path = first_image(basenames)) return read_image(*path);
        if (!base.empty()) {
            if (auto path = first_image({folder / base})) return read_image(*path);
        }
        throw std::runtime_error("missing image " + path_text(!relative.empty() ? relative : (!resolved.empty() ? resolved : original)));
    }

    int file_image(const ufbx_texture& texture, const std::string& context) {
        if (const auto it = image_by_texture.find(texture.element_id); it != image_by_texture.end()) return it->second;
        try {
            auto bytes = read_texture(texture);
            auto mime = image_type(bytes);
            const bool tga = is_tga(texture.relative_filename) || is_tga(texture.filename) || is_tga(texture.absolute_filename);
            auto image = !mime.empty() ? Image{std::move(mime), std::move(bytes)} :
                images().encode(tga ? decode_tga(bytes) : images().decode(bytes));
            return image_by_texture.emplace(texture.element_id, add_image(std::move(image))).first->second;
        } catch (const std::runtime_error& error) {
            const std::string message = context + " (texture '" + fbx_text(texture.name) + "'): " + error.what();
            if (!options.allow_missing_textures) throw std::runtime_error(message);
            losses.push_back(message + "; using the material factor");
            return image_by_texture.emplace(texture.element_id, -1).first->second;
        }
    }

    std::optional<Binding> coordinates(const ufbx_texture& texture, const ufbx_mesh* mesh, const std::string& context) {
        Binding result;
        if (!mesh || !mesh->vertex_uv.exists) {
            losses.push_back(context + ": the mesh has no UV coordinates");
            return {};
        }
        if (texture.uv_set.length) {
            const auto name = fbx_text(texture.uv_set);
            bool found = false;
            for (std::size_t index = 0; index < mesh->uv_sets.count; ++index) {
                const auto& uv = mesh->uv_sets.data[index];
                if (uv.vertex_uv.exists && fbx_text(uv.name) == name) {
                    result.uv = static_cast<int>(index);
                    found = true;
                    break;
                }
            }
            if (!found) losses.push_back(context + ": UV set '" + name + "' is absent; using the primary set");
        }
        result.wrap_s = texture.wrap_u == UFBX_WRAP_CLAMP ? 33071 : 10497;
        result.wrap_t = texture.wrap_v == UFBX_WRAP_CLAMP ? 33071 : 10497;
        if (!texture.has_uv_transform) return result;

        // FBX UVs and glTF UVs use opposite V directions, so conjugate by the V flip.
        const auto& matrix = texture.uv_to_texture;
        const double a = matrix.m00, b = -matrix.m10, c = -matrix.m01, d = matrix.m11;
        result.x = matrix.m01 + matrix.m03;
        result.y = 1 - matrix.m11 - matrix.m13;
        result.sx = std::hypot(a, b);
        if (result.sx > 1e-12) {
            result.sy = (a * d - b * c) / result.sx;
            result.rotation = std::atan2(b, a);
        } else {
            result.sy = std::hypot(c, d);
            result.rotation = std::atan2(-c, d);
        }
        if (std::abs(c + result.sy * std::sin(result.rotation)) > 1e-6 ||
            std::abs(d - result.sy * std::cos(result.rotation)) > 1e-6) {
            losses.push_back(context + ": approximated a sheared texture transform");
        }
        return result;
    }

    Binding bind(const ufbx_texture* texture, const ufbx_mesh* mesh, const std::string& context, unsigned depth = 0) {
        if (!texture) return {};
        if (depth > 32) {
            losses.push_back(context + ": exceeded the texture layer nesting limit");
            return {};
        }
        if (texture->type == UFBX_TEXTURE_LAYERED) {
            return composite(*texture, mesh, context, depth);
        }
        if (texture->type != UFBX_TEXTURE_FILE) {
            losses.push_back(context + ": shader or procedural texture requires baking in the source application");
            return {};
        }
        // Check the referenced image even when the primitive lacks the UVs to use it.
        const int image = file_image(*texture, context);
        auto result = coordinates(*texture, mesh, context);
        if (!result || image < 0) return {};
        result->image = image;
        return *result;
    }

    Binding composite(const ufbx_texture& texture, const ufbx_mesh* mesh, const std::string& context, unsigned depth) {
        struct Layer { Binding binding; const ufbx_texture_layer* source; };
        std::vector<Layer> layers;
        for (const auto& source_layer : texture.layers) {
            auto layer = bind(source_layer.texture, mesh, context, depth + 1);
            if (!layer.has_image() || source_layer.alpha <= 0) continue;
            if (!layers.empty() && (!layer.same_coordinates(layers.front().binding) ||
                                    blend_color(source_layer.blend_mode, 0.5, 0.5) < 0)) {
                losses.push_back(context + ": omitted a texture layer with incompatible coordinates or blend mode");
                continue;
            }
            layers.push_back({layer, &source_layer});
        }
        if (layers.empty()) return {};
        Binding result = layers.front().binding;
        if (layers.size() == 1 && layers.front().source->alpha == 1) return result;

        std::vector<Pixels> decoded;
        unsigned width = 1, height = 1;
        for (const auto& layer : layers) {
            decoded.push_back(images().decode(image_at(layer.binding.image).bytes));
            width = std::max(width, decoded.back().width);
            height = std::max(height, decoded.back().height);
        }
        Pixels output(width, height);
        for (unsigned y = 0; y < height; ++y) {
            for (unsigned x = 0; x < width; ++x) {
                std::array<double, 4> dst{};
                for (std::size_t i = 0; i < layers.size(); ++i) {
                    const auto src = decoded[i].sample(x, y, width, height);
                    const auto& layer = *layers[i].source;
                    const double alpha = src[3] * unit(layer.alpha);
                    const double combined_alpha = alpha + (1 - alpha) * dst[3];
                    if (combined_alpha == 0) continue;
                    for (unsigned channel = 0; channel < 3; ++channel) {
                        double color = i == 0 ? src[channel] : blend_color(layer.blend_mode, dst[channel], src[channel]);
                        if (layer.blend_mode == UFBX_BLEND_REPLACE || layer.blend_mode == UFBX_BLEND_OVER) color = src[channel];
                        dst[channel] = ((1 - alpha) * dst[3] * dst[channel] +
                                        alpha * ((1 - dst[3]) * src[channel] + dst[3] * color)) / combined_alpha;
                    }
                    dst[3] = combined_alpha;
                }
                output.put(x, y, dst);
            }
        }
        result.image = add_image(images().encode(std::move(output)));
        return result;
    }

    Alpha image_alpha(int image) {
        if (auto previous = image_alphas.find(image); previous != image_alphas.end()) return previous->second;
        Alpha alpha = Alpha::opaque;
        const auto& input = image_at(image);
        if (input.mime == "image/png" && png_has_alpha(input.bytes)) {
            auto pixels = images().decode(input.bytes);
            for (std::size_t offset = 3; offset < pixels.rgba.size(); offset += 4) {
                if (pixels.rgba[offset] == 0) alpha = Alpha::mask;
                if (pixels.rgba[offset] > 0 && pixels.rgba[offset] < 255) {
                    alpha = Alpha::blend;
                    break;
                }
            }
        }
        return image_alphas.emplace(image, alpha).first->second;
    }

    Binding pack(Binding primary, Binding secondary, const std::string& context,
                 const auto& pixel, bool& used_secondary) {
        used_secondary = secondary.has_image();
        if (primary.has_image() && secondary.has_image() && !primary.same_coordinates(secondary)) {
            losses.push_back(context + ": cannot combine images with different UV sets, transforms, or wrap modes");
            used_secondary = false;
            secondary = {};
        }
        const int a = primary.image, b = secondary.image;
        const auto first = a >= 0 ? std::optional{images().decode(image_at(a).bytes)} : std::nullopt;
        const auto second = b >= 0 && b != a ? std::optional{images().decode(image_at(b).bytes)} : std::nullopt;
        const auto* second_pixels = second ? &*second : (b >= 0 && a == b ? &*first : nullptr);
        const unsigned width = std::max(first ? first->width : 1, second_pixels ? second_pixels->width : 1);
        const unsigned height = std::max(first ? first->height : 1, second_pixels ? second_pixels->height : 1);
        Pixels output(width, height);
        constexpr std::array<double, 4> white{1, 1, 1, 1};
        for (unsigned y = 0; y < height; ++y) {
            for (unsigned x = 0; x < width; ++x) {
                output.put(x, y, pixel(first ? first->sample(x, y, width, height) : white,
                                       second_pixels ? second_pixels->sample(x, y, width, height) : white));
            }
        }
        auto result = primary.has_image() ? primary : secondary;
        result.image = add_image(images().encode(std::move(output)));
        return result;
    }

    Binding bump_to_normal(Binding bump, double strength) {
        auto height = images().decode(image_at(bump.image).bytes);
        Pixels normals(height.width, height.height);
        const auto adjacent = [](unsigned center, unsigned count, int delta, int wrap) {
            if (delta < 0) return center > 0 ? center - 1 : (wrap == 10497 ? count - 1 : 0);
            return center + 1 < count ? center + 1 : (wrap == 10497 ? 0 : count - 1);
        };
        const auto sample = [&](unsigned x, unsigned y) {
            return height.rgba[(static_cast<std::size_t>(y) * height.width + x) * 4] / 255.0;
        };
        for (unsigned y = 0; y < height.height; ++y) {
            for (unsigned x = 0; x < height.width; ++x) {
                const auto left = adjacent(x, height.width, -1, bump.wrap_s);
                const auto right = adjacent(x, height.width, 1, bump.wrap_s);
                const auto above = adjacent(y, height.height, -1, bump.wrap_t);
                const auto below = adjacent(y, height.height, 1, bump.wrap_t);
                const double nx = 0.5 * strength * (sample(left, y) - sample(right, y));
                const double ny = 0.5 * strength * (sample(x, above) - sample(x, below));
                const double z = 0.5 / std::hypot(nx, ny, 1.0);
                normals.put(x, y, {0.5 + nx * z, 0.5 + ny * z, 0.5 + z, 1.0});
            }
        }
        bump.image = add_image(images().encode(std::move(normals)));
        return bump;
    }

    Json info(const Binding& binding) {
        const auto wraps = std::pair{binding.wrap_s, binding.wrap_t};
        auto [sampler, new_sampler] = sampler_ids.emplace(wraps, static_cast<int>(asset.samplers.size()));
        if (new_sampler) {
            Json object = Json::object();
            object["magFilter"] = 9729; // LINEAR
            object["minFilter"] = 9987; // LINEAR_MIPMAP_LINEAR
            object["wrapS"] = binding.wrap_s;
            object["wrapT"] = binding.wrap_t;
            asset.samplers.push(std::move(object));
        }
        const auto texture_key = std::pair{binding.image, sampler->second};
        auto [texture, new_texture] = texture_ids.emplace(texture_key, static_cast<int>(asset.textures.size()));
        if (new_texture) {
            Json object = Json::object();
            object["source"] = export_image(binding.image);
            object["sampler"] = sampler->second;
            asset.textures.push(std::move(object));
        }
        Json result = Json::object();
        result["index"] = texture->second;
        if (binding.uv) result["texCoord"] = binding.uv;
        if (binding.transformed()) {
            Json transform = Json::object();
            if (binding.x != 0 || binding.y != 0) transform["offset"] = Json{binding.x, binding.y};
            if (binding.sx != 1 || binding.sy != 1) transform["scale"] = Json{binding.sx, binding.sy};
            if (binding.rotation != 0) transform["rotation"] = binding.rotation;
            result["extensions"]["KHR_texture_transform"] = std::move(transform);
            asset.extensions.insert("KHR_texture_transform");
        }
        return result;
    }

    void extension(Json& material, const std::string& name, Json value) {
        material["extensions"][name] = std::move(value);
        asset.extensions.insert(name);
    }

    int add(const ufbx_material& material, const ufbx_mesh* mesh);
};

int Materials::State::add(const ufbx_material& material, const ufbx_mesh* mesh) {
    std::vector<std::string> layout;
    if (mesh && mesh->vertex_uv.exists) {
        layout.reserve(mesh->uv_sets.count + 1);
        layout.emplace_back();
        for (const auto& uv : mesh->uv_sets) {
            layout.push_back(uv.vertex_uv.exists ? fbx_text(uv.name) : std::string{});
        }
    }
    const auto key = std::pair{material.element_id, std::move(layout)};
    if (auto found = material_ids.find(key); found != material_ids.end()) return found->second;

    const auto name = fbx_text(material.name);
    const std::string context = "material '" + name + "'";
    const auto& maps = material.pbr;
    const auto& features = material.features;
    const bool legacy = material.shader_type == UFBX_SHADER_FBX_LAMBERT ||
                        material.shader_type == UFBX_SHADER_FBX_PHONG ||
                        material.shader_type == UFBX_SHADER_BLENDER_PHONG;
    const bool gltf_material = material.shader_type == UFBX_SHADER_GLTF_MATERIAL;
    const bool max_physical = !gltf_material && is_max_physical_material(material);
    std::set<const ufbx_texture*> handled;
    const auto bind_map = [&](const ufbx_material_map& map, const char* slot) {
        if (map.texture) handled.insert(map.texture);
        return bind(texture_of(map), mesh, context + " " + slot);
    };
    const auto use_extension = [&](ufbx_material_feature_info feature, const ufbx_material_map& map) {
        return feature.is_explicit ? feature.enabled : texture_of(map) || (map.has_value && map.value_real != 0);
    };

    Json result = Json::object();
    if (!name.empty()) result["name"] = name;
    Json pbr = Json::object();

    const auto& base_map = maps.base_color.texture || maps.base_color.has_value ? maps.base_color : material.fbx.diffuse_color;
    auto base = bind_map(base_map, "base color");
    auto base_factor = color_of(base_map, base.has_image() ? 1.0 : 0.8);
    // Physical Material maps replace their input's unmapped value. Base weight is a separate control.
    if (max_physical && base.has_image()) base_factor = {1.0, 1.0, 1.0, 1.0};
    const double base_weight = value_of(maps.base_factor, value_of(material.fbx.diffuse_factor, 1.0));
    for (unsigned i = 0; i < 3; ++i) base_factor[i] = unit(base_factor[i] * base_weight);

    const auto& legacy_transparency = material.fbx.transparency_factor;
    const auto& legacy_transparent_color = material.fbx.transparency_color;
    const bool separate_legacy_opacity = legacy && !texture_of(maps.opacity);
    Binding opacity = separate_legacy_opacity && texture_of(legacy_transparent_color) ?
        bind_map(legacy_transparent_color, "transparency color") :
        bind_map(separate_legacy_opacity ? legacy_transparency : maps.opacity, "opacity");
    const double legacy_opacity = 1.0 - unit(value_of(legacy_transparency, 0.0));
    const double opacity_factor = max_physical && opacity.has_image() ? 1.0 :
        value_of(maps.opacity, legacy ? legacy_opacity : 1.0);
    base_factor[3] = unit(base_factor[3] * opacity_factor);
    const auto transmission_color = color_of(maps.transmission_color, 1.0);
    const double transmission_weight = unit(value_of(maps.transmission_factor, 0.0));
    // A unit-index decal uses the same texture for cutout and transmission without refraction or volume.
    const bool opacity_decal = max_physical && opacity.has_image() && transmission_weight > 0.0 &&
        texture_of(maps.opacity) == texture_of(maps.transmission_factor) &&
        value_of(maps.specular_ior, 1.5) == 1.0 && value_of(maps.transmission_depth, 0.0) == 0.0 &&
        !texture_of(maps.transmission_color) && transmission_color[0] == 1.0 &&
        transmission_color[1] == 1.0 && transmission_color[2] == 1.0;
    if (opacity_decal) base_factor[3] *= 1.0 - transmission_weight;
    if (opacity.has_image() && !(gltf_material && base.has_image() &&
        base.image == opacity.image && base.same_coordinates(opacity))) {
        bool used_opacity = false;
        base = pack(base, opacity, context + " base color and opacity", [separate_legacy_opacity, gltf_material](auto color, auto alpha) {
            const double opacity_sample = gltf_material ? alpha[3] : alpha[0];
            color[3] *= separate_legacy_opacity ? 1.0 - opacity_sample : opacity_sample;
            return color;
        }, used_opacity);
    }
    if (base.has_image()) pbr["baseColorTexture"] = info(base);
    pbr["baseColorFactor"] = Json{base_factor[0], base_factor[1], base_factor[2], base_factor[3]};

    const auto* cutoff_prop = ufbx_find_prop(&material.props, "main|AlphaCutoff");
    if (!cutoff_prop) cutoff_prop = ufbx_find_prop(&material.props, "AlphaCutoff");
    auto alpha_mode = fbx_text(ufbx_find_string(&material.props, "main|AlphaMode", {}));
    if (alpha_mode.empty()) alpha_mode = fbx_text(ufbx_find_string(&material.props, "AlphaMode", {}));
    std::transform(alpha_mode.begin(), alpha_mode.end(), alpha_mode.begin(), [](char c) {
        return c >= 'a' && c <= 'z' ? static_cast<char>(c - 'a' + 'A') : c;
    });
    const bool alpha_opaque = alpha_mode == "OPAQUE";
    Alpha alpha = Alpha::opaque;
    if (alpha_mode == "MASK" || (cutoff_prop && !alpha_opaque && alpha_mode != "BLEND")) {
        alpha = Alpha::mask;
    } else if (alpha_mode == "BLEND" || (!alpha_opaque && base_factor[3] < 1)) {
        alpha = Alpha::blend;
    } else if (!alpha_opaque && base.has_image()) {
        alpha = image_alpha(base.image);
    }
    if (alpha == Alpha::mask) {
        result["alphaMode"] = "MASK";
        if (cutoff_prop) result["alphaCutoff"] = unit(cutoff_prop->value_real);
    } else if (alpha == Alpha::blend) {
        result["alphaMode"] = "BLEND";
    }

    const bool gloss_input = texture_of(maps.glossiness) ||
                            (!texture_of(maps.roughness) && maps.glossiness.has_value);
    const bool invert_roughness = gloss_input || (max_physical &&
        ufbx_find_int(&material.props, "3dsMax|Parameters|roughness_inv", 0) != 0);
    const auto& rough_map = gloss_input ? maps.glossiness : maps.roughness;
    auto rough = bind_map(rough_map, "roughness");
    auto metal = bind_map(maps.metalness, "metalness");
    const bool packed_gltf = gltf_material && !invert_roughness && rough.has_image() && metal.has_image() &&
                             rough.image == metal.image && rough.same_coordinates(metal);
    const double roughness_value = unit(value_of(rough_map, 1.0));
    const double sampled_roughness_factor = max_physical && rough.has_image() ? 1.0 : roughness_value;
    const double rough_factor = invert_roughness ? (rough.has_image() ? 1.0 : 1.0 - roughness_value)
                                                : sampled_roughness_factor;
    if (packed_gltf) {
        pbr["metallicRoughnessTexture"] = info(rough);
    } else if (rough.has_image() || metal.has_image()) {
        bool used_metal = false;
        auto packed = pack(rough, metal, context + " metallic-roughness", [=](auto r, auto m) {
            const auto rough_channel = r[gltf_material ? 1 : 0];
            const auto metal_channel = m[gltf_material ? 2 : 0];
            return std::array{1.0, invert_roughness && rough.has_image() ? 1.0 - rough_channel * sampled_roughness_factor : rough_channel,
                              metal_channel, 1.0};
        }, used_metal);
        if (!used_metal) metal = {};
        pbr["metallicRoughnessTexture"] = info(packed);
    }
    pbr["roughnessFactor"] = rough_factor;
    pbr["metallicFactor"] = max_physical && metal.has_image() ? 1.0 :
        unit(value_of(maps.metalness, metal.has_image() ? 1.0 : 0.0));
    result["pbrMetallicRoughness"] = std::move(pbr);

    const auto& normal_map = texture_of(maps.normal_map) ? maps.normal_map : material.fbx.normal_map;
    auto normal = bind_map(normal_map, "normal");
    // OSL's normal input is a vector. Its X component is not a normal-map strength.
    double normal_scale = normal_map.value_components == 1 ? value_of(normal_map, 1.0) : 1.0;
    if (max_physical && normal.has_image()) {
        const auto* amount = ufbx_find_prop(&material.props, "3dsMax|Parameters|bump_map_amt");
        if (amount && std::isfinite(amount->value_real)) normal_scale = amount->value_real;
    }
    if (!normal.has_image() && texture_of(material.fbx.bump)) {
        auto bump = bind_map(material.fbx.bump, "bump height");
        if (bump.has_image()) {
            losses.push_back(context + ": baked bump height into a tangent-space normal map");
            normal = bump_to_normal(bump, value_of(material.fbx.bump_factor, 1.0));
            normal_scale = 1.0;
        }
    }
    if (normal.has_image()) {
        auto texture = info(normal);
        if (normal_scale != 1.0) texture["scale"] = normal_scale;
        result["normalTexture"] = std::move(texture);
    }
    auto occlusion = bind_map(maps.ambient_occlusion, "ambient occlusion");
    if (occlusion.has_image()) {
        auto texture = info(occlusion);
        const double strength = unit(value_of(maps.ambient_occlusion, 1.0));
        if (strength != 1.0) texture["strength"] = strength;
        result["occlusionTexture"] = std::move(texture);
    }

    const auto& emissive_map = maps.emission_color.texture || maps.emission_color.has_value ?
        maps.emission_color : material.fbx.emission_color;
    auto emissive = bind_map(emissive_map, "emissive color");
    if (emissive.has_image()) result["emissiveTexture"] = info(emissive);
    auto emit_color = color_of(emissive_map, emissive.has_image() ? 1.0 : 0.0);
    const double emit_weight = value_of(maps.emission_factor, value_of(material.fbx.emission_factor, 1.0));
    for (unsigned i = 0; i < 3; ++i) emit_color[i] = std::max(0.0, emit_color[i] * emit_weight);
    const double emit_strength = std::max({1.0, emit_color[0], emit_color[1], emit_color[2]});
    if (emit_color[0] > 0 || emit_color[1] > 0 || emit_color[2] > 0 || emissive.has_image()) {
        result["emissiveFactor"] = Json{unit(emit_color[0] / emit_strength), unit(emit_color[1] / emit_strength),
                                        unit(emit_color[2] / emit_strength)};
    }
    if (emit_strength > 1.0 && std::isfinite(emit_strength)) {
        auto data = Json::object();
        data["emissiveStrength"] = emit_strength;
        extension(result, "KHR_materials_emissive_strength", std::move(data));
    }
    if (features.double_sided.enabled) result["doubleSided"] = true;
    if (features.unlit.enabled) extension(result, "KHR_materials_unlit", Json::object());

    if (!legacy && !opacity_decal && use_extension(features.transmission, maps.transmission_factor)) {
        auto data = Json::object();
        const auto transmission = bind_map(maps.transmission_factor, "transmission");
        if (transmission.has_image()) data["transmissionTexture"] = info(transmission);
        data["transmissionFactor"] = unit(value_of(maps.transmission_factor, transmission.has_image() ? 1.0 : 0.0));
        extension(result, "KHR_materials_transmission", std::move(data));

        const double distance = value_of(maps.transmission_depth, 0.0);
        if (distance > 0 && !features.thin_walled.enabled) {
            auto volume = Json::object();
            volume["thicknessFactor"] = distance;
            volume["attenuationDistance"] = distance;
            volume["attenuationColor"] = Json{unit(transmission_color[0]), unit(transmission_color[1]), unit(transmission_color[2])};
            extension(result, "KHR_materials_volume", std::move(volume));
            losses.push_back(context + ": used FBX transmission depth to approximate glTF volume thickness");
        } else if (transmission_color[0] != 1 || transmission_color[1] != 1 || transmission_color[2] != 1) {
            losses.push_back(context + ": thin-surface transmission color has no direct glTF mapping");
        }
    }
    if (!legacy && use_extension(features.ior, maps.specular_ior)) {
        const double ior = value_of(maps.specular_ior, 1.5);
        if (ior >= 1 && ior != 1.5) {
            auto data = Json::object();
            data["ior"] = ior;
            extension(result, "KHR_materials_ior", std::move(data));
        }
    }
    int tangent_set = normal.has_image() ? normal.uv : -1;
    if (use_extension(features.coat, maps.coat_factor)) {
        auto data = Json::object();
        const auto coat = bind_map(maps.coat_factor, "clearcoat");
        if (coat.has_image()) data["clearcoatTexture"] = info(coat);
        data["clearcoatFactor"] = unit(value_of(maps.coat_factor, coat.has_image() ? 1.0 : 0.0));
        const bool gloss = maps.coat_glossiness.has_value || texture_of(maps.coat_glossiness);
        auto coat_rough = bind_map(gloss ? maps.coat_glossiness : maps.coat_roughness, "clearcoat roughness");
        const double factor = unit(value_of(gloss ? maps.coat_glossiness : maps.coat_roughness, coat_rough.has_image() ? 1.0 : 0.0));
        if (coat_rough.has_image() && (!gltf_material || gloss)) {
            bool unused = false;
            coat_rough = pack(coat_rough, {}, context + " clearcoat roughness", [=](auto pixel, auto) {
                return std::array{1.0, gloss ? 1.0 - pixel[0] * factor : pixel[0], 1.0, 1.0};
            }, unused);
        }
        if (coat_rough.has_image()) data["clearcoatRoughnessTexture"] = info(coat_rough);
        data["clearcoatRoughnessFactor"] = gloss ? (coat_rough.has_image() ? 1.0 : 1.0 - factor) : factor;
        const auto coat_normal = bind_map(maps.coat_normal, "clearcoat normal");
        if (coat_normal.has_image()) {
            data["clearcoatNormalTexture"] = info(coat_normal);
            if (tangent_set < 0) tangent_set = coat_normal.uv;
            else if (tangent_set != coat_normal.uv) losses.push_back(context + ": base and clearcoat normals use different tangent UV sets");
        }
        extension(result, "KHR_materials_clearcoat", std::move(data));
    }
    if (features.sheen.is_explicit ? features.sheen.enabled : maps.sheen_color.has_value || texture_of(maps.sheen_color)) {
        auto data = Json::object();
        const auto sheen = bind_map(maps.sheen_color, "sheen color");
        if (sheen.has_image()) data["sheenColorTexture"] = info(sheen);
        const auto color = color_of(maps.sheen_color, sheen.has_image() ? 1.0 : 0.0);
        const auto weight = value_of(maps.sheen_factor, 1.0);
        data["sheenColorFactor"] = Json{unit(color[0] * weight), unit(color[1] * weight), unit(color[2] * weight)};
        auto roughness = bind_map(maps.sheen_roughness, "sheen roughness");
        if (roughness.has_image() && !gltf_material) {
            bool unused = false;
            roughness = pack(roughness, {}, context + " sheen roughness", [](auto pixel, auto) {
                return std::array{1.0, 1.0, 1.0, pixel[0]};
            }, unused);
        }
        if (roughness.has_image()) data["sheenRoughnessTexture"] = info(roughness);
        data["sheenRoughnessFactor"] = unit(value_of(maps.sheen_roughness, roughness.has_image() ? 1.0 : 0.0));
        extension(result, "KHR_materials_sheen", std::move(data));
    }
    if (use_extension(features.specular, maps.specular_factor) ||
        (!features.specular.is_explicit && (maps.specular_color.has_value || texture_of(maps.specular_color)))) {
        auto data = Json::object();
        auto specular = bind_map(maps.specular_factor, "specular factor");
        if (specular.has_image() && !gltf_material) {
            bool unused = false;
            specular = pack(specular, {}, context + " specular factor", [](auto pixel, auto) {
                return std::array{1.0, 1.0, 1.0, pixel[0]};
            }, unused);
        }
        if (specular.has_image()) data["specularTexture"] = info(specular);
        data["specularFactor"] = unit(value_of(maps.specular_factor, 1.0));
        const auto specular_color = bind_map(maps.specular_color, "specular color");
        if (specular_color.has_image()) data["specularColorTexture"] = info(specular_color);
        const auto color = color_of(maps.specular_color, 1.0);
        data["specularColorFactor"] = Json{unit(color[0]), unit(color[1]), unit(color[2])};
        extension(result, "KHR_materials_specular", std::move(data));
    }

    for (const auto& attachment : material.textures) {
        if (!handled.contains(attachment.texture)) {
            bool explicitly_disabled = false;
            for (const auto& map : maps.maps) {
                if (map.texture == attachment.texture && (!map.texture_enabled || map.feature_disabled)) {
                    explicitly_disabled = true;
                    break;
                }
            }
            if (!explicitly_disabled) losses.push_back(context + ": unmapped texture property '" + fbx_text(attachment.material_prop) + "'");
        }
    }
    if (material.shader_type == UFBX_SHADER_UNKNOWN && material.shader) {
        losses.push_back(context + ": custom shader parameters require baking in the source application");
    }
    const std::pair<const ufbx_material_map*, const char*> unsupported_parameters[] = {
        {&maps.subsurface_factor, "subsurface scattering"},
        {&maps.displacement_map, "displacement"},
        {&maps.specular_anisotropy, "shader-specific specular anisotropy"},
        {&maps.coat_anisotropy, "clearcoat anisotropy"},
        {&maps.thin_film_factor, "shader-specific thin film"},
        {&maps.transmission_dispersion, "shader-specific dispersion"},
    };
    for (const auto& [parameter, feature] : unsupported_parameters) {
        if (value_of(*parameter, 0.0) != 0) {
            losses.push_back(context + ": " + feature + " requires baking in the source application");
        }
    }

    const auto id = static_cast<int>(asset.materials.size());
    asset.materials.push(std::move(result));
    alphas.push_back(alpha);
    normal_uvs.push_back(tangent_set);
    material_ids.emplace(key, id);
    material_variants[material.element_id].push_back(id);
    return id;
}

Materials::Materials(Asset& asset, const Options& options, const fs::path& source, std::vector<std::string>& losses)
    : state_(std::make_unique<State>(asset, options, source, losses)) {}

Materials::~Materials() = default;

int Materials::add(const ufbx_material* material, const ufbx_mesh* mesh) {
    return material ? state_->add(*material, mesh) : -1;
}

bool Materials::is_blended(int material) const {
    return material >= 0 && state_->alphas.at(static_cast<std::size_t>(material)) == Alpha::blend;
}

int Materials::tangent_uv(int material) const {
    return material >= 0 ? state_->normal_uvs.at(static_cast<std::size_t>(material)) : -1;
}

const std::vector<int>& Materials::variants(std::uint32_t source_material) const {
    static const std::vector<int> empty;
    const auto found = state_->material_variants.find(source_material);
    return found != state_->material_variants.end() ? found->second : empty;
}

} // namespace egp
