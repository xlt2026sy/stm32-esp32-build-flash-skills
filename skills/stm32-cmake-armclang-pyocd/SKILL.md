---
name: stm32-cmake-armclang-pyocd
description: 给 STM32（ARM Cortex-M）命令行构建并烧写固件时用 —— 需要脱离 IDE 全自动构建烧写、Keil 工程要命令行编译、或遇到 hex 起始地址不对、pyocd 报 target 不认识、烧完程序不跑、调试器一直 halt、CMake 链接规则不生效时。覆盖 arm-none-eabi-gcc 与 armclang 两条编译路线、pyocd / OpenOCD / STM32CubeProgrammer 三条烧写路线。
---

# STM32：命令行构建与烧写（CMake + armclang/gcc → pyocd/OpenOCD）

三条原则，缺一条就会把"看起来成功"当成"真的成功"：

1. **构建成功 ≠ 镜像正确。** 链接器可能静默用了默认布局，hex 落在 0x00008000 而不是 0x08000000。
2. **烧写成功 ≠ 程序在跑。** pyocd flash 之后目标可能仍停在 halt，回读会看到计数器不动，被误判成"程序卡死"。
3. **先探测再动手。** 不假设机器上有什么工具、什么路径。

## 适用条件

- 需要命令行全自动构建 + 烧写（不点 IDE、不依赖一次性打开 .uvprojx）。
- Windows 最常见（Keil/armclang 只在 Windows），Linux/macOS 走 arm-none-eabi-gcc 同样适用。
- 不适用：只想要 IDE 体验、且工程本身能在 Keil/IAR 里正常构建的情况。

## 第 0 步：自检（不要凭记忆判断装了什么）

本目录带一个自检脚本，先跑它：

```
python doctor.py                 # 人看
python doctor.py --probe         # 顺带确认调试器插着
python doctor.py --json          # 给 agent 解析
python doctor.py --compile-only
```

退出码 0 = 所需工具齐全，1 = 有缺项，脚本会直接给出下载地址。

判读规则：

- **编译器组 any-of**：armclang 或 arm-none-eabi-gcc，有一个就行。
- **烧写器组 any-of**：pyocd / OpenOCD / STM32CubeProgrammer，有一个就行。
- **构建工具**：CMake + Ninja 必须都在。PATH 里没有不代表没装，脚本会扫常见安装位置。
- 缺的是"可选"项就不用管，别为了凑齐去装一堆用不上的东西。

## 路线选择

| 场景 | 编译 | 烧写 |
|---|---|---|
| 有 Keil MDK、无 GNU 工具链 | armclang + armlink + fromelf | pyocd（--pack 指 DFP） |
| 想零授权、跨平台 | arm-none-eabi-gcc + ld | OpenOCD 或 STM32CubeProgrammer |
| 有现成 .uvprojx，只想命令行编 | UV4.exe -b xxx.uvprojx -j0 -o build.log | 任意 |

三条路线可以混搭，最终烧进去的都是同一份 Flash 字节。

## 第 1 步：构建

### 1a. CMake 路线（armclang）

toolchain 文件只管编译器，**不要**在里面放链接规则（原因见坑 1）：

```cmake
set(CMAKE_SYSTEM_NAME Generic)
set(CMAKE_SYSTEM_PROCESSOR cortex-m3)
set(CMAKE_C_COMPILER   "${ARMCLANG_DIR}/armclang.exe")
set(CMAKE_ASM_COMPILER "${ARMCLANG_DIR}/armasm.exe")
set(CMAKE_AR           "${ARMCLANG_DIR}/armar.exe")
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)
set(CMAKE_C_FLAGS_INIT "--target=arm-arm-none-eabi -mcpu=cortex-m3 -mfloat-abi=soft -mthumb")
set(CMAKE_EXECUTABLE_SUFFIX ".axf")
```

链接规则写在 **CMakeLists.txt 里，且必须在 project() 之后**：

```cmake
set(CMAKE_C_LINK_EXECUTABLE
    "${ARMCLANG_DIR}/armlink.exe --cpu=Cortex-M3 --scatter=${CMAKE_CURRENT_SOURCE_DIR}/fw.sct <OBJECTS> --output=<TARGET> --map")

add_executable(Fw main.c startup.c)          # 加源文件必须重新跑 cmake 配置

add_custom_command(TARGET Fw POST_BUILD
    COMMAND "${ARMCLANG_DIR}/fromelf.exe" --i32combined
            --output="${CMAKE_CURRENT_BINARY_DIR}/Fw.hex"
            "${CMAKE_CURRENT_BINARY_DIR}/Fw.axf")
```

