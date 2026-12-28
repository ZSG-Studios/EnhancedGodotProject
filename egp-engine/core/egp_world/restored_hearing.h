#pragma once

#include "hearing_feed.h"
#include "restored_sequence.h"

namespace egp {

// Both views expire with the restored batch. The receiver starts with no
// observation or staged input, even when the donor had a pending pulse.
struct RestoredHearing {
	RestoredSequence sequences;
	HearingFeed feed;
};

} // namespace egp
