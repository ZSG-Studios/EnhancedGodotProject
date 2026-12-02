cmake_minimum_required(VERSION 3.24)

project(gde-fastnoise2 LANGUAGES C CXX)

include(${CMAKE_CURRENT_LIST_DIR}/../cmake/gde.cmake)
gde_add_godot_cpp()

# FastNoise2 is linked statically into the extension; added after godot-cpp so its /MT runtime cache applies.
set(BUILD_SHARED_LIBS OFF)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(FASTNOISE2_TOOLS OFF CACHE BOOL "Build Node Editor executable" FORCE)
set(FASTNOISE2_TESTS OFF CACHE BOOL "Build FastNoise2 tests" FORCE)
set(FASTNOISE2_UTILITY OFF CACHE BOOL "Build FastNoise2 utility tools" FORCE)
add_subdirectory(FastNoise2)

gde_add_extension(fastnoise2)
gde_add_csharp(fastnoise2)
target_link_libraries(gde-fastnoise2 PRIVATE FastNoise2)

enable_testing()
gde_add_tests(fastnoise2 tests/test_fastnoise2.cpp)
target_link_libraries(gde-fastnoise2-test PRIVATE FastNoise2)
set_target_properties(gde-fastnoise2-test PROPERTIES
	CXX_STANDARD 17
	CXX_EXTENSIONS OFF
)
