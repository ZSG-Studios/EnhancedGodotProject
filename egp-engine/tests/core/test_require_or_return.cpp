/**************************************************************************/
/*  test_require_or_return.cpp                                            */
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

#include "tests/test_macros.h"

TEST_FORCE_LINK(test_require_or_return)

namespace TestRequireOrReturn {

// Counts what EGP_REQUIRE_OR_RETURN_IMPL records, in place of doctest's REQUIRE, so these cases check the macro's
// control flow without recording a real failure in the test report.
struct Recorder {
	int calls = 0;
	int failures = 0;
	String condition;
	String message;
};

static Recorder recorder;
static bool reached_after = false;

#define TEST_RECORD(m_ok, m_condition_text, m_message) \
	do { \
		recorder.calls++; \
		if (!(m_ok)) { \
			recorder.failures++; \
			recorder.condition = m_condition_text; \
			recorder.message = m_message; \
		} \
	} while (false)

static void reset() {
	recorder = Recorder();
	reached_after = false;
}

// The conditions depend on parameters, so none is a constant expression.
static void stop_on_failure(int p_sum) {
	EGP_REQUIRE_OR_RETURN_IMPL(TEST_RECORD, p_sum == 3, "The sum is wrong.", return);
	reached_after = true;
}

static int return_value_on_failure(int p_sum) {
	EGP_REQUIRE_OR_RETURN_IMPL(TEST_RECORD, p_sum == 3, "The sum is wrong.", return -1);
	reached_after = true;
	return 1;
}

static void continue_on_success(int &r_evaluations) {
	EGP_REQUIRE_OR_RETURN_IMPL(TEST_RECORD, ++r_evaluations == 1, "Evaluated once.", return);
	reached_after = true;
}

static void stop_inside_subcase(bool p_ok, bool &r_after_in_subcase) {
	SUBCASE("Early return") {
		EGP_REQUIRE_OR_RETURN_IMPL(TEST_RECORD, p_ok, "Stop here.", return);
		r_after_in_subcase = true;
	}
	reached_after = true;
}

// Counts what EGP_TEST_FAIL_COND_IMPL records. The message is assigned only for a failure, as doctest builds it only
// then, so a message that would use what the condition rejects is never built for a passing check.
#define TEST_FAIL_RECORD(m_failed, m_condition_text, m_message) \
	do { \
		recorder.calls++; \
		if (m_failed) { \
			recorder.failures++; \
			recorder.condition = m_condition_text; \
			recorder.message = m_message; \
		} \
	} while (false)

static int message_builds = 0;

static String build_message() {
	message_builds++;
	return "Built.";
}

static void fail_cond_stops(int p_sum) {
	EGP_TEST_FAIL_COND_IMPL(TEST_FAIL_RECORD, p_sum != 3, return, "The sum is wrong.");
	reached_after = true;
}

static bool fail_cond_returns_value(int p_sum) {
	EGP_TEST_FAIL_COND_IMPL(TEST_FAIL_RECORD, p_sum != 3, return false, "The sum is wrong.");
	reached_after = true;
	return true;
}

static void fail_cond_continues(int p_sum) {
	EGP_TEST_FAIL_COND_IMPL(TEST_FAIL_RECORD, p_sum != 3, return, build_message());
	reached_after = true;
}

static bool fail_cond_public_macro_passes(const int *p_value) {
	TEST_FAIL_COND_OR_RETURN_VALUE(p_value == nullptr, false, "The value is missing.");
	return *p_value > 0;
}

static int public_macros_pass(int p_value) {
	REQUIRE_OR_RETURN_VALUE(p_value > 0, "The value is positive.", -1);
	return p_value;
}

TEST_CASE("[RequireOrReturn] A failed condition is recorded and stops before the next statement") {
	reset();
	stop_on_failure(2);
	CHECK(recorder.calls == 1);
	CHECK(recorder.failures == 1);
	CHECK(recorder.condition == "p_sum == 3");
	CHECK(recorder.message == "The sum is wrong.");
	CHECK_FALSE(reached_after);
}

TEST_CASE("[RequireOrReturn] The value variant returns its value on failure") {
	reset();
	CHECK(return_value_on_failure(2) == -1);
	CHECK(recorder.failures == 1);
	CHECK_FALSE(reached_after);
}

TEST_CASE("[RequireOrReturn] A passing condition is evaluated once and continues") {
	reset();
	int evaluations = 0;
	continue_on_success(evaluations);
	CHECK(evaluations == 1);
	CHECK(recorder.calls == 1);
	CHECK(recorder.failures == 0);
	CHECK(reached_after);
}

TEST_CASE("[RequireOrReturn] An early return inside a SUBCASE leaves the subcase and the function") {
	reset();
	bool after_in_subcase = false;
	stop_inside_subcase(false, after_in_subcase);
	CHECK(recorder.failures == 1);
	CHECK_FALSE(after_in_subcase);
	CHECK_FALSE(reached_after);
}

TEST_CASE("[RequireOrReturn] The public macros record a passing REQUIRE and continue") {
	bool reached = false;
	REQUIRE_OR_RETURN(public_macros_pass(2) == 2, "The helper passed its value through.");
	reached = true;
	CHECK(reached);
}

TEST_CASE("[RequireOrReturn] TEST_FAIL_COND_OR_RETURN records a true condition and stops") {
	reset();
	fail_cond_stops(2);
	CHECK(recorder.calls == 1);
	CHECK(recorder.failures == 1);
	CHECK(recorder.condition == "p_sum != 3");
	CHECK(recorder.message == "The sum is wrong.");
	CHECK_FALSE(reached_after);
}

TEST_CASE("[RequireOrReturn] TEST_FAIL_COND_OR_RETURN_VALUE returns its value for a true condition") {
	reset();
	CHECK_FALSE(fail_cond_returns_value(2));
	CHECK(recorder.failures == 1);
	CHECK_FALSE(reached_after);
}

TEST_CASE("[RequireOrReturn] TEST_FAIL_COND_OR_RETURN continues on a false condition without building the message") {
	reset();
	message_builds = 0;
	fail_cond_continues(3);
	CHECK(recorder.calls == 1);
	CHECK(recorder.failures == 0);
	CHECK(message_builds == 0);
	CHECK(reached_after);
}

TEST_CASE("[RequireOrReturn] The public TEST_FAIL_COND macro records a passing check and continues") {
	const int value = 2;
	CHECK(fail_cond_public_macro_passes(&value));
}

TEST_CASE("[RequireOrReturn] Message pieces are joined into one message") {
	CHECK(egp_test_message("Class '", String("Node"), "' uses '", StringName("Object"), "'.") == "Class 'Node' uses 'Object'.");
}

#undef TEST_FAIL_RECORD
#undef TEST_RECORD

} // namespace TestRequireOrReturn
