cmake_minimum_required(VERSION 3.24)

project(gde-gpui LANGUAGES C CXX)

include(${CMAKE_CURRENT_LIST_DIR}/../cmake/gde.cmake)
gde_add_godot_cpp()

enable_testing()

set(GPUI_DIST_DIR "${CMAKE_CURRENT_SOURCE_DIR}/gpui-kit-cpp-dist")

# QuickJS-NG is compiled as standalone C11 and linked into gde_gpui_lib because
# gpui.cpp's shell runtime references JS_NewRuntime / JS_Eval.
add_library(gde_gpui_quickjs STATIC
	"${GPUI_DIST_DIR}/quickjs/quickjs.c"
)
target_include_directories(gde_gpui_quickjs PRIVATE
	"${GPUI_DIST_DIR}"
	"${GPUI_DIST_DIR}/quickjs"
)
set_target_properties(gde_gpui_quickjs PROPERTIES
	C_STANDARD 11
	C_STANDARD_REQUIRED ON
)
if(MSVC)
	target_compile_options(gde_gpui_quickjs PRIVATE
		/TC
		/utf-8
		/D_CRT_SECURE_NO_WARNINGS
		/D_CRT_NONSTDC_NO_DEPRECATE
		/DWIN32_LEAN_AND_MEAN
		/D_WIN32_WINNT=0x0601
		/W3
		/wd4018 /wd4061 /wd4098 /wd4100 /wd4127 /wd4132 /wd4146
		/wd4200 /wd4242 /wd4244 /wd4245 /wd4267 /wd4334 /wd4388
		/wd4389 /wd4456 /wd4457 /wd4701 /wd4702 /wd4703 /wd4710
		/wd4711 /wd4820 /wd4996 /wd5045
		$<$<CONFIG:Debug>:/Od>
		$<$<OR:$<CONFIG:Release>,$<CONFIG:RelWithDebInfo>>:/O2;/Gy;/Gw>
	)
	if(NOT CMAKE_C_COMPILER_ID STREQUAL "Clang")
		target_compile_options(gde_gpui_quickjs PRIVATE /experimental:c11atomics)
	endif()
else()
	target_compile_options(gde_gpui_quickjs PRIVATE
		-x c
		-std=gnu11
		-D_GNU_SOURCE
		-funsigned-char
		-Wno-implicit-fallthrough
		-Wno-sign-compare
		-Wno-missing-field-initializers
		-Wno-unused-parameter
		-Wno-unused-but-set-variable
		-Wno-unused-function
		-Wno-unused-result
		-Wno-array-bounds
		$<$<CONFIG:Debug>:-O0>
		$<$<NOT:$<CONFIG:Debug>>:-O2>
	)
endif()

# Core GPUI static library (vendored amalgam + log seam + host embedding bridge).
# All GPUI compiler flags stay PRIVATE here and never leak onto godot-cpp.
add_library(gde_gpui_lib STATIC
	"${GPUI_DIST_DIR}/gpui.cpp"
	"${CMAKE_CURRENT_SOURCE_DIR}/src/host/gpui_log.cpp"
	"${CMAKE_CURRENT_SOURCE_DIR}/src/host/gpui_host.cpp"
)
target_include_directories(gde_gpui_lib PUBLIC
	"${GPUI_DIST_DIR}"
	"${CMAKE_CURRENT_SOURCE_DIR}/src/host"
)
target_compile_definitions(gde_gpui_lib PRIVATE
	GPUI_NO_MAIN=1
)
set_target_properties(gde_gpui_lib PROPERTIES
	CXX_STANDARD 20
	CXX_STANDARD_REQUIRED ON
	CXX_EXTENSIONS OFF
)
target_link_libraries(gde_gpui_lib PRIVATE gde_gpui_quickjs)

if(WIN32)
	if(MSVC)
		target_compile_options(gde_gpui_lib PRIVATE
			/std:c++20
			/EHs-c-
			/GR-
			/D_HAS_EXCEPTIONS=0
			/utf-8
			/DUNICODE
			/D_UNICODE
			/permissive-
			/wd4996
			$<$<CONFIG:Debug>:/Od>
			$<$<OR:$<CONFIG:Release>,$<CONFIG:RelWithDebInfo>>:/O2;/Gy;/Gw>
		)
		if(NOT CMAKE_CXX_COMPILER_ID STREQUAL "Clang")
			target_compile_options(gde_gpui_lib PRIVATE /bigobj)
		else()
			target_compile_options(gde_gpui_lib PRIVATE
				-Wno-missing-field-initializers
				-Wno-microsoft-exception-spec
				-Wno-delete-non-abstract-non-virtual-dtor
				-Wno-unused-command-line-argument
			)
		endif()
	endif()
	target_link_libraries(gde_gpui_lib PUBLIC
		d2d1
		d3d11
		dxgi
		dcomp
		dwrite
		dwmapi
		psapi
		ole32
		uiautomationcore
		windowscodecs
		user32
		imm32
		gdi32
		gdiplus
		shlwapi
		uxtheme
		comctl32
		oleaut32
		shell32
		winhttp
		advapi32
		pdh
	)
