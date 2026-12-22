cmake_minimum_required(VERSION 3.16)
project(AeroSpatialVisual LANGUAGES C)

if(NOT UNIX)
    message(FATAL_ERROR "The process-backed visual component requires a POSIX host")
endif()

add_library(aerospatial_visual STATIC client.c)
target_compile_features(aerospatial_visual PUBLIC c_std_11)
target_include_directories(aerospatial_visual PUBLIC
    $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}>
    $<INSTALL_INTERFACE:include>)
install(TARGETS aerospatial_visual ARCHIVE DESTINATION lib)
install(FILES aerospatial_visual.h DESTINATION include)
