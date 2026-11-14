# Sketch of the Pico SDK build (not tried: the SDK is not installed on the development PC).
cmake_minimum_required(VERSION 3.13)
include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)
project(rfid_sniffer C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()
# FPGA bitstream: generated C array from the checked-in .rbf (re-run gateware/supra/run_supra.sh and copy the new rbf to gateware/bitstream/ after gateware changes)
set(FPGA_RBF ${CMAKE_CURRENT_LIST_DIR}/../../gateware/bitstream/top_sniffer_slave.rbf)
find_package(Python3 REQUIRED COMPONENTS Interpreter)
add_custom_command(OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/fpga_rbf.c
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_LIST_DIR}/rbf2c.py ${FPGA_RBF} ${CMAKE_CURRENT_BINARY_DIR}/fpga_rbf.c
    DEPENDS ${FPGA_RBF} ${CMAKE_CURRENT_LIST_DIR}/rbf2c.py)
add_executable(rfid_sniffer main.c fpga_if.c fpga_config.c ${CMAKE_CURRENT_BINARY_DIR}/fpga_rbf.c ../proto/proto.c ../agc/agc.c ../emu/emu.c ../emu/isodep.c)
target_link_libraries(rfid_sniffer pico_stdlib hardware_spi hardware_adc hardware_gpio)
pico_enable_stdio_usb(rfid_sniffer 1)
pico_enable_stdio_uart(rfid_sniffer 0)
pico_add_extra_outputs(rfid_sniffer)
