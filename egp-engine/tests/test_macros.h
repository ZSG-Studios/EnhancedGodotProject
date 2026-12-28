/**************************************************************************/
/*  test_macros.h                                                         */
/**************************************************************************/
/*                         This file is part of:                          */
/*                             GODOT ENGINE                               */
/*                        https://godotengine.org                         */
/**************************************************************************/
/* Copyright (c) 2014-present Godot Engine contributors (see AUTHORS.md). */
/* Copyright (c) 2007-2014 Juan Linietsky, Ariel Manzur.                  */
/*                                                                        */
/* Permission is hereby granted, free of charge, to any person obtaining  */
/* a copy of this software and associated documentation files (the        */
/* "Software"), to deal in the Software without restriction, including    */
/* without limitation the rights to use, copy, modify, merge, publish,    */
/* distribute, sublicense, and/or sell copies of the Software, and to     */
/* permit persons to whom the Software is furnished to do so, subject to  */
/* the following conditions:                                              */
/*                                                                        */
/* The above copyright notice and this permission notice shall be         */
/* included in all copies or substantial portions of the Software.        */
/*                                                                        */
/* THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,        */
/* EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF     */
/* MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. */
/* IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY   */
/* CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT,   */
/* TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE      */
/* SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.                 */
/**************************************************************************/

#pragma once

#include "core/core_globals.h" // IWYU pragma: keep. Used in macro.
#include "core/variant/variant.h"

#include <type_traits>

#if defined(_MSC_VER) && !defined(DOCTEST_THREAD_LOCAL)
// NOTE: We must disable the THREAD_LOCAL entirely in doctest to prevent crashes on debugging.
//  Since we link with /MT, thread_local is always expired when the header is used, so the
//  debugger crashes the engine and it causes weird errors.
// See: https://github.com/onqtam/doctest/issues/401
#define DOCTEST_THREAD_LOCAL
#endif

// EGP: the engine builds without C++ exceptions, so doctest runs with all asserts but cannot throw. A failed REQUIRE is
// recorded as a failure and the test then CONTINUES with the next statement: REQUIRE never stops a test here. Before
// code that dereferences or otherwise depends on a checked condition, use REQUIRE_OR_RETURN or REQUIRE_OR_RETURN_VALUE
// (below), which record the same REQUIRE-level failure and then return from the enclosing function.
#if !__cpp_exceptions && !__EXCEPTIONS && !defined(DOCTEST_CONFIG_NO_EXCEPTIONS_BUT_WITH_ALL_ASSERTS)
#define DOCTEST_CONFIG_NO_EXCEPTIONS_BUT_WITH_ALL_ASSERTS
#endif

// See documentation for doctest at:
// https://github.com/onqtam/doctest/blob/master/doc/markdown/readme.md#reference
#include <thirdparty/doctest/doctest.h>

// Forces a test file to be linked.
#define TEST_FORCE_LINK(m_name) \
	namespace ForceLink { \
	void force_link_##m_name() {} \
	}

// The test is skipped with this, run pending tests with `--test --no-skip`.
#define TEST_CASE_PENDING(name) TEST_CASE(name *doctest::skip())

// The test case is marked as failed, but does not fail the entire test run.
#define TEST_CASE_MAY_FAIL(name) TEST_CASE(name *doctest::may_fail())

// doctest streams a message as `builder * message`, so the pieces "a", b, "c" would become the comma expression
// (builder * "a"), b, "c" and lose everything after the first piece. egp_test_message joins them into one String first.
template <typename... P>
String egp_test_message(const P &...p_pieces) {
	String message;
	((message += String(p_pieces)), ...);
	return message;
}

