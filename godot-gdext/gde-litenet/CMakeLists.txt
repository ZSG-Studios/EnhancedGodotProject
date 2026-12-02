cmake_minimum_required(VERSION 3.24)
project(gde-litenet LANGUAGES CXX)

include(../cmake/gde.cmake)
gde_add_godot_cpp()
gde_add_extension(litenet)

find_program(DOTNET_EXECUTABLE NAMES dotnet HINTS "$ENV{DOTNET_ROOT}" "$ENV{ProgramFiles}/dotnet" REQUIRED)
set(addon "${GDE_PROJECT_DIR}/addons/gde_litenet")
set(managed "${CMAKE_CURRENT_BINARY_DIR}/managed")
set(assemblies GodotLiteNet LiteNetLib LiteEntitySystem RefMagic K4os.Compression.LZ4)
list(TRANSFORM assemblies APPEND ".dll")
list(TRANSFORM assemblies PREPEND "${managed}/")

add_custom_target(gde-litenet-managed ALL
    COMMAND "${DOTNET_EXECUTABLE}" build "${CMAKE_CURRENT_SOURCE_DIR}/src/GodotLiteNet.csproj"
        -c "$<IF:$<CONFIG:Release>,Release,Debug>" -o "${managed}" --nologo
    COMMAND "${CMAKE_COMMAND}" -E make_directory "${addon}/managed" "${addon}/analyzers"
    COMMAND "${CMAKE_COMMAND}" -E copy_if_different ${assemblies} "${addon}/managed"
    COMMAND "${CMAKE_COMMAND}" -E copy_if_different
        "${managed}/analyzers/LiteEntitySystemAnalyzer.dll" "${addon}/analyzers"
    COMMAND "${CMAKE_COMMAND}" -E copy_if_different
        "${CMAKE_CURRENT_SOURCE_DIR}/addons/gde_litenet/GodotLiteNet.References.props" "${addon}"
    VERBATIM)
add_dependencies(gde-litenet gde-litenet-managed)

file(MAKE_DIRECTORY "${addon}/licenses")
configure_file(LiteNetLib/LICENSE.txt "${addon}/licenses/LiteNetLib.txt" COPYONLY)
configure_file(LiteEntitySystem/LICENSE "${addon}/licenses/LiteEntitySystem.txt" COPYONLY)
configure_file(LiteEntitySystem/NOTICE "${addon}/licenses/LiteEntitySystem.NOTICE.txt" COPYONLY)