#include <cstdio>
#include <numeric>
#include <string>
#include <vector>

#include <glaze/bson.hpp>
#include <glaze/beve/lazy.hpp>
#include <glaze/cbor.hpp>
#include <glaze/csv.hpp>
#include <glaze/ext/jsonrpc.hpp>
#include <glaze/json/lazy.hpp>
#include <glaze/json/schema.hpp>
#include <glaze/jsonb.hpp>
#include <glaze/msgpack.hpp>
#include <glaze/stencil/stencil.hpp>
#include <glaze/toml.hpp>
#include <glaze/yaml.hpp>

struct Actor {
	int id;
	std::string name;
	bool operator==(const Actor &) const = default;
};

struct Columns {
	std::vector<int> id;
	std::vector<std::string> name;
	bool operator==(const Columns &) const = default;
};

template <auto Options, typename T>
bool round_trip(const T &source) {
	std::string data;
	T decoded{};
	return !glz::write<Options>(source, data) && !data.empty() &&
			!glz::read<Options>(decoded, data) && decoded == source;
}

int main() {
	int failures = 0;
	const auto check = [&](bool success, const char *name) {
		std::printf("%s %s\n", success ? "PASS" : "FAIL", name);
		failures += !success;
	};

	const Actor source{ 42, "Cartographer" };
	check(round_trip<glz::opts{ .format = glz::BSON }>(source), "BSON");
	check(round_trip<glz::opts{ .format = glz::CBOR }>(source), "CBOR");
	check(round_trip<glz::opts{ .format = glz::JSONB }>(source), "JSONB");
	check(round_trip<glz::opts{ .format = glz::MSGPACK }>(source), "MessagePack");
	check(round_trip<glz::opts{ .format = glz::TOML }>(source), "TOML");
	check(round_trip<glz::opts{ .format = glz::YAML }>(source), "YAML");
	check(round_trip<glz::opts{ .format = glz::CSV }>(Columns{ { 1, 2 }, { "Ore", "Snow" } }), "CSV columns");
	check(glz::stencil(std::string_view("{{name}} {{id}}"), source).value_or("") == "Cartographer 42", "Stencil");
	const auto schema = glz::write_json_schema<Actor>();
	check(schema && schema->find("\"properties\"") != std::string::npos &&
			schema->find("\"name\"") != std::string::npos, "JSON Schema");

	const auto json_view = glz::lazy_json(std::string_view(R"({"a":[1,{"tag":"ore"}]})"));
	check(json_view && (*json_view)["a"][1]["tag"].get<std::string>().value_or("") == "ore",
			"lazy JSON nested selection");
	std::vector<std::byte> binary;
	check(!glz::write_beve(source, binary), "lazy BEVE fixture encodes");
	const auto beve_view = glz::lazy_beve(binary);
	check(beve_view && (*beve_view)["id"].get<int>().value_or(0) == 42 &&
			(*beve_view)["name"].get<std::string>().value_or("") == "Cartographer", "lazy BEVE field selection");

	using Numbers = std::vector<int>;
	glz::rpc::server<glz::rpc::method<"sum", Numbers, int>> router;
	router.on<"sum">([](const Numbers &numbers) { return std::accumulate(numbers.begin(), numbers.end(), 0); });
	const auto response = router.call(R"({"jsonrpc":"2.0","method":"sum","params":[2,4],"id":1})");
	glz::generic_u64 reply;
	check(!glz::read_json(reply, response) && reply.contains("result") && reply["result"].get_if<uint64_t>() &&
			*reply["result"].get_if<uint64_t>() == 6, "JSON-RPC in-process dispatch");
	check(router.call(R"({"jsonrpc":"2.0","method":"sum","params":[2,4]})").empty(),
			"JSON-RPC notification has no response");
	return failures;
}
