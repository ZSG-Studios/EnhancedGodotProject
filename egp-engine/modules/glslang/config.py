def can_build(env, platform):
    # Vulkan is the sole graphical driver.
    return env["vulkan"]


def configure(env):
    pass
