# Builds the RP2040 firmware (firmware/app) with the Pico SDK that ships in the PlatformIO package framework-arduinopico and the arm-none-eabi-gcc 12.3.1 of
# the PlatformIO package toolchain-gccarmnoneeabi. Output: firmware/app/build/rfid_sniffer.bin (+ .elf); load it with
#   python -m nfcwhisper flash firmware/app/build/rfid_sniffer.bin        (from tools/nfcwhisper; no BOOTSEL button needed)
# Needs cmake and ninja on PATH.
$ErrorActionPreference = 'Stop'
$pk = Join-Path $env:USERPROFILE '.platformio\packages'
$env:PICO_SDK_PATH       = Join-Path $pk 'framework-arduinopico\pico-sdk'
$env:PICO_TOOLCHAIN_PATH = Join-Path $pk 'toolchain-gccarmnoneeabi'
$app   = Join-Path $PSScriptRoot 'app'
$build = Join-Path $app 'build'
cmake -S $app -B $build -G Ninja -DPICO_BOARD=pico -DPICO_PLATFORM=rp2040 -DPICO_NO_PICOTOOL=1 -DCMAKE_BUILD_TYPE=Release
if ($LASTEXITCODE) { exit $LASTEXITCODE }
cmake --build $build
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$bin = Join-Path $build 'rfid_sniffer.bin'
if (-not (Test-Path $bin)) { throw "no $bin (pico_add_extra_outputs did not write a .bin)" }
"{0}: {1} bytes" -f $bin, (Get-Item $bin).Length
