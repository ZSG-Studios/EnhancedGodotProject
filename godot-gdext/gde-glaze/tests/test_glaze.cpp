// Exercises Glaze through glz::generic_u64, the same path src/variant_glaze.cpp uses.
#include <cassert>
#include <cstdio>
#include <string>

#include <glaze/json.hpp>

int main() {
	int failures = 0;
	const char *json = R"({"name":"glaze","count":42,"big":18446744073709551615,"negative":-7,"ratio":0.5,"ok":true,"nothing":null,"tags":["a","b"],"nested":{"x":[1,2,{"y":false}]}})";

	glz::generic_u64 tree;
	auto ec = glz::read_json(tree, json);
	if (ec) {
		std::printf("FAIL read: %s\n", glz::format_error(ec, json).c_str());
		failures++;
		return failures;
	}
	assert(tree.is_object());
	assert(tree["count"].get_if<uint64_t>() && *tree["count"].get_if<uint64_t>() == 42);
	assert(tree["big"].get_if<uint64_t>() && *tree["big"].get_if<uint64_t>() == 18446744073709551615ull);
	assert(tree["negative"].get_if<int64_t>() && *tree["negative"].get_if<int64_t>() == -7);
	assert(tree["ratio"].get_if<double>() && *tree["ratio"].get_if<double>() == 0.5);
	assert(tree["ok"].get<bool>() == true);
	assert(tree["nothing"].is_null());
	assert(tree["tags"].get_array().size() == 2);
	assert(tree["nested"]["x"][2]["y"].get<bool>() == false);

	// Minified round trip
	std::string out;
	ec = glz::write_json(tree, out);
	if (ec) {
		std::printf("FAIL write: %s\n", glz::format_error(ec, out).c_str());
		failures++;
	} else {
		glz::generic_u64 again;
		auto ec2 = glz::read_json(again, out);
		if (ec2) {
			std::printf("FAIL re-read: %s\n", glz::format_error(ec2, out).c_str());
			failures++;
		} else {
			std::string out2;
			glz::write_json(again, out2);
			if (out != out2) {
				std::printf("FAIL round trip mismatch\n  %s\n  %s\n", out.c_str(), out2.c_str());
				failures++;
			} else {
				std::printf("round trip ok: %s\n", out.c_str());
			}
		}
	}

	// Prettified output
	std::string pretty;
	constexpr glz::opts options{ .prettify = true };
	ec = glz::write<options>(tree, pretty);
	if (ec || pretty.find('\n') == std::string::npos) {
		std::printf("FAIL prettify\n");
		failures++;
	} else {
		std::printf("prettify ok (%zu bytes)\n", pretty.size());
	}

	// Compile-time struct reflection, the README example
	struct my_struct {
		int i = 287;
		double d = 3.14;
		std::string hello = "Hello World";
	};
	my_struct s;
	std::string sbuf;
	if (glz::write_json(s, sbuf)) {
		std::printf("FAIL struct write\n");
		failures++;
	} else {
		my_struct back;
		if (glz::read_json(back, sbuf) || back.i != 287 || back.hello != "Hello World") {
			std::printf("FAIL struct read: %s\n", sbuf.c_str());
			failures++;
		} else {
			std::printf("struct reflection ok: %s (reflect<my_struct>::size = %zu, keys[0] = %s)\n", sbuf.c_str(), glz::reflect<my_struct>::size, glz::reflect<my_struct>::keys[0].data());
		}
	}

	// Invalid input reports an error
	glz::generic_u64 bad;
	ec = glz::read_json(bad, std::string_view("{\"a\":}"));
	if (!ec) {
		std::printf("FAIL invalid input accepted\n");
		failures++;
	} else {
		std::printf("invalid input rejected: %s\n", glz::format_error(ec, std::string_view("{\"a\":}")).c_str());
	}

	std::printf("%s (%d failure%s)\n", failures ? "FAILED" : "PASSED", failures, failures == 1 ? "" : "s");
	return failures;
}
