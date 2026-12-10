// Must NOT compile: proves the include-coupling check catches a header that defines a type it
// should only forward-declare. It is display_server_include_check.cpp with one extra include
// that defines Input before the check, as a careless include in display_server.h would.
#include "servers/display/display_server.h"
#include "core/input/input.h"

STATIC_ASSERT_INCOMPLETE_TYPE(class, Input);
