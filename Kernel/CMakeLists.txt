cmake_minimum_required(VERSION 3.16)
project(AeroSpatialNative VERSION 1.2.0 LANGUAGES CXX)
include(CMakePackageConfigHelpers)
include(CTest)
find_package(Threads REQUIRED)
set(NATIVE_ROOT "${CMAKE_CURRENT_LIST_DIR}")
# Automatically discover each C++ implementation in approved subsystem folders.
file(GLOB NATIVE_SOURCES CONFIGURE_DEPENDS
    "${NATIVE_ROOT}/Bus/*.cpp"
    "${NATIVE_ROOT}/Engine/*.cpp"
    "${NATIVE_ROOT}/Geometry/*.cpp"
    "${NATIVE_ROOT}/Estimation/*.cpp"
    "${NATIVE_ROOT}/Video/*.cpp"
    "${NATIVE_ROOT}/Runtime/*.cpp")
if(NOT NATIVE_SOURCES)
    message(FATAL_ERROR "No native C++ implementation files were discovered")
endif()
add_library(aerospatial_native STATIC ${NATIVE_SOURCES})
target_include_directories(aerospatial_native PUBLIC
        "$<BUILD_INTERFACE:${NATIVE_ROOT}/include>" "$<INSTALL_INTERFACE:include>"
        PRIVATE "${NATIVE_ROOT}")
target_compile_features(aerospatial_native PUBLIC cxx_std_17)
target_link_libraries(aerospatial_native PUBLIC Threads::Threads)
if(MSVC)
    target_compile_options(aerospatial_native PRIVATE /W4)
else()
    target_compile_options(aerospatial_native PRIVATE -Wall -Wextra -Wpedantic)
endif()
function(aerospatial_add_tool target source)
    add_executable(${target} "${NATIVE_ROOT}/Tools/${source}")
    target_include_directories(${target} PRIVATE "${NATIVE_ROOT}")
    target_link_libraries(${target} PRIVATE aerospatial_native)
endfunction()
aerospatial_add_tool(aerospatial-native-probe probe.cpp)
aerospatial_add_tool(aerospatial-wire-probe wire_probe.cpp)
aerospatial_add_tool(aerospatial-qos-probe qos_probe.cpp)
if(BUILD_TESTING)
    target_compile_definitions(aerospatial_native PRIVATE AEROSPATIAL_TEST_HOOKS)
    set(NATIVE_TEST_ROOT "${NATIVE_ROOT}/../NativeTests")
    file(GLOB NATIVE_TEST_SOURCES CONFIGURE_DEPENDS
         "${NATIVE_TEST_ROOT}/*/test_*.cpp")
    if(NOT NATIVE_TEST_SOURCES)
        message(FATAL_ERROR "No native regression tests were discovered")
    endif()
    foreach(source IN LISTS NATIVE_TEST_SOURCES)
        get_filename_component(stem "${source}" NAME_WE)
        string(REGEX REPLACE "^test_" "" name "${stem}")
        if(TARGET test_${name})
            message(FATAL_ERROR "Duplicate native test target: test_${name}")
        endif()
        add_executable(test_${name} "${source}")
        target_include_directories(test_${name} PRIVATE
            "${NATIVE_TEST_ROOT}/Common" "${NATIVE_TEST_ROOT}")
        target_link_libraries(test_${name} PRIVATE aerospatial_native)
        if(name STREQUAL "h264_real")
            target_compile_definitions(test_${name} PRIVATE
                AEROSPATIAL_FIXTURE_DIR="${NATIVE_ROOT}/../Fixtures")
        endif()
        add_test(NAME native_${name} COMMAND test_${name})
    endforeach()
endif()

option(AEROSPATIAL_BUILD_BUS_BENCHMARK "Build bus benchmark executable" OFF)
if(AEROSPATIAL_BUILD_BUS_BENCHMARK)
    aerospatial_add_tool(aerospatial-bus-bench bus_benchmark.cpp)
endif()

option(AEROSPATIAL_BUILD_BENCHMARKS "Build native benchmark executable" OFF)
if(AEROSPATIAL_BUILD_BENCHMARKS)
    aerospatial_add_tool(aerospatial-bench benchmark.cpp)
endif()

option(AEROSPATIAL_BUILD_ESTIMATION_BENCHMARK "Build inertial estimator benchmark" OFF)
if(AEROSPATIAL_BUILD_ESTIMATION_BENCHMARK)
    aerospatial_add_tool(aerospatial-estimation-bench estimation_benchmark.cpp)
