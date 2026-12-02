#[=======================================================================[.rst:
gde.cmake
---------

Shared plumbing for the `gde-*` GDExtensions under godot-gdext/.

    include(../../cmake/gde.cmake)
    gde_add_godot_cpp()          # the local ../..//godot-cpp clone, API 4.8
    gde_add_extension(<name>)    # target `gde-<name>` from src/*.cpp, named for the .gdextension file
    gde_add_tests(<name> [sources...])

Output goes to egodot-project/addons/gde_<name>/bin/<platform>/, beside the module's .gdextension file.
]=======================================================================]

set(GDE_ROOT "${CMAKE_CURRENT_LIST_DIR}/..")
set(GDE_PROJECT_DIR "${GDE_ROOT}/../egodot-project")

function(gde_add_godot_cpp)
	set(GODOTCPP_DEFAULT_API_VERSION "4.8")
	# Only the classes an extension touches get bindings generated; a class missing from the list
	# drops every method that mentions it.
	set(GODOTCPP_BUILD_PROFILE "${CMAKE_CURRENT_SOURCE_DIR}/build_profile.json" CACHE FILEPATH "godot-cpp build profile")
	set(BUILD_SHARED_LIBS OFF)
	set(CMAKE_POSITION_INDEPENDENT_CODE ON)
	# Before any third-party library: it caches the MSVC runtime (/MT) the others have to match.
	add_subdirectory("${GDE_ROOT}/../godot-cpp" godot-cpp)
endfunction()

function(gde_add_extension name)
	file(GLOB GDE_SOURCES CONFIGURE_DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/src/*.cpp)
	list(FILTER GDE_SOURCES EXCLUDE REGEX "/tests/")

	add_library(gde-${name} SHARED ${GDE_SOURCES})
	target_include_directories(gde-${name} PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src)
	target_link_libraries(gde-${name} PRIVATE godot-cpp)
	set_property(TARGET gde-${name} PROPERTY CXX_VISIBILITY_PRESET ${GODOTCPP_SYMBOL_VISIBILITY})

	if(CMAKE_SYSTEM_NAME STREQUAL "Windows")
		set(platform windows)
	elseif(CMAKE_SYSTEM_NAME STREQUAL "Linux")
		set(platform linux)
	elseif(CMAKE_SYSTEM_NAME STREQUAL "Darwin")
		set(platform macos)
	else()
		message(FATAL_ERROR "Unsupported platform: ${CMAKE_SYSTEM_NAME}")
	endif()

	# Must match the names in the module's .gdextension file, which nothing regenerates.
	get_target_property(arch godot-cpp GODOTCPP_ARCH)
	if(NOT arch)
		message(FATAL_ERROR "No target architecture detected, the library name would not match the manifest")
	endif()
	set(suffix ".${platform}.${GODOTCPP_TARGET}")
	if(GODOTCPP_PRECISION STREQUAL "double")
		string(APPEND suffix ".double")
	endif()
	if(NOT arch STREQUAL "universal")
		string(APPEND suffix ".${arch}")
	endif()
	if(NOT GODOTCPP_THREADS)
		string(APPEND suffix ".nothreads")
	endif()
	if(WIN32)
		set(prefix "")
	else()
		set(prefix "lib")
	endif()

	# The generator expression stops multi config generators from appending a config folder
	set(output_dir "$<1:${GDE_PROJECT_DIR}/addons/gde_${name}/bin/${platform}>")
	set_target_properties(gde-${name} PROPERTIES
		CXX_STANDARD 17
		CXX_EXTENSIONS OFF
		PREFIX "${prefix}"
		OUTPUT_NAME "gde-${name}${suffix}"
		LIBRARY_OUTPUT_DIRECTORY "${output_dir}"
		RUNTIME_OUTPUT_DIRECTORY "${output_dir}"
	)

	# Class reference: doc_classes/*.xml are compiled into the DLL so the editor's help shows them.
	file(GLOB_RECURSE GDE_DOC_XML CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/doc_classes/*.xml")
	if(GDE_DOC_XML AND GODOTCPP_TARGET MATCHES "editor|template_debug")
		list(APPEND CMAKE_MODULE_PATH "${godot-cpp_SOURCE_DIR}/cmake")
		include(GodotCPPModule)
		target_doc_sources(gde-${name} "${GDE_DOC_XML}")
	endif()

	# The manifest names the libraries of every target, so it is written here where the names are known.
	# Manifests name macOS libraries per architecture; a universal build has no arch in its file name
	set(macos_key "${arch}")
	set(macos_arch ".${arch}")
	if(arch STREQUAL "universal")
		set(macos_arch "")
	endif()
	set(nothreads "")
	if(NOT GODOTCPP_THREADS)
		set(nothreads ".nothreads")
	endif()
	set(file_name "${prefix}gde-${name}")
	set(dir "${GDE_PROJECT_DIR}/addons/gde_${name}/bin")
	file(MAKE_DIRECTORY "${dir}")
	configure_file("${GDE_ROOT}/cmake/gdextension.in" "${dir}/gde_${name}.gdextension" @ONLY)
endfunction()

# Ships the module's hand-written C# wrappers (csharp/*.cs) into the addon folder, where the game project compiles them.
# Godot generates no static C# bindings for GDExtension classes, so these are the typed API C# code uses.
function(gde_add_csharp name)
	set(dir "${GDE_PROJECT_DIR}/addons/gde_${name}/csharp")
	# The shared base class lives once, outside any single module
	file(MAKE_DIRECTORY "${GDE_PROJECT_DIR}/addons/gde_shared/csharp" "${dir}")
	file(COPY "${GDE_ROOT}/csharp/GdeObject.cs" DESTINATION "${GDE_PROJECT_DIR}/addons/gde_shared/csharp")
	if(IS_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/csharp")
		file(COPY "${CMAKE_CURRENT_SOURCE_DIR}/csharp/" DESTINATION "${dir}" FILES_MATCHING PATTERN "*.cs")
	endif()
endfunction()

# A plain executable linked against the module's own sources and libraries, run through ctest.
function(gde_add_tests name)
	enable_testing()
	add_executable(gde-${name}-test ${ARGN})
	target_include_directories(gde-${name}-test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src)
	add_test(NAME ${name} COMMAND gde-${name}-test)
endfunction()