elseif(CMAKE_SYSTEM_NAME STREQUAL "Linux")
	# Unverified on this Windows host; mirrors gpui-kit-cpp/cmd/build.ts.
	find_package(PkgConfig REQUIRED)
	pkg_check_modules(GPUI_LINUX REQUIRED IMPORTED_TARGET
		x11 cairo pangocairo gdk-pixbuf-2.0 gio-2.0
	)
	target_compile_options(gde_gpui_lib PRIVATE
		-std=c++20
		-fno-exceptions
		-fno-rtti
		$<$<CONFIG:Debug>:-O0>
		$<$<NOT:$<CONFIG:Debug>>:-O2>
	)
	target_link_libraries(gde_gpui_lib PUBLIC
		PkgConfig::GPUI_LINUX
		m
		pthread
	)
	pkg_check_modules(GPUI_CURL IMPORTED_TARGET libcurl)
	if(GPUI_CURL_FOUND)
		target_compile_definitions(gde_gpui_lib PRIVATE GPUI_HAVE_CURL=1)
		target_link_libraries(gde_gpui_lib PUBLIC PkgConfig::GPUI_CURL)
	endif()
	pkg_check_modules(GPUI_WEBKIT IMPORTED_TARGET webkit2gtk-4.1)
	if(GPUI_WEBKIT_FOUND)
		target_compile_definitions(gde_gpui_lib PRIVATE GPUI_HAVE_WEBKITGTK=1)
		target_link_libraries(gde_gpui_lib PUBLIC PkgConfig::GPUI_WEBKIT)
	endif()
	pkg_check_modules(GPUI_ALSA IMPORTED_TARGET alsa)
	if(GPUI_ALSA_FOUND)
		target_compile_definitions(gde_gpui_lib PRIVATE GPUI_HAVE_ALSA=1)
		target_link_libraries(gde_gpui_lib PUBLIC PkgConfig::GPUI_ALSA)
	endif()
	pkg_check_modules(GPUI_XCURSOR IMPORTED_TARGET xcursor)
	if(GPUI_XCURSOR_FOUND)
		target_compile_definitions(gde_gpui_lib PRIVATE GPUI_HAVE_XCURSOR=1)
		target_link_libraries(gde_gpui_lib PUBLIC PkgConfig::GPUI_XCURSOR)
	endif()
	pkg_check_modules(GPUI_XI IMPORTED_TARGET xi)
	if(GPUI_XI_FOUND)
		target_compile_definitions(gde_gpui_lib PRIVATE GPUI_HAVE_XI=1)
		target_link_libraries(gde_gpui_lib PUBLIC PkgConfig::GPUI_XI)
	endif()
elseif(APPLE)
	# Unverified on this Windows host; mirrors gpui-kit-cpp/cmd/build.ts.
	set_source_files_properties("${GPUI_DIST_DIR}/gpui.cpp" PROPERTIES
		COMPILE_OPTIONS "-x;objective-c++;-fobjc-arc"
	)
	target_compile_options(gde_gpui_lib PRIVATE
		-std=c++20
		-fno-exceptions
		-fno-rtti
		-Wno-deprecated-declarations
		$<$<CONFIG:Debug>:-O0>
		$<$<NOT:$<CONFIG:Debug>>:-O2>
	)
	target_link_libraries(gde_gpui_lib PUBLIC
		"-framework Cocoa"
		"-framework CoreServices"
		"-framework CoreText"
		"-framework CoreGraphics"
		"-framework QuartzCore"
		"-framework ImageIO"
		"-framework IOKit"
		"-framework WebKit"
		"-framework AudioToolbox"
		"-framework AVFoundation"
		"-framework Speech"
	)
endif()

# Godot 4.8 GDExtension shared library.
gde_add_extension(gpui)
gde_add_csharp(gpui)
set_target_properties(gde-gpui PROPERTIES
	CXX_STANDARD 20
	CXX_STANDARD_REQUIRED ON
)
# godot-cpp's binding code is compiled with RTTI and unwinding, so the target that includes it must match them;
# only the gpui library target below is built with /GR- /EHs-c-.
target_link_libraries(gde-gpui PRIVATE gde_gpui_lib)

# Standalone GPUI tests (linked only against gde_gpui_lib, NO godot-cpp).
gde_add_tests(gpui tests/test_gpui.cpp)
set_target_properties(gde-gpui-test PROPERTIES
	CXX_STANDARD 20
	CXX_STANDARD_REQUIRED ON
	CXX_EXTENSIONS OFF
)
target_link_libraries(gde-gpui-test PRIVATE gde_gpui_lib)
if(MSVC)
	target_compile_options(gde-gpui-test PRIVATE
		/std:c++20
		/EHs-c-
		/GR-
		/D_HAS_EXCEPTIONS=0
		/utf-8
		/DUNICODE
		/D_UNICODE
		/permissive-
	)
else()
	target_compile_options(gde-gpui-test PRIVATE -std=c++20 -fno-exceptions -fno-rtti)
endif()
