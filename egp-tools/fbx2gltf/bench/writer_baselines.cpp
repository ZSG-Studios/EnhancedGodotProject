#define CGLTF_IMPLEMENTATION
#define CGLTF_WRITE_IMPLEMENTATION
#include <cgltf_write.h>
#include <fastgltf/core.hpp>

#include <algorithm>
#include <chrono>
#include <filesystem>
#include <iostream>
#include <memory>
#include <span>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

template<class Write>
void measure(std::string_view name, const Write& write) {
    using Clock = std::chrono::steady_clock;
    std::vector<double> times;
    std::size_t total = 0;
    for (int pass = 0; pass < 31; ++pass) {
        const auto start = Clock::now();
        const auto size = write();
        const auto microseconds = std::chrono::duration<double, std::micro>(Clock::now() - start).count();
        if (pass) times.push_back(microseconds);
        total += size;
    }
    std::sort(times.begin(), times.end());
    std::cout << name << ',' << times[times.size() / 2] << ',' << total / 31 << '\n';
}

} // namespace

int wmain(int argc, wchar_t** argv) {
    if (argc != 2) {
        std::cerr << "Usage: egp-fbx-writer-baselines <compatible.gltf>\n";
        return 2;
    }
    try {
        const std::filesystem::path input(argv[1]);
        auto bytes = fastgltf::GltfDataBuffer::FromPath(input);
        if (bytes.error() != fastgltf::Error::None) throw std::runtime_error("Could not load glTF file");
        cgltf_options config{};
        cgltf_data* parsed = nullptr;
        const auto raw = static_cast<std::span<std::byte>>(bytes.get());
        if (cgltf_parse(&config, raw.data(), raw.size(), &parsed) != cgltf_result_success) {
            throw std::runtime_error("cgltf could not parse input");
        }
        const std::unique_ptr<cgltf_data, decltype(&cgltf_free)> cgltf(parsed, cgltf_free);
        fastgltf::Parser parser(fastgltf::Extensions::KHR_texture_transform | fastgltf::Extensions::KHR_lights_punctual);
        auto model = parser.loadGltf(bytes.get(), input.parent_path());
        if (model.error() != fastgltf::Error::None) throw std::runtime_error("fastgltf could not parse input");
        std::cout << "writer,median_microseconds,json_bytes\n";
        measure("cgltf", [&] {
            const auto count = cgltf_write(&config, nullptr, 0, cgltf.get());
            std::string text(count, '\0');
            if (cgltf_write(&config, text.data(), count, cgltf.get()) != count) {
                throw std::runtime_error("cgltf serialization failed");
            }
            return count - 1;
        });
        fastgltf::Exporter exporter;
        measure("fastgltf", [&] {
            auto output = exporter.writeGltfJson(model.get());
            if (output.error() != fastgltf::Error::None) throw std::runtime_error("fastgltf serialization failed");
            return output->output.size();
        });
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
