# Firmware for both boards (STM32F072C8T6). Needs arm-none-eabi-gcc; no other libraries.
#
#   make                 build build/array.bin and build/detector.bin
#   make flash-array     program over SWD with an ST-Link (st-flash)
#   make dfu-array       program over USB: send DFU (or hold BOOT while plugging in), then this
#   (same for detector)

CC = arm-none-eabi-gcc
OBJCOPY = arm-none-eabi-objcopy
SIZE = arm-none-eabi-size

CFLAGS = -mcpu=cortex-m0 -mthumb -Os -g -std=c11 -ffreestanding -fno-builtin -ffunction-sections \
         -fdata-sections -Wall -Wextra -Werror -Wno-unused-parameter -Icommon
LDFLAGS = -mcpu=cortex-m0 -mthumb -nostdlib -nostartfiles -Wl,--gc-sections -Tcommon/stm32f072c8.ld \
          -Wl,--no-warn-rwx-segments
LIBS = -lgcc

COMMON = common/startup.c common/system.c common/usb_cdc.c common/cli.c
ARRAY = $(COMMON) array/main.c array/adf4351.c array/pe44820.c array/stepper.c
DETECTOR = $(COMMON) detector/main.c

all: build/array.bin build/detector.bin

build/array.elf: $(ARRAY) $(wildcard common/*.h array/*.h) | build
	$(CC) $(CFLAGS) -Iarray $(LDFLAGS) $(ARRAY) $(LIBS) -Wl,-Map=build/array.map -o $@
	$(SIZE) $@

build/detector.elf: $(DETECTOR) $(wildcard common/*.h) | build
	$(CC) $(CFLAGS) $(LDFLAGS) $(DETECTOR) $(LIBS) -Wl,-Map=build/detector.map -o $@
	$(SIZE) $@

build/%.bin: build/%.elf
	$(OBJCOPY) -O binary $< $@

build:
	mkdir -p build

flash-%: build/%.bin
	st-flash --reset write $< 0x08000000

dfu-%: build/%.bin
	dfu-util -d 0483:df11 -a 0 -s 0x08000000:leave -D $<

clean:
	rm -rf build

.PHONY: all clean