注：路径含空格时，CMake 里要用转义引号把整个可执行文件路径包起来，否则 armlink 会把参数当文件名。

### 1b. CMake 路线（arm-none-eabi-gcc）

**本段已在 STM32F103C8T6 实机验证**：配置 → 编译 → 烧写 → 影子内存 seq 递增（2026-12-13，GNU Tools for STM32 13.3.1）。

toolchain 文件：

```cmake
set(CMAKE_SYSTEM_NAME Generic)
set(CMAKE_SYSTEM_PROCESSOR cortex-m3)
set(CMAKE_C_COMPILER   "${GCC_DIR}/arm-none-eabi-gcc.exe")
set(CMAKE_ASM_COMPILER "${GCC_DIR}/arm-none-eabi-gcc.exe")
set(CMAKE_OBJCOPY      "${GCC_DIR}/arm-none-eabi-objcopy.exe")
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)
set(CMAKE_C_FLAGS_INIT "-mcpu=cortex-m3 -mthumb")
```

CMakeLists（注意 -nostartfiles 必须和 ENTRY(Reset_Handler) 配套）：

```cmake
target_compile_options(Fw PRIVATE -mcpu=cortex-m3 -mthumb -O2 -Wall -ffunction-sections -fdata-sections)
target_link_options(Fw PRIVATE -mcpu=cortex-m3 -mthumb
    -T${CMAKE_CURRENT_SOURCE_DIR}/fw.ld
    -Wl,--gc-sections
    -Wl,-Map=${CMAKE_CURRENT_BINARY_DIR}/Fw.map
    -nostartfiles
    --specs=nosys.specs)

add_custom_command(TARGET Fw POST_BUILD
    COMMAND ${CMAKE_OBJCOPY} -O ihex ${CMAKE_CURRENT_BINARY_DIR}/Fw.elf ${CMAKE_CURRENT_BINARY_DIR}/Fw.hex)
```

链接脚本要点（fw.ld）：

```
ENTRY(Reset_Handler)

MEMORY
{
  FLASH (rx)  : ORIGIN = 0x08000000, LENGTH = 64K
  RAM   (rwx) : ORIGIN = 0x20000000, LENGTH = 20K
}

SECTIONS
{
  .text :
  {
    KEEP(*(RESET))          /* 向量表必须在 Flash 最开头，KEEP 防止被 gc-sections 丢掉 */
    *(.text*)
    *(.rodata*)
    . = ALIGN(4);
  } > FLASH

  .data : { *(.data*) . = ALIGN(4); } > RAM AT > FLASH
  .bss (NOLOAD) : { *(.bss*) *(COMMON) . = ALIGN(4); } > RAM

  /* 诊断窗口：固定地址、不进镜像。少了 NOLOAD 会被算进体积或覆盖到别处 */
  .shadow 0x20004000 (NOLOAD) : { *(.shadow) } > RAM

  .ARM.exidx : { *(.ARM.exidx*) } > FLASH
}
```

构建后立刻核对（不核对就等于没验证）：

```
head -3 Fw.hex                                  # 第一行必须是 :020000040800F2
arm-none-eabi-size Fw.elf                       # text/data/bss 是否合理
arm-none-eabi-nm Fw.elf | grep -E "g_vectors|Reset_Handler"   # 向量表在 0x08000000
```

### 1c. Keil 命令行路线

```
UV4.exe -b project.uvprojx -j0 -o build.log
```

- -j0 不弹窗、不交互；-b 是批处理构建。
- **退出码不可靠**，必须解析 build.log：出现 0 Error(s) 才算过。
- 常见失败：AC5 缺失、Legacy Pack（RTX）报错（见坑 5）。

## 第 2 步：验证产物（构建"成功"之后必须做）

查 hex 的扩展地址记录：

```
:020000040800F2   <- 基址 = 0x08000000，正确
:020000040000FA   <- 基址 = 0x00000000，链接脚本没生效，烧进去必跑飞
```

同时看：

