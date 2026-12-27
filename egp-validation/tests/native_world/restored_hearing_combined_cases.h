#pragma once

#include "restored_hearing_cases.h"
#include "restored_hearing_order_cases.h"

#include <exception>

inline bool run_restored_hearing_combined_cases() {
	namespace cases = egp::native_world_test::restored_hearing_cases;
	namespace capture = egp::native_world_test::sequence_capture_cases;
	// Preserve the driver's exception reporting after all independent routes run.
	std::exception_ptr failure;
	const auto attempt = [&](auto run) {
		try {
			return run();
		} catch (...) {
			if (!failure) {
				failure = std::current_exception();
			}
			return false;
		}
	};
	// The original fork short-circuits internally. Give each refusal route
	// its own real tick-one image so an earlier refusal cannot mask another.
	const auto isolated = [&](auto check) {
		return attempt([&] {
			egp::Standalone donor;
			if (!capture::launch(donor, capture::Route::Normal)) {
				return false;
			}
			const auto image = donor.capture_sequences();
			donor.stop();
			return image && check(*image);
		});
	};
	const auto with_registry = [&](auto check) {
		return isolated([&](const egp::SequenceCapture &image) {
			egp::TypeRegistry types;
			return types.register_type(capture::marker) == egp::RegistrationResult::Added &&
					types.register_type(capture::unused) == egp::RegistrationResult::Added &&
					types.freeze() && check(types, image);
		});
	};
	const bool forked = attempt(::run_restored_hearing_cases);
	const bool retry = isolated(cases::retry_and_isolation);
	const bool cursor = with_registry(cases::invalid_cursor);
	const bool graph = with_registry(cases::failed_dispatch);
	const bool order = attempt(::run_restored_hearing_order_cases);
	if (failure) {
		std::rethrow_exception(failure);
	}
	return forked && retry && cursor && graph && order;
}
