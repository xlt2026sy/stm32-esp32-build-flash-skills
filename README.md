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

## 怎么用

### 0. 先搞清楚 skill 是什么

一个 skill = **一个目录 + 里面的 `SKILL.md`**。

agent 启动时扫描 skills 目录，只把每个 `SKILL.md` 开头的 `name` 和 `description` 放进目录；
只有当你说的话命中描述时，agent 才会把全文加载进上下文。所以**描述写得准不准，决定它会不会被用上**。

每个目录里还有：

- `doctor.py`：工具链自检脚本（纯 Python 3 标准库，无第三方依赖）；
- `README.md`：该 skill 自己的说明；
- `templates-*/`（仅 STM32）：可直接改的构建模板。

### 1. 装进 agent（推荐）

```bash
git clone https://github.com/xlt2026sy/stm32-esp32-build-flash-skills.git
cp -r stm32-esp32-build-flash-skills/skills/* ~/.dsh/skills/
```

目录对应关系：

| 你的 agent | 放这里 |
|---|---|
| DeepSeek Harness | `~/.dsh/skills/<skill-name>/`（本仓库作者实测） |
| Claude Code 类 | `~/.claude/skills/<skill-name>/` |
| 其它 | 查它的文档里 skills 搜索路径，整个目录拷进去即可 |

**目录名就是 skill 名**，不要改名；子目录（`templates-*`）要一起带过去。

装完确认一下：

```bash
ls ~/.dsh/skills/
# 应该看到 stm32-cmake-armclang-pyocd/ 和 esp32-idf-build-flash/
```

### 2. 装完第一件事：检测环境（别跳）

**在动任何工程之前，先跑 doctor 把机器摸清楚。** 不知道装了什么就开始敲命令，
后面每个报错都会是假的：可能是路径不对、可能是工具没装、也可能只是没 export。

**在哪儿跑？** 就是普通的终端窗口，不需要 IDE、不需要在 agent 里：

- Windows：开始菜单搜「终端」/「PowerShell」，或 VS Code 里的终端面板；
- Linux / macOS：任意 Terminal。

下面是三套写法，挑你系统那一份照抄（`~` 只在 bash / PowerShell 里能展开，**cmd 里不行**）：

```powershell
# Windows PowerShell（推荐）
python "$env:USERPROFILE\.dsh\skills\stm32-cmake-armclang-pyocd\doctor.py" --target all --probe
```

```bat
# Windows cmd.exe —— 必须用 %USERPROFILE%，~ 在这里不展开
python "%USERPROFILE%\.dsh\skills\stm32-cmake-armclang-pyocd\doctor.py" --target all --probe
```

```bash
# Git Bash / WSL / Linux / macOS
python ~/.dsh/skills/stm32-cmake-armclang-pyocd/doctor.py --target all --probe
```

只查一条链路、或要机器可读输出时，换参数即可：

```bash
# 只查 STM32 或只查 ESP32
python <上面那条路径> --target stm32 --probe
python <上面那条路径> --target esp32 --probe

# 给脚本 / agent 解析
python <上面那条路径> --target all --json
```

> `python` 找不到时试试 `py` 或 `py -3`（Windows 上这两种装法都很常见）。

> 没把 skill 装到 skills 目录也能跑：`git clone` 下来后直接
> `python stm32-esp32-build-flash-skills/skills/stm32-cmake-armclang-pyocd/doctor.py --target all --probe`。

判读：

- 退出码 `0` = 所需工具齐全，可以直接进第 3 步；
- 退出码 `1` = 有缺项。**缺的每一项都附了下载地址和一行安装提示**，照着装即可；
- 标了「可选」的可以不管——别为了凑齐去装一堆用不上的东西；
- `--probe` 会额外确认调试器/串口在不在，报"没插"时先检查线，不是软件问题。

它**只探测、不安装**：自动装会引入网络、权限和版本冲突，还可能在别人机器上留下半装状态。

### 3. 然后按 SKILL.md 的顺序干活

1. 打开对应 `SKILL.md`，**从"第 0 步"开始按顺序走**，不要跳步；
2. 每一步都看它写的**判据**，不要只看命令有没有报错；
3. 出问题照「第 5 步：失败排查顺序」逐条排除；
4. 最后用文末的「自检清单」验收一遍。

### 4. 怎么触发它

装好之后两种方式：

- **自动**：说"STM32 烧完程序不跑""ESP-IDF 编译不干净""pyocd 报 target 不认识"这类话，
  命中 skill 描述就会自动加载；
- **点名**：直接说"用 `stm32-cmake-armclang-pyocd` 这个 skill"。

两个 skill 的描述特意用了不同的关键词（Cortex-M / armclang / pyocd vs ESP-IDF / idf.py / esptool），
避免互相误触发。

### 5. 不装 agent 也能用

`SKILL.md` 就是一份纯 Markdown 操作手册，直接用编辑器打开照着做；
`doctor.py` 也能脱离 agent 单独跑（第 2 步那几条命令照抄即可）。
里面每一步都写了"如果不对，看哪个判据"，不依赖任何 agent 能力。

### 6. 环境要求

- **Python 3**（跑 doctor.py）；
- 路径探测以 **Windows** 的常见安装位置为主（Keil、Espressif、Program Files 等），
  Linux/macOS 上只要工具在 `PATH` 里同样能识别；
- STM32 模板里的 `GCC_DIR` 是占位路径，用了要改成自己机器的；
- ESP32 部分需要先 `export.bat` / `export.ps1`，否则 `idf.py` 不在 PATH。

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

### How to use

A skill is a directory containing `SKILL.md`. Install by copying the skill folder into
your agent skills directory:

```bash
git clone https://github.com/xlt2026sy/stm32-esp32-build-flash-skills.git
cp -r stm32-esp32-build-flash-skills/skills/* ~/.dsh/skills/   # or ~/.claude/skills/
```

**Right after installing, run the bundled doctor** — before touching any project:

```bash
python ~/.dsh/skills/stm32-cmake-armclang-pyocd/doctor.py --target all --probe
```

Exit code `0` means the toolchain is complete; `1` means something is missing, and each
missing item is printed with a download link. `doctor.py` probes only — it never installs.

After that, open the matching `SKILL.md` and follow its steps from step 0, checking the
evidence gate described at every step. You can also use the skill purely as plain
documentation, or run `doctor.py` standalone without any agent.

## License

MIT
