# Pico SDK build. Built without errors or warnings on 2026-11-16 (nothing run on hardware): Pico SDK 2.2 (the copy in the PlatformIO package framework-arduinopico), xPack arm-none-eabi-gcc 12.3.1, CMake + Ninja,
# `cmake -S . -B <dir> -G Ninja -DPICO_BOARD=pico -DPICO_PLATFORM=rp2040 -DPICO_NO_PICOTOOL=1 -DCMAKE_BUILD_TYPE=Release` (PICO_SDK_PATH and PICO_TOOLCHAIN_PATH set; PICO_NO_PICOTOOL because picotool needs a host C++ compiler, so no .uf2 here).
# Result: text 386904 bytes (of which the 335064 byte bitstream), bss 23380 bytes.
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
add_executable(rfid_sniffer main.c fpga_if.c fpga_config.c ${CMAKE_CURRENT_BINARY_DIR}/fpga_rbf.c ../proto/proto.c ../agc/agc.c ../emu/emu.c ../emu/isodep.c ../usbproto/usbproto.c)
target_link_libraries(rfid_sniffer pico_stdlib hardware_spi hardware_adc hardware_gpio hardware_dma)
# USB identification (docs/usb-protocol.md): VID 0x2E8A (Raspberry Pi); the PID below is a PLACEHOLDER until the PID requested at https://github.com/raspberrypi/usb-pid is assigned
set(NFCWHISPER_USB_VID 0x2E8A CACHE STRING "USB vendor ID")
set(NFCWHISPER_USB_PID 0x119B CACHE STRING "USB product ID (requested from Raspberry Pi, not confirmed yet)")
target_compile_definitions(rfid_sniffer PRIVATE USBD_VID=${NFCWHISPER_USB_VID} USBD_PID=${NFCWHISPER_USB_PID} USBD_MANUFACTURER=\"NFCwhisper\" USBD_PRODUCT=\"NFCwhisper\"
    PICO_STDIO_USB_DEFAULT_CRLF=0)          # binary protocol on the CDC port: no CR/LF translation
pico_enable_stdio_usb(rfid_sniffer 1)
pico_enable_stdio_uart(rfid_sniffer 0)
pico_add_extra_outputs(rfid_sniffer)
