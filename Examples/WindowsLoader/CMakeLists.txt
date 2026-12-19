cmake_minimum_required(VERSION 3.16)
project(AeroSpatialWindowsLoader LANGUAGES C)
if(NOT WIN32 OR NOT MSVC OR NOT IS_DIRECTORY "${AEROSPATIAL_INSTALLED_INCLUDE}")
  message(FATAL_ERROR "Build this native Windows loader with MSVC and an extracted SDK include directory")
endif()
add_executable(sdk_windows_loader loader.c)
target_compile_features(sdk_windows_loader PRIVATE c_std_11)
target_include_directories(sdk_windows_loader PRIVATE "${AEROSPATIAL_INSTALLED_INCLUDE}")
target_link_libraries(sdk_windows_loader PRIVATE bcrypt advapi32)
set_target_properties(sdk_windows_loader PROPERTIES
  MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>"
  RUNTIME_OUTPUT_DIRECTORY "$<1:${CMAKE_BINARY_DIR}/probe-bin>")