- 体积是否在 Flash 容量内（F103C8T6 = 64 KB）；
- 链接器 map 里 Load Region 基址是不是 0x08000000；
- 有没有意外的章节被丢弃。

scatter / linker script 要把向量表钉在 Flash 起始（armlink 为例）：

```
LR_IROM1 0x08000000 0x00010000  {
  ER_IROM1 0x08000000 0x00010000  {
    *.o (RESET, +First)
    *(InRoot$$Sections)
    .ANY (+RO)
  }
  RW_IRAM1 0x20000000 0x00003C00  { .ANY (+RW +ZI) }
  ER_SHADOW 0x20004000 UNINIT 0x00000200 { *(.shadow) }   ; 诊断窗口，见第 4 步
}
```

## 第 3 步：烧写

### pyocd（推荐，配置最少）

```
pyocd flash --pack <DFP目录> -t stm32f103c8 build/Fw.hex
```

- --pack 两种写法都行：**DFP 目录**（如 .../PACK/Keil/STM32F1xx_DFP/2.4.1）或打包好的 .pack 文件。
  指到 STM32F1xx_DFP 的上一层会报 target 不认识。
- 内置 target 表不全（有 stm32f103rc 未必有 stm32f103c8）。缺的时候用 --pack 补，
  **不要拿相近型号顶替**：rc 是高密度 2 KB 页，c8 是中密度 1 KB 页，页大小错了 Flash 会写坏。
- 成功判据：日志里 programmed N bytes (M pages)，N 与镜像长度对得上；
  N 远小于预期说明 hex 本身就短了。

### OpenOCD / CubeProgrammer

```
openocd -f interface/stlink.cfg -f target/stm32f1x.cfg -c "program Fw.hex verify reset exit"
STM32_Programmer_CLI -c port=SWD -w Fw.hex -v -rst
```

## 第 4 步：验证"真的在跑"（最容易被跳过）

**烧写 + 复位 ≠ 程序在跑。** pyocd 烧完常常把核心留在 halt，此时回读 RAM 看到计数器为 0，
会得出"程序卡死"的错误结论。

做法：固件里留一块 **UNINIT 影子内存**（放在 scatter 的 UNINIT 区，地址固定）：

```c
typedef struct {
    volatile uint32_t magic;    /* 0x1D110001 */
    volatile uint32_t seq;      /* 主循环计数 */
    volatile uint32_t ok, err;
    volatile int32_t  last_err;
} shadow_t;

__attribute__((section(".shadow"), used)) volatile shadow_t g_shadow;
```

回读：

```
pyocd cmd --pack <DFP目录> -t stm32f103c8 -c "read32 0x20004000 8" -c "go"
```

**末尾的 -c "go" 不能省**，否则目标停在 halt，下次读到的是冻结值。

判读：

- magic 对、seq 在涨 → 程序在跑；
- magic 对、seq 不动 → 要么刚烧完还没 go，要么真卡在死循环；
- magic 全 0 → 根本没进 main，先怀疑 hex 基址和向量表。

## 第 5 步：失败排查顺序

编译过、烧写"成功"、但功能不对时，按这个顺序查，不要跳步：

1. hex 基址是不是 0x08000000（第 2 步）；
2. 回读 0x08000000 头两字 = 初始 MSP(0x2000xxxx) + Reset_Handler(0x0800xxxx，最低位为 1)；
3. 向量表够不够长 —— 用了外设中断（如 USART1 是 IRQ37），表必须覆盖到那个位置（见坑 6）；
4. 影子内存里 magic/seq 有没有动；
5. 最后再用逻辑分析仪/示波器看引脚。

## 已知坑

1. **CMAKE_C_LINK_EXECUTABLE 写进 toolchain 文件会被静默丢弃。** 构建照样"成功"、hex 照样生成，
   但镜像落在 0x00008000，烧进去直接跑飞。必须写在 CMakeLists.txt 的 project() 之后。
   **这是最隐蔽的一个坑。**
2. **改过 CMakeLists 后编译选项可能没生效。** build.ninja 是配置时生成的，缓存很旧时不会自动刷新。
   症状：CMakeLists 里加了 -O2，实际编译命令里没有。处理：cmake --fresh -S . -B build，或删掉 build 目录重配。
