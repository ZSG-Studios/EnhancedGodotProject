#include "converter.hpp"
#include "worker_pool.hpp"

#include <algorithm>
#include <charconv>
#include <fstream>
#include <iostream>
#include <map>
#include <stdexcept>
#include <system_error>

#include <windows.h>
#include <psapi.h>

namespace egp {
namespace {

struct Request {
    fs::path input;
    Options options;
    bool help = false;
    bool version = false;
};

bool equal_windows(std::wstring_view a, std::wstring_view b) {
    return CompareStringOrdinal(a.data(), static_cast<int>(a.size()), b.data(), static_cast<int>(b.size()), TRUE) == CSTR_EQUAL;
}

struct PathOrder {
    bool operator()(const fs::path& a, const fs::path& b) const {
        const auto& lhs = a.native();
        const auto& rhs = b.native();
        return CompareStringOrdinal(lhs.c_str(), -1, rhs.c_str(), -1, TRUE) == CSTR_LESS_THAN;
    }
};

std::wstring_view argument(int argc, wchar_t** argv, int& index) {
    if (++index >= argc) throw std::runtime_error("Option requires a value");
    return argv[index];
}

unsigned thread_count(std::wstring_view number) {
    const auto text = utf8(fs::path(number));
    unsigned count = 0;
    const auto result = std::from_chars(text.data(), text.data() + text.size(), count);
    if (result.ec != std::errc{} || result.ptr != text.data() + text.size() || count == 0 || count > 256) {
        throw std::runtime_error("--jobs requires an integer from 1 to 256");
    }
    return count;
}

Request parse(int argc, wchar_t** argv) {
    Request request;
    auto& options = request.options;
    bool end_options = false;
    for (int i = 1; i < argc; ++i) {
        const std::wstring_view arg = argv[i];
        if (!end_options && arg == L"--") end_options = true;
        else if (end_options || !arg.starts_with(L"-")) {
            if (!request.input.empty()) throw std::runtime_error("Supply one FBX file or directory");
            request.input = arg;
        } else if (arg == L"--help" || arg == L"-h") request.help = true;
        else if (arg == L"--version") request.version = true;
        else if (arg == L"--out") options.output = argument(argc, argv, i);
        else if (arg == L"--report") options.report = argument(argc, argv, i);
        else if (arg == L"--texture-root") options.texture_roots.emplace_back(argument(argc, argv, i));
        else if (arg == L"--jobs") options.jobs = thread_count(argument(argc, argv, i));
        else if (arg == L"--recursive") options.recursive = true;
        else if (arg == L"--strict") options.strict = true;
        else if (arg == L"--allow-missing-textures") options.allow_missing_textures = true;
        else if (arg == L"--format") {
            const auto value = argument(argc, argv, i);
            if (value == L"glb") options.format = Format::glb;
            else if (value == L"gltf") options.format = Format::gltf;
            else if (value == L"both") options.format = Format::both;
            else throw std::runtime_error("--format requires glb, gltf, or both");
        } else if (arg == L"--compression") {
            const auto value = argument(argc, argv, i);
            if (value == L"meshopt") options.meshopt = true;
            else if (value == L"compatible") options.meshopt = false;
            else throw std::runtime_error("--compression requires compatible or meshopt");
        } else if (arg == L"--writer") {
            const auto value = argument(argc, argv, i);
            if (value == L"rapidjson") options.writer = Writer::rapidjson;
            else if (value == L"yyjson") options.writer = Writer::yyjson;
            else throw std::runtime_error("--writer requires rapidjson or yyjson");
        } else {
            throw std::runtime_error("Unknown option: " + utf8(fs::path(arg)));
        }
    }
    return request;
}

void usage() {
    std::cout <<
        "Usage: egp-fbx2gltf <file.fbx | directory> [options]\n"
        "  --out DIR                       Output root (default: ./converted)\n"
        "  --format glb|gltf|both           Output format (default: glb)\n"
        "  --compression compatible|meshopt  Geometry output (default: compatible)\n"
        "  --jobs N                        Total conversion threads (default: automatic)\n"
        "  --recursive                     Search input subdirectories\n"
        "  --texture-root DIR              Add a texture lookup root (repeatable)\n"
        "  --allow-missing-textures        Use material factors for missing images\n"
        "  --strict                        Treat fidelity loss as a file failure\n"
        "  --report FILE                   Write a JSON report to a new file\n"
        "  --writer rapidjson|yyjson        Select JSON writer (default: yyjson)\n"
        "  --version                       Print version\n";
}

std::vector<Job> discover(const fs::path& input, const Options& options) {
    std::vector<Job> jobs;
    if (fs::is_regular_file(input) && equal_windows(input.extension().native(), L".fbx")) {
        jobs.push_back({input, options.output / input.stem(), input.stem()});
    } else if (fs::is_directory(input)) {
        auto add = [&](const fs::directory_entry& entry) {
            if (!equal_windows(entry.path().extension().native(), L".fbx") || !entry.is_regular_file()) return;
            const auto relative = entry.path().lexically_relative(input);
            const auto stem = relative.stem();
            jobs.push_back({entry.path(), options.output / relative.parent_path() / stem, stem});
        };
        if (options.recursive) {
            for (const auto& entry : fs::recursive_directory_iterator(input)) add(entry);
        } else {
            for (const auto& entry : fs::directory_iterator(input)) add(entry);
        }
    } else {
        throw std::runtime_error("Input must be an FBX file or directory: " + utf8(input));
    }
    if (jobs.empty()) throw std::runtime_error("No FBX files found");
    std::sort(jobs.begin(), jobs.end(), [](const Job& a, const Job& b) { return a.input.native() < b.input.native(); });
    return jobs;
}

void collisions(const std::vector<Job>& jobs, std::vector<Result>& results) {
    std::map<fs::path, std::size_t, PathOrder> destinations;
    auto flag = [&](std::size_t first, std::size_t second) {
        results[first].error = "Output path collision with " + utf8(jobs[second].input);
        results[second].error = "Output path collision with " + utf8(jobs[first].input);
    };
    for (std::size_t i = 0; i < jobs.size(); ++i) {
        auto [entry, inserted] = destinations.try_emplace(jobs[i].destination, i);
        if (!inserted) flag(i, entry->second);
    }
    for (const auto& [destination, index] : destinations) {
        for (auto parent = destination.parent_path(); parent != parent.root_path(); parent = parent.parent_path()) {
            if (auto found = destinations.find(parent); found != destinations.end()) flag(index, found->second);
        }
    }
}

std::uint64_t peak_memory() {
    PROCESS_MEMORY_COUNTERS counters{};
    if (!GetProcessMemoryInfo(GetCurrentProcess(), &counters, sizeof(counters))) return 0;
    return counters.PeakWorkingSetSize;
}

void report(const Options& options, const std::vector<Job>& jobs, const std::vector<Result>& results, double wall_ms) {
    if (options.report.empty()) return;
    Json root = Json::object();
    root["version"] = EGP_CONVERTER_VERSION;
    root["writer"] = options.writer == Writer::rapidjson ? "rapidjson" : "yyjson";
    root["jobs"] = options.jobs;
    root["peakWorkingSetBytes"] = peak_memory();
    root["wallTimeMs"] = wall_ms;
    root["files"] = Json::array();
    for (std::size_t i = 0; i < jobs.size(); ++i) {
        const auto& result = results[i];
        Json item = Json::object();
        item["input"] = utf8(jobs[i].input);
        item["output"] = utf8(jobs[i].destination);
        if (!result.error.empty()) item["error"] = result.error;
        item["warnings"] = Json::array();
        for (const auto& warning : result.losses) item["warnings"].push(warning);
        item["geometryBytes"] = result.geometry_bytes;
        item["textureBytes"] = result.texture_bytes;
        item["outputBytes"] = result.output_bytes;
        auto& times = item["timingsMs"];
        times["parse"] = result.parse_ms;
        times["materials"] = result.material_ms;
        times["geometry"] = result.geometry_ms;
        times["animation"] = result.animation_ms;
        times["write"] = result.write_ms;
        times["total"] = result.total_ms;
        root["files"].push(std::move(item));
    }
    const auto contents = to_json(root, options.writer) + '\n';
    fs::create_directories(options.report.parent_path());
    HANDLE output = CreateFileW(options.report.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (output == INVALID_HANDLE_VALUE) throw std::system_error(static_cast<int>(GetLastError()), std::system_category(), "Create report");
    std::size_t size = 0;
    DWORD error = ERROR_SUCCESS;
    while (size < contents.size()) {
        const auto chunk = static_cast<DWORD>(std::min<std::size_t>(contents.size() - size, 64 * 1024));
        DWORD written = 0;
        if (!WriteFile(output, contents.data() + size, chunk, &written, nullptr)) {
            error = GetLastError();
            break;
        }
        if (!written) {
            error = ERROR_WRITE_FAULT;
            break;
        }
        size += written;
    }
    CloseHandle(output);
    if (error != ERROR_SUCCESS) {
        DeleteFileW(options.report.c_str());
        throw std::system_error(static_cast<int>(error), std::system_category(), "Write report");
    }
}

} // namespace

int run(int argc, wchar_t** argv) {
    auto request = parse(argc, argv);
    if (request.help) {
        usage();
        return 0;
    }
    if (request.version) {
        std::cout << "egp-fbx2gltf " EGP_CONVERTER_VERSION "\n";
        return 0;
    }
    if (request.input.empty()) {
        usage();
        return 2;
    }
    auto& options = request.options;
    if (options.output.empty()) options.output = "converted";
    options.output = fs::weakly_canonical(fs::absolute(options.output));
    if (!options.report.empty()) options.report = fs::absolute(options.report).lexically_normal();
    if (!options.report.empty() && fs::exists(options.report)) throw std::runtime_error("Report already exists");
    for (auto& path : options.texture_roots) {
        path = fs::absolute(path).lexically_normal();
        if (!fs::is_directory(path)) throw std::runtime_error("Texture root is not a directory: " + utf8(path));
    }

    const auto input = fs::absolute(request.input).lexically_normal();
    const auto jobs = discover(input, options);
    std::vector<Result> results(jobs.size());
    collisions(jobs, results);

    if (!options.jobs) options.jobs = std::clamp(std::thread::hardware_concurrency(), 1u, 256u);
    const auto started = std::chrono::steady_clock::now();
    WorkerPool pool(options.jobs);
    pool.parallel(jobs.size(), [&](std::size_t i) {
        if (results[i].error.empty()) results[i] = convert(jobs[i], options, pool);
    }, false);
    const auto wall_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - started).count();

    std::size_t failed = 0;
    for (std::size_t i = 0; i < jobs.size(); ++i) {
        const auto& result = results[i];
        const auto path = utf8(jobs[i].input);
        for (const auto& warning : result.losses) std::cerr << path << ": warning: " << warning << '\n';
        if (result.error.empty()) {
            std::cout << path << " -> " << utf8(jobs[i].destination) << " (" << result.total_ms << " ms)\n";
        } else {
            ++failed;
            std::cerr << path << ": error: " << result.error << '\n';
        }
    }
    std::cout << "Converted " << jobs.size() - failed << '/' << jobs.size() << " file(s) in " << wall_ms << " ms\n";
    report(options, jobs, results, wall_ms);
    return failed ? 1 : 0;
}

} // namespace egp

int wmain(int argc, wchar_t** argv) {
    SetConsoleOutputCP(CP_UTF8);
    try {
        return egp::run(argc, argv);
    } catch (const std::exception& error) {
        std::cerr << "egp-fbx2gltf: error: " << error.what() << '\n';
        return 2;
    }
}
