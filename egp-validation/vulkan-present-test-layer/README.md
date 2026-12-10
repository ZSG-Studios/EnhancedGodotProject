# EGP present test layer

`VK_LAYER_EGP_present_test` is a test-only Vulkan layer for the present gates. It lets Linux and Windows run the same present tests on any Vulkan driver.

- **fail mode** (`EGP_VK_PRESENT_TEST=fail`): every `vkQueuePresentKHR` is passed to the driver, so the images are given back. The engine is then told the present failed, with `EGP_VK_PRESENT_TEST_RESULT`, default `-5`, which is the result Windows lavapipe gives without `MESA_VK_WSI_WIN32_SW_DIBITS`. The failure is reported both as the call's result and as each swap chain's result. Used by R6-vulkan-present-recovery on both platforms.
- **observe mode** (`EGP_VK_PRESENT_TEST=observe`, or the variable unset): presents are untouched. Used by the resize gate, `../vulkan-resize-recreation`.

Both modes report on stderr:

```
EGP_VK_PRESENT_TEST device mode=fail result=-5
EGP_VK_PRESENT_TEST swapchain created=<n> extent=<w>x<h> result=<VkResult> replaces_old=<0|1>
EGP_VK_PRESENT_TEST present failed result=-5 driver_result=<VkResult>   (fail mode, first failure only)
```

## Build

EGP-Build builds the layer on each platform with the native toolchain:

```
python build.py --compiler g++ --vulkan-include <egp-engine>/thirdparty/vulkan/include --output <layer-dir> --scratch <scratch>
python build.py --compiler cl  --vulkan-include <egp-engine>/thirdparty/vulkan/include --output <layer-dir> --scratch <scratch>
```

`<layer-dir>` then holds only the library and `VK_LAYER_EGP_present_test.json`. The build uses the engine's warning set (`egp-engine/xmake/warnings.lua`) and treats warnings as errors. It prints one line, `EGP_VK_PRESENT_TEST_LAYER BUILD PASS` with the library's SHA-256, or `FAIL` with the diagnostics. `test_build.py` checks the command forms without a compiler.

## Use in a gate

Set these for the engine process only:

```
VK_ADD_IMPLICIT_LAYER_PATH=<layer-dir>
EGP_VK_PRESENT_TEST_LAYER=1
EGP_VK_PRESENT_TEST=fail            (or observe)
```

The layer is an implicit layer. The loader loads it only when `EGP_VK_PRESENT_TEST_LAYER` is exactly `1`, and never when `EGP_VK_PRESENT_TEST_LAYER_DISABLE` is set; the loader requires that disable variable for implicit layers. Enabled this way, the loader logs no warning. Do not use `VK_LOADER_LAYERS_ENABLE` ("forced enabled due to env var") or `VK_INSTANCE_LAYERS`: the loader warns about both. Validation stays on through the engine's `--gpu-validation`. A gate using the layer requires:

- the `device mode=` line, which proves the layer is active;
- 0 loader and `Vulkan Debug Report` warning lines;
- the validation layer loaded: the engine's line `Vulkan: enabled instance layers: VK_LAYER_KHRONOS_validation`.

`VK_ADD_IMPLICIT_LAYER_PATH` is read by the pinned loader 1.4.363 on both platforms (Fedora's package in Dev-Linux, the source build at tag `vulkan-sdk-1.4.363.0` in Dev-Windows). The loader ignores it in an elevated process.
