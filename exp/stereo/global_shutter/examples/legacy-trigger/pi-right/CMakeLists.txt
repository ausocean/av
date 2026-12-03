
cmake_minimum_required(VERSION 3.13)

include(pico_sdk_import.cmake)

project(gs_trigger C CXX ASM)

pico_sdk_init()

add_executable(gs_trigger main.cpp)

target_link_libraries(gs_trigger
    pico_stdlib
    hardware_pwm
    hardware_clocks
)

pico_add_extra_outputs(gs_trigger)
