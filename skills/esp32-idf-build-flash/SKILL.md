---
name: esp32-idf-build-flash
description: 用 ESP-IDF（idf.py）编译、烧写、抓启动日志时用 —— 需要确认「构建真的干净」「烧写真的进去了」「抓到了完整 banner」，或报 COM 口 PermissionError、芯片是 ESP32-S3 却按 ESP32 构建、构建体积和基线对不上、怀疑刚刷的固件没生效时。
---

# ESP-IDF：编译 / 烧写 / 抓日志的可信链路

三条原则：

1. **退出码不可信。** CMake/ninja 的返回码常被封装脚本吃掉，判据只认日志里的物证。
2. **构建成功 ≠ 目标芯片对。** 目标机型是配置项，和板上芯片不符时会一路构建成功，直到烧写才报错。
3. **烧写成功 ≠ 程序在跑。** 必须抓到带 rst 原因的完整启动 banner。

## 适用条件

- Windows / Linux / macOS 上的 ESP-IDF v4.x / v5.x 工程，走 idf.py。
- 不适用：Arduino-ESP32、ESP8266 的非 IDF 工具链、纯主机单测。

## 第 0 步：自检（别凭记忆判断装了什么）

```
python doctor.py --target esp32 --probe
```

输出包含：IDF 根目录、tools/idf.py、export 脚本、xtensa / riscv 交叉编译器、esptool、当前串口列表。
退出码 0 才继续。

## 第 1 步：构建

**每次新开 shell 都要先 export**，否则 idf.py 不在 PATH、工具链也找不到：

```bat
set "MSYSTEM="
call <IDF_PATH>\export.bat
idf.py build
```

```powershell
. <IDF_PATH>\export.ps1
idf.py build
```

判据（不要看 exit code，去日志里数）：

```
grep -c "warning:" build.log     # 必须 0
grep -c "error:"   build.log     # 必须 0
grep "Project build complete" build.log
```

体积指纹：

```
ls -l build/<app>.bin           # 与已知基线逐字节比较
```

同一份源码 + 同一份 sdkconfig，体积必须可复现；对不上就先查源码和配置，**不要烧**。

## 第 2 步：验证产物（烧之前）

- `build/flash_args` 里的偏移：bootloader 0x0（或 0x1000）/ 分区表 0x8000 / app 0x10000；
- `sdkconfig` 里的 `CONFIG_IDF_TARGET` **必须和板上芯片一致**（ESP32 / ESP32-S3 / ESP32-C3 …）；
- 改过分区表的话，必须**全量**重烧 bootloader + 分区表 + app，只烧 app 一定起不来；
- `.bin` 体积与 app 分区大小的关系（`check_sizes.py` 会在构建末尾打印剩余空间）。

## 第 3 步：烧写

```
idf.py -p COM8 flash
```

判据——日志里必须同时出现：

```
Wrote <N> bytes ... at 0x...
Hash of data verified
```

并且 **N 与第 1 步的 bin 体积一致**。只看到 Connecting... 或退出码 0 都不算数。

波特率：UART 转串口芯片（CP210x / CH340）可以 460800；
**ESP32-S3/C3 的原生 USB-Serial/JTAG 用 115200**，高速率会让 CDC 掉线（OSError 22）。

## 第 4 步：验证真的在跑（抓完整 banner）

```
idf.py -p COM8 monitor      # Ctrl+] 退出
```

脚本化抓包要点：**先打开串口、再打 RTS 复位脉冲**，反过来会漏掉 banner。

判据：日志里出现 `rst:0x1 (POWERON)` / `rst:0x3` 这类复位原因，以及 **compile time** 与固件标识，
并且 compile time 与本次构建时间一致 —— 这才证明「跑的是刚烧的那份」。

## 第 5 步：失败排查顺序

1. `sdkconfig` 的 target 与实物是否一致（报错会直说 `This chip is ESP32-S3, not ESP32`）；
2. 串口是不是被别的进程占着（monitor、串口助手、上一次没退出的 idf.py）；
3. 改过分区表却没有全量重烧；
4. 波特率对不上（USB-JTAG 必须 115200）；
5. 体积和基线差太多 → 先别烧，回头查源码/配置；
6. 以上都对还起不来，才去看 panic 栈。

## 已知坑

1. **封装脚本的退出码会骗人。** 有脚本把 idf.py 输出重定向进自己的 log、再用 echo 打 errorlevel，
   实测出现过返回 0 而实际报 Could not open COM10。判据只能是日志里的 Wrote / Hash。
2. **idf.py flash 内部会先跑 ninja。** 同时有别的构建在跑时 lib*.a 会被写成半截，
   报 ranlib: No such file 这类假错误。**同一时刻只允许一个构建进程。**
