cmake_minimum_required(VERSION 3.24)

project(gde-opus LANGUAGES C CXX)

include(${CMAKE_CURRENT_LIST_DIR}/../cmake/gde.cmake)
gde_add_godot_cpp()

# Vendored xiph/opus (BSD-3-Clause), linked statically into gde-opus.
# DRED, Deep PLC, and OSCE remain disabled to avoid shipping DNN model weights.
set(OPUS_BUILD_SHARED_LIBRARY OFF CACHE BOOL "" FORCE)
set(OPUS_BUILD_TESTING OFF CACHE BOOL "" FORCE)
set(OPUS_BUILD_PROGRAMS OFF CACHE BOOL "" FORCE)
set(OPUS_INSTALL_PKG_CONFIG_MODULE OFF CACHE BOOL "" FORCE)
set(OPUS_INSTALL_CMAKE_CONFIG_MODULE OFF CACHE BOOL "" FORCE)
set(OPUS_STACK_PROTECTOR OFF CACHE BOOL "" FORCE)
set(OPUS_FORTIFY_SOURCE OFF CACHE BOOL "" FORCE)
set(OPUS_HARDENING OFF CACHE BOOL "" FORCE)
set(OPUS_ENABLE_FLOAT_API ON CACHE BOOL "" FORCE)
set(OPUS_DRED OFF CACHE BOOL "" FORCE)
set(OPUS_OSCE OFF CACHE BOOL "" FORCE)
set(OPUS_DEEP_PLC OFF CACHE BOOL "" FORCE)
if(MSVC)
	set(OPUS_STATIC_RUNTIME ON CACHE BOOL "" FORCE)
endif()

set(_gde_saved_build_testing "${BUILD_TESTING}")
set(BUILD_TESTING OFF)
add_subdirectory(opus)
set(BUILD_TESTING "${_gde_saved_build_testing}")

if(MSVC AND DEFINED CMAKE_MSVC_RUNTIME_LIBRARY)
	set_target_properties(opus PROPERTIES MSVC_RUNTIME_LIBRARY "${CMAKE_MSVC_RUNTIME_LIBRARY}")
endif()

gde_add_extension(opus)
gde_add_csharp(opus)
target_link_libraries(gde-opus PRIVATE Opus::opus)

enable_testing()
gde_add_tests(opus tests/test_opus.cpp)
target_link_libraries(gde-opus-test PRIVATE Opus::opus)
set_target_properties(gde-opus-test PROPERTIES CXX_STANDARD 17 CXX_EXTENSIONS OFF)
