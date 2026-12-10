# Swap chain recreation after a window resize

This fixture resizes its main window three times: from 384x256 to 512x320, then 256x192, then back to 384x256. Each step uses new colors and renders at least 30 frames before the window's image is read back. It runs on Linux under Xvfb and on Windows with the same oracle.

The present test layer (`../vulkan-present-test-layer`) runs in observe mode. It reports every swap chain the engine creates, with its size, so the recreation count comes from outside the engine.

## Run (EGP-Verify's gate)

Run the project with a real display: Xvfb on Linux, the desktop session in Dev-Windows. Pass `--gpu-validation`. Set these for the engine process:

```
EGP_VULKAN_RESIZE_OUTPUT=<absolute, empty folder>
VK_ADD_LAYER_PATH=<layer-dir>
VK_LOADER_LAYERS_ENABLE=VK_LAYER_EGP_present_test
EGP_VK_PRESENT_TEST=observe
```

Then judge the run:

```
python validate.py <EGP_VULKAN_RESIZE_OUTPUT> --log <full log, stdout and stderr>
```

It prints `VULKAN_RESIZE PASS recreated=<n> ...` or `VULKAN_RESIZE FAIL ...`. The pass rule is in `validate.py`'s docstring. In short:

- every capture is at the window's new size and shows that step's colors;
- at least 30 frames were drawn after each resize;
- in order, one swap chain is recreated at each new size, replacing the old one;
- every swap chain creation succeeded, at most two per resize;
- the log has no ERROR, WARNING, Vulkan Debug Report or leak line.

`test_validate.py` checks the oracle on synthetic evidence.
