# STM32 / ESP32 构建与烧写 Skill 合集

给 AI agent（也给人）用的两套固件构建烧写流程。核心不是"命令怎么敲"，
而是**每一步怎么证明它真的成了**。

大多数嵌入式文档停在"命令跑完、退出码 0"。这里每条结论都要求一个物证：

| 想确认 | STM32 | ESP32 |
|---|---|---|
| 构建干净 | 0 Error(s) / 0 warning | `warning:` 与 `error:` 计数均为 0 |
| 镜像位置对 | **回读 0x08000000 首字** | `CONFIG_IDF_TARGET` + 分区表偏移 |
| 烧写成功 | `programmed N bytes` + 回读一致 | `Wrote N bytes` + `Hash of data verified` |
| 程序真在跑 | 影子内存 magic + seq 递增 | 串口 banner 的 rst 原因 + compile time |

## 包含什么

### `skills/stm32-cmake-armclang-pyocd`

ARM Cortex-M（以 STM32F103 为例）的命令行构建与烧写。

- **两条编译路线**：armclang（Keil MDK）/ arm-none-eabi-gcc；
- **三条烧写路线**：pyocd / OpenOCD / STM32CubeProgrammer；
- 关键坑：链接规则写进 toolchain 文件会被静默丢弃、hex 基址不对、
  pyocd 烧完目标留在 halt、向量表没补到用到的 IRQ、裸机不走 `__main` 时 `.data/.bss` 不初始化；
- 附带一个已实机验证的 GCC 模板（`templates-f103c8t6/`）。

### `skills/esp32-idf-build-flash`

ESP-IDF（idf.py）的构建、烧写与启动日志判读。

- 构建判据只看日志计数，不看退出码；
- 芯片型号选错不会在构建阶段暴露（`This chip is ESP32-S3, not ESP32` 要等烧写才报）；
- 串口是独占资源；USB-Serial/JTAG 烧写必须降速到 115200；
- 实测踩到过 ccache 包装导致的 `internal compiler error: Segmentation fault`。

## 自带 doctor 自检

两个 skill 各带一份 `doctor.py`（同一个文件，支持 `--target`）。
先探清楚机器上到底装了什么，再决定走哪条路线：

```
python skills/stm32-cmake-armclang-pyocd/doctor.py --target stm32 --probe
python skills/esp32-idf-build-flash/doctor.py --target esp32 --probe
python skills/esp32-idf-build-flash/doctor.py --target all --json
```

退出码 `0` = 所需工具齐全；`1` = 有缺项，缺失项会附下载地址。
它只探测、不安装——自动装会引入网络、权限和版本冲突，
还可能在别人机器上留下半装状态。

## 安装

```bash
# DeepSeek Harness / Claude Code 类 agent 的 skills 目录
cp -r skills/* ~/.dsh/skills/
```

每个 skill 目录是自包含的：`SKILL.md` + `doctor.py` + `README.md`（STM32 另带 `templates-*`）。

## 已验证环境

| | STM32 | ESP32 |
|---|---|---|
| 芯片 | STM32F103C8T6 | ESP32-S3（2 MB Flash，USB-Serial/JTAG） |
| 工具链 | armclang (MDK) + GNU Tools for STM32 13.3.1 | ESP-IDF v5.4.4，xtensa-esp-elf 14.2.0 |
| 烧写 | pyocd 0.46 + STM32F1xx_DFP 2.4.1 | esptool v4.11.0 |
| 验证 | 两条编译路线各自出镜像 → 烧写 → 影子内存 seq 递增 | 构建 0 warning/0 error → 三段 Wrote + Hash verified → `Hello world!` |

## 说明

这两个 skill 来自真实的调试过程，坑都是踩出来的、验证过的；
文档里没验证的部分会明确标出来，不冒充"已验证"。

---

## English summary

Two agent skills for building and flashing bare-metal firmware from the command line:

- **`stm32-cmake-armclang-pyocd`** — ARM Cortex-M. Two compiler routes (armclang/Keil MDK,
  arm-none-eabi-gcc) and three flasher routes (pyocd, OpenOCD, STM32CubeProgrammer).
  Covers the classic traps: link rules silently dropped from the CMake toolchain file,
  hex loaded at the wrong base address, pyocd leaving the core halted, an undersized
  vector table, and `.data/.bss` not initialized when startup bypasses `__main`.
- **`esp32-idf-build-flash`** — ESP-IDF. Build/flash/monitor go through evidence gates
  (`warning:`/`error:` counts, `Wrote N bytes` + `Hash of data verified`, boot banner
  with reset reason and compile time). Includes the chip-mismatch trap that only
  surfaces at flash time, serial-port exclusivity, and a real `internal compiler error`
  caused by ccache.

Each skill ships a `doctor.py` that probes the toolchain (with `--target stm32|esp32|all`)
and prints download links for whatever is missing. It checks, it does not install.

## License

MIT