3. **串口是独占资源。** 抓包占着口，烧写就报 could not open port / PermissionError(13)。
   而且任务管理器里进程名未必是 python，用 WMI 查命令行才抓得准。
4. **改 sdkconfig.defaults 对已存在的 sdkconfig 不生效**（已存在的值优先）。
   要生效：备份 → 删 sdkconfig → 重建；且 `CONFIG_IDF_TARGET` 必须写在 defaults 里，否则会回落成 esp32。
5. **分区表变更必须全量重烧。** 只烧 app 一定起不来。
6. **USB Serial/JTAG 与 JTAG 共用同一个口**（ESP32-S3/C3），不能同时用；
   打断点还会破坏毫秒级时序、触发看门狗。
7. **原生 USB-Serial/JTAG 烧写要降波特率**，esptool stub 切 460800 会掉线。
8. **MSYS2 bash 下调 export.bat 会被 MSYSTEM 挡**，先在包装脚本里 `set "MSYSTEM="` 再 call。
9. **目标芯片选错不会在构建阶段暴露。** 按 esp32 构建、板子是 ESP32-S3 时，
   构建照样 0 error、bin 照样生成，直到烧写才报 This chip is ESP32-S3, not ESP32。
   切目标用 `idf.py set-target esp32s3`（会清掉 sdkconfig 并全量重建）。
10. **机器上可能有一堆虚拟串口。** 蓝牙链路的 COM4/COM5 和 USB 串口会同时出现在
    `[System.IO.Ports.SerialPort]::GetPortNames()` 里；靠 `Get-CimInstance Win32_SerialPort`
    的设备名区分（USB 串行设备 / USB-SERIAL CH340 / Silicon Labs CP210x）。选错口表现为连接超时。
11. **PowerShell 5.1 读无 BOM 的 .ps1 会按 GBK 解码**，脚本含中文就解析失败。
    诊断脚本用纯 ASCII，或存成带 BOM 的 UTF-8。
12. **`internal compiler error: Segmentation fault` 不是代码错。** 实测在 Windows 上
    经 ccache 包装的 xtensa-gcc 编 esp_lcd_panel_rgb.c 时崩溃。先设 `IDF_CCACHE_ENABLE=0`
    重试，仍崩再查编译器安装（换版本 / 重跑 install.bat）。别去改源码。

## 自检清单

- [ ] `doctor.py --target esp32 --probe` 退出码 0？
- [ ] 日志里 warning / error 计数都是 0、有 Project build complete？
- [ ] `CONFIG_IDF_TARGET` 和板上芯片一致？
- [ ] bin 体积等于基线？
- [ ] 烧写日志同时有 Wrote N bytes 和 Hash of data verified，且 N 等于 bin 体积？
- [ ] 抓到的日志含 rst 原因与 compile time，且时间与本次构建一致？
- [ ] 改过分区表的话，是否全量重烧了 bootloader + 分区表 + app？

## 已验证环境

| 项 | 值 |
|---|---|
| 芯片 | ESP32-S3（chip rev v0.2，2 MB Flash，USB-Serial/JTAG） |
| IDF | ESP-IDF v5.4.4 |
| 编译器 | xtensa-esp-elf 14.2.0（esp-14.2.0_20260121） |
| esptool | v4.11.0 |
| 串口 | COM8（设备名 USB 串行设备；COM4/COM5 是蓝牙虚拟串口，选错会超时） |
| 验证 | hello_world 全链路：构建 0 warning / 0 error → 烧写 Wrote 20928 B@0x0 + 3072 B@0x8000 + 190192 B@0x10000，三段 Hash of data verified → 启动 rst:0x15、compile time 23:30:15、app_main 打印 Hello world! |
| 备注 | 首次构建在 ccache 包装下报 internal compiler error（Segmentation fault），`IDF_CCACHE_ENABLE=0` 后构建通过 |

## 与 STM32 路线的对应关系

| 环节 | STM32（armclang/gcc） | ESP32（本文） |
|---|---|---|
| 构建 | cmake --build / UV4 -b | idf.py build |
| 干净判据 | 0 Error(s) / 0 warning | warning: 与 error: 计数为 0 |
| 体积指纹 | map 的 Load Region / hex 长度 | bin 字节数 |
| 位置校验 | **回读 0x08000000 首字** | **CONFIG_IDF_TARGET + 分区表偏移** |
| 烧写 | pyocd flash --pack | idf.py -p COMx flash |
| 烧写判据 | programmed N bytes + 回读一致 | Wrote N bytes + Hash of data verified |
| 运行确认 | 影子内存 magic + seq 递增 | 串口 banner 的 rst 原因 + compile time |
| 独占资源 | SWD 调试器 | 串口 |
