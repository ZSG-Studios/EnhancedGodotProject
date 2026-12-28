#!/bin/sh
# EGP intentionally excludes iOS; preserve this named entrypoint as an explicit failure.
printf '%s\n' 'Unsupported EGP profile: iOS XCFramework. Use workspace xmake desktop CPP targets; no legacy build is invoked.' >&2
exit 2
