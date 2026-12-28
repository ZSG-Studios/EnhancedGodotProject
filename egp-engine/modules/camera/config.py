def can_build(env, platform):
    import sys

    if sys.platform.startswith("freebsd") or sys.platform.startswith("openbsd"):
        return False
    return platform == "windows" or platform == "linuxbsd"


def configure(env):
    pass
