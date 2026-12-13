cmake_minimum_required(VERSION 3.20)
project(DHT11_GCC C ASM)

set(SRC ${CMAKE_CURRENT_SOURCE_DIR}/..)

add_executable(DHT11
    ${SRC}/main.c
    ${SRC}/oled.c
    ${SRC}/jw01.c
    ${SRC}/startup_f103.c
)

target_include_directories(DHT11 PRIVATE ${SRC})
target_compile_options(DHT11 PRIVATE -mcpu=cortex-m3 -mthumb -O2 -Wall
    -ffunction-sections -fdata-sections)
target_link_options(DHT11 PRIVATE
    -mcpu=cortex-m3 -mthumb
    -T${CMAKE_CURRENT_SOURCE_DIR}/f103.ld
    -Wl,--gc-sections
    -Wl,-Map=${CMAKE_CURRENT_BINARY_DIR}/DHT11.map
    -nostartfiles
    --specs=nosys.specs
)
set_target_properties(DHT11 PROPERTIES SUFFIX ".elf")

add_custom_command(TARGET DHT11 POST_BUILD
    COMMAND ${CMAKE_OBJCOPY} -O ihex
            ${CMAKE_CURRENT_BINARY_DIR}/DHT11.elf
            ${CMAKE_CURRENT_BINARY_DIR}/DHT11.hex)