3. **pyocd 0.4x 跑 flash/cmd 可能缺 colorama**，报 ImportError 就 pip install colorama。
4. **pyocd cmd 末尾不加 -c "go"**，目标留在 halt，会被误读成"程序卡死、计数不涨"。
5. **Keil 自带例程不能直接改造成新工程。** 它带 RTX 的 RTE 段，缺 Legacy Pack 会报
   uses RTOS support that is part of a Legacy Pack 并中止构建。
6. **向量表必须补全到用到的最高 IRQ。** 只写 16 个内核异常、随后开了外设中断，
   中断向量取到表外 → 跳飞。用了 USART1(IRQ37) 就要有 16+38 项。
7. **裸机不走 __main 时 .data/.bss 不会初始化。** 启动文件直接跳 main 必须自己在开头清零/赋初值，
   否则全局变量是上电残值；.bss 里的数组不清就拿去做显存会随机花屏。
   同理 HAL 依赖的 uwTickFreq 等也不会被初始化，SysTick 起不来会连锁死锁。
8. **halt 期间不要用 IDR 判断引脚/总线状态。** 会打断正在进行的传输（I2C/单总线），读到假低电平。
9. **CMSIS 头文件在 <Keil>/ARM/CMSIS/<ver>/CMSIS/Core/Include**，不在 ARM/PACK/ARM/CMSIS。
10. **MSYS bash 下调 Windows 程序，timeout 会解析到 Windows 的 timeout.exe**，用法不同，别拿它限时。
11. **pip 从 pythonhosted 下大 wheel 容易 SSL EOF**，换国内镜像源。
12. **cmd //c 的嵌套引号会吃掉参数**，调 UV4/armclang 一律直接从 shell exec。
13. **GCC 路线：-nostartfiles 但不给 ENTRY(Reset_Handler)**，入口会落到 _start，
    表现为链接报未定义符号、或镜像烧进去不跑。两个必须成对出现。
14. **GCC 链接脚本里诊断段必须 (NOLOAD) + 显式地址。** 少了 NOLOAD 会被算进镜像体积，
    或在 RAM 里与 .bss 重叠；显式地址则保证 pyocd read32 能固定读到。
15. **PATH 里没有 Ninja 时 CMake 配置直接失败**，报 unable to find a build program corresponding to Ninja。
    显式 -DCMAKE_MAKE_PROGRAM=<ninja 的完整路径> 即可；之后 --build 用的是配置时缓存的路径，不用重复给。

## 自检清单

- [ ] doctor.py 退出码为 0（或只剩可选缺失）？
- [ ] hex 扩展地址记录是 040800 而不是 040000？
- [ ] 链接 map 的 Load Region 基址 = 0x08000000？
- [ ] 回读 0x08000000 头两字与 hex 前两字一致？
- [ ] 烧写日志 programmed N bytes 与镜像长度相符、页大小与芯片密度相符？
- [ ] 回读影子内存 magic 正确且 seq 在增长？
- [ ] 用到的外设 IRQ 都在向量表范围内？

## 已验证环境

| 项 | 值 |
|---|---|
| 芯片 | STM32F103C8T6（中密度，64 KB Flash / 20 KB RAM，1 KB 页）|
| 探针 | ST-Link V2（SWD） |
| 编译 A | Keil MDK armclang（Community 版）+ armlink + fromelf |
| 编译 B | GNU Tools for STM32 13.3.1（arm-none-eabi-gcc）+ ld |
| 构建 | CMake 3.30 + Ninja 1.12 |
| 烧写 | pyocd 0.46 + Keil STM32F1xx_DFP 2.4.1 目录 --pack |
| 验证方式 | 两条编译路线各自出镜像 → 烧写 → 回读影子内存 magic/seq 递增 |

## 与 ESP-IDF 路线的对应关系

| 环节 | ESP-IDF | STM32（本文） |
|---|---|---|
| 构建 | idf.py build | cmake --build / UV4 -b |
| 干净判据 | warning/error = 0 | 0 Error(s), 0 Warning(s) |
| 体积指纹 | bin 字节数 | map 的 Load Region / hex 长度 |
| 位置校验 | 无（链接脚本固定） | **回读 0x08000000 首字** |
| 烧写 | idf.py -p COMx flash | pyocd flash --pack |
| 烧写判据 | Wrote + Hash verified | programmed N bytes + 回读一致 |
| 运行确认 | 串口启动日志 | 影子内存 magic + seq 递增 |