// EGP: REQUIRE_OR_RETURN(condition, message) evaluates the condition once and records it as a REQUIRE with the message
// (and the condition's text). If it failed, it returns from the enclosing function, so nothing after it runs.
// REQUIRE_OR_RETURN_VALUE(condition, message, value) does the same in a function that returns a value. In a test body
// the return ends this run of the test case; in a helper or lambda it returns from that helper or lambda only. Inside a
// SUBCASE it also skips the sibling subcases this run has not reached yet, as a throwing REQUIRE does in a build with
// exceptions. EGP_REQUIRE_OR_RETURN_IMPL takes the recording step as m_record(ok, condition_text, message) so the
// macro's own test can check its control flow without recording a real failure.
#define EGP_REQUIRE_OR_RETURN_IMPL(m_record, m_condition, m_message, m_return_statement) \
	do { \
		const bool egp_require_or_return_ok = static_cast<bool>(m_condition); \
		m_record(egp_require_or_return_ok, #m_condition, m_message); \
		if (!egp_require_or_return_ok) { \
			m_return_statement; \
		} \
	} while (false)

#define EGP_REQUIRE_OR_RETURN_RECORD(m_ok, m_condition_text, m_message) \
	do { \
		INFO("Condition: " m_condition_text); \
		/* Parenthesised: doctest streams the message as `builder * message`, so "text" + string would bind wrongly. */ \
		REQUIRE_MESSAGE(m_ok, (m_message)); \
	} while (false)

#define REQUIRE_OR_RETURN(m_condition, m_message) \
	EGP_REQUIRE_OR_RETURN_IMPL(EGP_REQUIRE_OR_RETURN_RECORD, m_condition, m_message, return)

// The value and the message of the _VALUE macros below are in different orders. A string as the value means they were
// swapped: it would convert to a bool return of true, so it is a compile error.
#define EGP_STATIC_ASSERT_RETURN_VALUE_IS_NOT_A_STRING(m_value) \
	static_assert(!std::is_same_v<std::decay_t<decltype(m_value)>, const char *>, \
			"The return value is a string: the message and the value are swapped.")

#define REQUIRE_OR_RETURN_VALUE(m_condition, m_message, m_value) \
	do { \
		EGP_STATIC_ASSERT_RETURN_VALUE_IS_NOT_A_STRING(m_value); \
		EGP_REQUIRE_OR_RETURN_IMPL(EGP_REQUIRE_OR_RETURN_RECORD, m_condition, m_message, return m_value); \
	} while (false)

// Provide aliases to conform with Godot naming conventions (see error macros).
#define TEST_COND(cond, ...) DOCTEST_CHECK_FALSE_MESSAGE(cond, egp_test_message(__VA_ARGS__))
// EGP: TEST_FAIL and TEST_FAIL_COND were a FAIL and a REQUIRE_FALSE, which do not stop a test in this build (see
// above). TEST_FAIL_COND_OR_RETURN(condition, message...) records the same failure when condition is true, then
// returns from the enclosing function; TEST_FAIL_COND_OR_RETURN_VALUE(condition, value, message...) returns value. The
// message is only built for a failure, so it must not use what the condition rejects (a null pointer, for example).
// EGP_TEST_FAIL_COND_IMPL takes the recording step as m_record(failed, condition_text, message...), as
// EGP_REQUIRE_OR_RETURN_IMPL does, for the macro's own test.
#define EGP_TEST_FAIL_COND_IMPL(m_record, m_condition, m_return_statement, ...) \
	do { \
		const bool egp_test_fail_cond = static_cast<bool>(m_condition); \
		m_record(egp_test_fail_cond, #m_condition, __VA_ARGS__); \
		if (egp_test_fail_cond) { \
			m_return_statement; \
		} \
	} while (false)
#define EGP_TEST_FAIL_COND_RECORD(m_failed, m_condition_text, ...) \
	do { \
		INFO("Condition: " m_condition_text); \
		DOCTEST_REQUIRE_FALSE_MESSAGE(m_failed, egp_test_message(__VA_ARGS__)); \
	} while (false)
#define TEST_FAIL_COND_OR_RETURN(m_condition, ...) \
	EGP_TEST_FAIL_COND_IMPL(EGP_TEST_FAIL_COND_RECORD, m_condition, return, __VA_ARGS__)
#define TEST_FAIL_COND_OR_RETURN_VALUE(m_condition, m_value, ...) \
	do { \
		EGP_STATIC_ASSERT_RETURN_VALUE_IS_NOT_A_STRING(m_value); \
		EGP_TEST_FAIL_COND_IMPL(EGP_TEST_FAIL_COND_RECORD, m_condition, return m_value, __VA_ARGS__); \
	} while (false)
#define TEST_FAIL_COND_WARN(cond, ...) DOCTEST_WARN_FALSE_MESSAGE(cond, egp_test_message(__VA_ARGS__))

// Temporarily disable error prints to test failure paths.
// This allows to avoid polluting the test summary with error messages.
// The `print_error_enabled` boolean is defined in `core/core_globals.cpp` and
// works at global scope. It's used by various loggers in `should_log()` method,
// which are used by error macros which call into `OS::print_error`, effectively
// disabling any error messages to be printed from the engine side (not tests).
#define ERR_PRINT_OFF CoreGlobals::print_error_enabled = false;
#define ERR_PRINT_ON CoreGlobals::print_error_enabled = true;

// Puts error printing back as it was when the guard was made, when it goes out of scope. Declare it before an
// ERR_PRINT_OFF ... ERR_PRINT_ON block that holds a REQUIRE_OR_RETURN, so a return in between does not leave errors
// muted for the cases after this one.
class TestErrorPrintGuard {
	bool previous = CoreGlobals::print_error_enabled;

public:
	TestErrorPrintGuard() = default;
	~TestErrorPrintGuard() { CoreGlobals::print_error_enabled = previous; }

	TestErrorPrintGuard(const TestErrorPrintGuard &) = delete;
	TestErrorPrintGuard &operator=(const TestErrorPrintGuard &) = delete;
};

// Runs a cleanup function when it goes out of scope, so a test that returns early (REQUIRE_OR_RETURN) still removes
// the files, sockets or resources it made: TestScopeExit remove_file([&] { ... });
template <typename F>
class TestScopeExit {
	F function;

public:
	explicit TestScopeExit(F p_function) :
			function(p_function) {}
	~TestScopeExit() { function(); }

	TestScopeExit(const TestScopeExit &) = delete;
	TestScopeExit &operator=(const TestScopeExit &) = delete;
};

// Stringify all `Variant` compatible types for doctest output by default.
// https://github.com/onqtam/doctest/blob/master/doc/markdown/stringification.md

#define DOCTEST_STRINGIFY_VARIANT(m_type) \
	template <> \
	struct doctest::StringMaker<m_type> { \
		static doctest::String convert(const m_type &p_val) { \
			const Variant val = p_val; \
			return val.operator ::String().utf8().get_data(); \
		} \
	};

#define DOCTEST_STRINGIFY_VARIANT_POINTER(m_type) \
	template <> \
	struct doctest::StringMaker<m_type> { \
		static doctest::String convert(const m_type *p_val) { \
			const Variant val = p_val; \
			return val.operator ::String().utf8().get_data(); \
		} \
	};

DOCTEST_STRINGIFY_VARIANT(Variant);
DOCTEST_STRINGIFY_VARIANT(::String); // Disambiguate from `doctest::String`.

DOCTEST_STRINGIFY_VARIANT(Vector2);
DOCTEST_STRINGIFY_VARIANT(Vector2i);
DOCTEST_STRINGIFY_VARIANT(Rect2);
DOCTEST_STRINGIFY_VARIANT(Rect2i);
DOCTEST_STRINGIFY_VARIANT(Vector3);
DOCTEST_STRINGIFY_VARIANT(Vector3i);
DOCTEST_STRINGIFY_VARIANT(Vector4);
DOCTEST_STRINGIFY_VARIANT(Vector4i);
DOCTEST_STRINGIFY_VARIANT(Transform2D);
DOCTEST_STRINGIFY_VARIANT(Plane);
DOCTEST_STRINGIFY_VARIANT(Projection);
DOCTEST_STRINGIFY_VARIANT(Quaternion);
DOCTEST_STRINGIFY_VARIANT(AABB);
DOCTEST_STRINGIFY_VARIANT(Basis);
DOCTEST_STRINGIFY_VARIANT(Transform3D);

DOCTEST_STRINGIFY_VARIANT(::Color); // Disambiguate from `doctest::Color`.
DOCTEST_STRINGIFY_VARIANT(StringName);
DOCTEST_STRINGIFY_VARIANT(NodePath);
DOCTEST_STRINGIFY_VARIANT(RID);
DOCTEST_STRINGIFY_VARIANT_POINTER(Object);
DOCTEST_STRINGIFY_VARIANT(Callable);
DOCTEST_STRINGIFY_VARIANT(Signal);
DOCTEST_STRINGIFY_VARIANT(Dictionary);
DOCTEST_STRINGIFY_VARIANT(Array);

DOCTEST_STRINGIFY_VARIANT(PackedByteArray);
DOCTEST_STRINGIFY_VARIANT(PackedInt32Array);
DOCTEST_STRINGIFY_VARIANT(PackedInt64Array);
DOCTEST_STRINGIFY_VARIANT(PackedFloat32Array);
DOCTEST_STRINGIFY_VARIANT(PackedFloat64Array);
DOCTEST_STRINGIFY_VARIANT(PackedStringArray);
DOCTEST_STRINGIFY_VARIANT(PackedVector2Array);
DOCTEST_STRINGIFY_VARIANT(PackedVector3Array);
DOCTEST_STRINGIFY_VARIANT(PackedColorArray);
DOCTEST_STRINGIFY_VARIANT(PackedVector4Array);

// Register test commands to be launched from the command-line.
// For instance: REGISTER_TEST_COMMAND("gdscript-parser" &test_parser_func).
// Example usage: `godot --test gdscript-parser`.

using TestFunc = int (*)();
extern HashMap<String, TestFunc> *test_commands;
int register_test_command(String p_command, TestFunc p_function);

#define REGISTER_TEST_COMMAND(m_command, m_function) \
	DOCTEST_GLOBAL_NO_WARNINGS(DOCTEST_ANONYMOUS(GODOT_DOCTEST_ANON_VAR_), \
			register_test_command(m_command, m_function))

#define MULTICHECK_STRING_EQ(m_obj, m_func, m_param1, m_eq) \
	CHECK(m_obj.m_func(m_param1) == m_eq); \
	CHECK(m_obj.m_func(U##m_param1) == m_eq); \
	CHECK(m_obj.m_func(L##m_param1) == m_eq); \
	CHECK(m_obj.m_func(String(m_param1)) == m_eq);

#define MULTICHECK_STRING_INT_EQ(m_obj, m_func, m_param1, m_param2, m_eq) \
	CHECK(m_obj.m_func(m_param1, m_param2) == m_eq); \
	CHECK(m_obj.m_func(U##m_param1, m_param2) == m_eq); \
	CHECK(m_obj.m_func(L##m_param1, m_param2) == m_eq); \
	CHECK(m_obj.m_func(String(m_param1), m_param2) == m_eq);

#define MULTICHECK_STRING_INT_INT_EQ(m_obj, m_func, m_param1, m_param2, m_param3, m_eq) \
	CHECK(m_obj.m_func(m_param1, m_param2, m_param3) == m_eq); \
	CHECK(m_obj.m_func(U##m_param1, m_param2, m_param3) == m_eq); \
	CHECK(m_obj.m_func(L##m_param1, m_param2, m_param3) == m_eq); \
	CHECK(m_obj.m_func(String(m_param1), m_param2, m_param3) == m_eq);

#define MULTICHECK_STRING_STRING_EQ(m_obj, m_func, m_param1, m_param2, m_eq) \
	CHECK(m_obj.m_func(m_param1, m_param2) == m_eq); \
	CHECK(m_obj.m_func(U##m_param1, U##m_param2) == m_eq); \
	CHECK(m_obj.m_func(L##m_param1, L##m_param2) == m_eq); \
	CHECK(m_obj.m_func(String(m_param1), String(m_param2)) == m_eq);

#define MULTICHECK_GET_SLICE(m_obj, m_param1, m_slices) \
	for (int i = 0; i < m_obj.get_slice_count(m_param1); ++i) { \
		CHECK(m_obj.get_slice(m_param1, i) == m_slices[i]); \
	} \
	for (int i = 0; i < m_obj.get_slice_count(U##m_param1); ++i) { \
		CHECK(m_obj.get_slice(U##m_param1, i) == m_slices[i]); \
	} \
	for (int i = 0; i < m_obj.get_slice_count(L##m_param1); ++i) { \
		CHECK(m_obj.get_slice(L##m_param1, i) == m_slices[i]); \
	} \
	for (int i = 0; i < m_obj.get_slice_count(String(m_param1)); ++i) { \
		CHECK(m_obj.get_slice(String(m_param1), i) == m_slices[i]); \
	}

// The size check stops the enclosing function before m_slices, a C array of m_expected_size, is read past its end.
#define MULTICHECK_SPLIT(m_obj, m_func, m_param1, m_param2, m_param3, m_slices, m_expected_size) \
	do { \
		Vector<String> string_list; \
\
		string_list = m_obj.m_func(m_param1, m_param2, m_param3); \
		REQUIRE_OR_RETURN(string_list.size() == m_expected_size, vformat("The split returned %d slices.", string_list.size())); \
		for (int i = 0; i < string_list.size(); ++i) { \
			CHECK(string_list[i] == m_slices[i]); \
		} \
\
		string_list = m_obj.m_func(U##m_param1, m_param2, m_param3); \
		REQUIRE_OR_RETURN(string_list.size() == m_expected_size, vformat("The split returned %d slices.", string_list.size())); \
		for (int i = 0; i < string_list.size(); ++i) { \
			CHECK(string_list[i] == m_slices[i]); \
		} \
\
		string_list = m_obj.m_func(L##m_param1, m_param2, m_param3); \
		REQUIRE_OR_RETURN(string_list.size() == m_expected_size, vformat("The split returned %d slices.", string_list.size())); \
		for (int i = 0; i < string_list.size(); ++i) { \
			CHECK(string_list[i] == m_slices[i]); \
		} \
\
		string_list = m_obj.m_func(String(m_param1), m_param2, m_param3); \
		REQUIRE_OR_RETURN(string_list.size() == m_expected_size, vformat("The split returned %d slices.", string_list.size())); \
		for (int i = 0; i < string_list.size(); ++i) { \
			CHECK(string_list[i] == m_slices[i]); \
		} \
	} while (false)
