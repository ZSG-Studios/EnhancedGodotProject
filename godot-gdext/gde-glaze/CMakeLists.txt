cmake_minimum_required(VERSION 3.24)

project(gde-glaze LANGUAGES CXX)

include(${CMAKE_CURRENT_LIST_DIR}/../cmake/gde.cmake)
gde_add_godot_cpp()

# Glaze is header-only (MIT), vendored at glaze/. Upstream requires C++23 and, on MSVC, the conforming preprocessor.
add_library(gde_glaze INTERFACE)
add_library(gde::glaze ALIAS gde_glaze)
target_include_directories(gde_glaze INTERFACE ${CMAKE_CURRENT_SOURCE_DIR}/glaze/include)
target_compile_features(gde_glaze INTERFACE cxx_std_23)
if(MSVC AND NOT CMAKE_CXX_COMPILER_ID STREQUAL "Clang")
	target_compile_options(gde_glaze INTERFACE /Zc:preprocessor /permissive-)
endif()

gde_add_extension(glaze)
gde_add_csharp(glaze)
set_target_properties(gde-glaze PROPERTIES CXX_STANDARD 23)
target_link_libraries(gde-glaze PRIVATE gde::glaze)

gde_add_tests(glaze tests/test_glaze.cpp)
target_link_libraries(gde-glaze-test PRIVATE gde::glaze)
set_target_properties(gde-glaze-test PROPERTIES CXX_STANDARD 23)