endif()

option(AEROSPATIAL_BUILD_WORK_BENCHMARK "Build bounded native task queue benchmark" OFF)
if(AEROSPATIAL_BUILD_WORK_BENCHMARK)
    aerospatial_add_tool(aerospatial-work-bench work_benchmark.cpp)
endif()

option(AEROSPATIAL_BUILD_SOAK "Build bounded native lifecycle soak executable" OFF)
if(AEROSPATIAL_BUILD_SOAK)
    aerospatial_add_tool(aerospatial-soak soak_runtime.cpp)
endif()
option(AEROSPATIAL_BUILD_FUZZ_SMOKE "Build deterministic malformed-input fuzz smoke test" OFF)
if(AEROSPATIAL_BUILD_FUZZ_SMOKE)
    aerospatial_add_tool(aerospatial-fuzz-smoke fuzz_parsers.cpp)
    target_compile_definitions(aerospatial-fuzz-smoke PRIVATE AS_FUZZ_STANDALONE)
endif()
option(AEROSPATIAL_BUILD_LIBFUZZER "Build instrumented libFuzzer target" OFF)
if(AEROSPATIAL_BUILD_LIBFUZZER)
    if(NOT CMAKE_CXX_COMPILER_ID MATCHES "Clang")
        message(FATAL_ERROR "LibFuzzer target requires Clang")
    endif()
    add_executable(aerospatial-fuzz "${NATIVE_ROOT}/Tools/fuzz_parsers.cpp")
    target_compile_options(aerospatial-fuzz PRIVATE -fsanitize=fuzzer)
    target_link_options(aerospatial-fuzz PRIVATE -fsanitize=fuzzer)
    target_link_libraries(aerospatial-fuzz PRIVATE aerospatial_native)
endif()

target_include_directories(aerospatial_native PUBLIC
    "$<BUILD_INTERFACE:${NATIVE_ROOT}/Engine>")
aerospatial_add_tool(aerospatial-engine engine_demo.cpp)
set_target_properties(aerospatial_native PROPERTIES EXPORT_NAME Engine)
install(TARGETS aerospatial_native EXPORT AeroSpatialTargets ARCHIVE DESTINATION lib)
install(DIRECTORY include/ DESTINATION include)
install(FILES Engine/engine.hpp Engine/modules.hpp DESTINATION include)
option(AEROSPATIAL_SHARED_SDK "Build shared C ABI for local SDK clients" OFF)
if(AEROSPATIAL_SHARED_SDK)
    add_library(aerospatial_sdk SHARED ${NATIVE_SOURCES})
    target_include_directories(aerospatial_sdk PUBLIC
        "$<BUILD_INTERFACE:${NATIVE_ROOT}/include>" "$<INSTALL_INTERFACE:include>"
        PRIVATE "${NATIVE_ROOT}")
    target_compile_features(aerospatial_sdk PUBLIC cxx_std_17)
    target_link_libraries(aerospatial_sdk PUBLIC Threads::Threads)
    set_target_properties(aerospatial_sdk PROPERTIES WINDOWS_EXPORT_ALL_SYMBOLS ON)
    set_target_properties(aerospatial_sdk PROPERTIES EXPORT_NAME SDK
        VERSION "${PROJECT_VERSION}" SOVERSION "${PROJECT_VERSION_MAJOR}")
    install(TARGETS aerospatial_sdk EXPORT AeroSpatialTargets
        ARCHIVE DESTINATION lib LIBRARY DESTINATION lib RUNTIME DESTINATION bin)
endif()
set(package_dir lib/cmake/AeroSpatial)
configure_package_config_file(cmake/AeroSpatialConfig.cmake.in
    "${CMAKE_CURRENT_BINARY_DIR}/AeroSpatialConfig.cmake" INSTALL_DESTINATION "${package_dir}")
write_basic_package_version_file("${CMAKE_CURRENT_BINARY_DIR}/AeroSpatialConfigVersion.cmake"
    VERSION "${PROJECT_VERSION}" COMPATIBILITY SameMajorVersion)
install(EXPORT AeroSpatialTargets NAMESPACE AeroSpatial:: DESTINATION "${package_dir}")
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/AeroSpatialConfig.cmake"
    "${CMAKE_CURRENT_BINARY_DIR}/AeroSpatialConfigVersion.cmake" DESTINATION "${package_dir}")
if(BUILD_TESTING)
    add_test(NAME engine_sensor_fusion COMMAND aerospatial-engine)
endif()
