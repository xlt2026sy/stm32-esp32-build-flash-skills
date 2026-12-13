# STM32 工具链自检（doctor）

从「写代码」到「烧进芯片」这条链路上，**先用一条命令问清楚：这台机器到底缺什么。**

## 用法

    python doctor.py            # 人类可读（默认两套都查）
python doctor.py --target stm32
    python doctor.py --probe    # 额外检查 ST-Link 有没有插着
    python doctor.py --json     # 机器可读，给 agent / CI 用
    python doctor.py --compile-only

Windows 上也可以直接双击 `doctor.bat`（会自动找 python 或 py 启动器）。

退出码：`0` = 必需项齐全；`1` = 有缺失。

## 它检查什么

| 环节 | 工具 | 必须？ |
|---|---|---|
| 编译器 | armclang(Keil MDK) / arm-none-eabi-gcc | 二选一 |
| 构建 | CMake + Ninja（或 GNU make） | 必须 |
| 备用构建 | Keil UV4 命令行 | 可选 |
| 烧写 | pyocd / OpenOCD / STM32CubeProgrammer | 三选一 |
| 器件包 | Keil STM32F1xx_DFP | 可选 |
| 其它 | git | 可选 |
| 连接 | ST-Link 探针（`--probe`） | 运行时才查 |

## 设计原则

1. **先探测，不猜。** 先查 PATH，再扫常见安装目录；查不到就明说「没有」，不会假装有。
2. **分组 any-of。** 编译器、烧写器都是「有一组里任意一个就行」，不会因为少了 OpenOCD 就判定不可用。
3. **缺什么直接给下载地址**，每条附一行安装提示（比如 pyocd 要补 colorama、DFP 目录别指到 .pack 文件）。
4. **不写死本机路径。** 只把常见的安装位置当候选，找到就用，找不到就报缺。

## 已知局限

- 只覆盖 Windows（Keil/armclang 仅 Windows）；Linux/macOS 走 arm-none-eabi-gcc 时，PATH 里能找到就认。
- 版本号只取输出第一行，够用来判断「装没装、大概哪个版本」，不做严格版本比对。
- 路径扫描是固定候选列表，装在非常规目录时会报缺失——把路径加进 `doctor.py` 的 `globs` 即可。
