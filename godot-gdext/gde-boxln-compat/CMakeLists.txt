cmake_minimum_required(VERSION 3.24)

project(gde-boxln-compat LANGUAGES CXX)

include(${CMAKE_CURRENT_LIST_DIR}/../cmake/gde.cmake)

# C#-only module: nothing native to compile. The game project compiles the shim straight from the
# addon folder, so "building" only ships csharp/*.cs into egodot-project/addons/gde_boxln-compat/.
gde_add_csharp(boxln-compat)
