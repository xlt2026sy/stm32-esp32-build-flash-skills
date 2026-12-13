#!/usr/bin/env python3
"""嵌入式工具链自检 (doctor)

一次问清楚：这台机器能不能编译 + 烧写。
支持两条路线：
    --target stm32   Keil armclang / arm-none-eabi-gcc + pyocd / OpenOCD / CubeProgrammer
    --target esp32   ESP-IDF (idf.py) + esptool + 串口
    --target all     两套都查（默认）

用法：
    python doctor.py                 两套都查
    python doctor.py --target esp32
    python doctor.py --probe         额外检查调试器 / 串口
    python doctor.py --json

退出码：0 = 所需项齐全；1 = 有缺失。
"""

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

IS_WIN = os.name == "nt"
CREATE_NO_WINDOW = 0x08000000 if IS_WIN else 0
TIMEOUT = 6


def _run(cmd):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=TIMEOUT, creationflags=CREATE_NO_WINDOW,
                           text=True, errors="replace")
        out = (p.stdout or "").strip()
        return out.splitlines()[0][:120] if out else None
    except Exception:
        return None


def _first_match(patterns, dir_ok=False):
    for pat in patterns:
        for hit in sorted(glob.glob(pat), reverse=True):
            if os.path.isfile(hit) or (dir_ok and os.path.isdir(hit)):
                return hit
    return None


# ---------------------------------------------------------------- STM32
STM_TOOLS = [
    dict(key="armclang", name="armclang (Keil MDK)", kind="compile", group="compiler",
         required=True, optional=False,
         which=["armclang.exe", "armclang"],
         globs=[r"C:\Keil_v5\ARM\ARMCLANG\bin\armclang.exe",
                r"C:\Keil\ARM\ARMCLANG\bin\armclang.exe",
                r"D:\Keil\ARM\ARMCLANG\bin\armclang.exe",
                r"E:\Keil\ARM\ARMCLANG\bin\armclang.exe"],
         ver=["--version"],
         url="https://www.keil.com/download/product/",
         hint="MDK 需要授权；无授权就改用 arm-none-eabi-gcc"),

    dict(key="gcc", name="arm-none-eabi-gcc", kind="compile", group="compiler",
         required=False, optional=True,
         which=["arm-none-eabi-gcc.exe", "arm-none-eabi-gcc"],
         globs=[r"C:\Program Files (x86)\Arm GNU Toolchain arm-none-eabi\*\bin\arm-none-eabi-gcc.exe",
                r"C:\Program Files\Arm GNU Toolchain arm-none-eabi\*\bin\arm-none-eabi-gcc.exe",
                r"D:\DevEnv\*\GNU-tools-for-STM32\bin\arm-none-eabi-gcc.exe",
                r"D:\arm-gnu-toolchain*\bin\arm-none-eabi-gcc.exe"],
         ver=["--version"],
         url="https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads",
         hint="免费首选；选 Windows mingw-w64 的 zip 版，解压后把 bin 加进 PATH"),

    dict(key="cmake", name="CMake", kind="compile", group="build",
         required=True, optional=False,
         which=["cmake.exe", "cmake"],
         globs=[r"C:\Program Files\CMake\bin\cmake.exe",
                r"C:\Espressif\tools\cmake\*\bin\cmake.exe",
                r"D:\CMake\bin\cmake.exe"],
         ver=["--version"],
         url="https://cmake.org/download/",
         hint="装时勾选 Add CMake to the system PATH"),

    dict(key="ninja", name="Ninja", kind="compile", group="build",
         required=True, optional=False,
         which=["ninja.exe", "ninja"],
         globs=[r"C:\Espressif\tools\ninja\*\ninja.exe",
                r"C:\Program Files\Ninja\ninja.exe"],
         ver=["--version"],
         url="https://github.com/ninja-build/ninja/releases",
         hint="下 ninja-win.zip，解压出 ninja.exe 丢进 PATH"),

    dict(key="make", name="GNU make", kind="compile", group="build",
         required=False, optional=True,
         which=["make.exe", "make", "mingw32-make.exe"],
         globs=[r"C:\msys64\usr\bin\make.exe"],
         ver=["--version"],
         url="https://www.msys2.org/",
         hint="只在 gcc + Makefile 路线需要；CMake+Ninja 可以不要"),

    dict(key="uv4", name="Keil UV4 (命令行构建)", kind="compile", group="alt-build",
         required=False, optional=True, which=[],
         globs=[r"C:\Keil_v5\UV4\UV4.exe", r"C:\Keil\UV4\UV4.exe", r"D:\Keil\UV4\UV4.exe"],
         ver=None,
         url="https://www.keil.com/download/product/",
         hint="备用路线：UV4.exe -b project.uvprojx -j0 -o build.log"),

    dict(key="pyocd", name="pyocd", kind="flash", group="flasher",
         required=True, optional=False,
         which=["pyocd.exe", "pyocd"], globs=[], ver=["--version"],
         pymod="pyocd",
         url="https://pypi.org/project/pyocd/",
         hint="pip install pyocd；报 colorama 缺失就 pip install colorama"),

    dict(key="openocd", name="OpenOCD", kind="flash", group="flasher",
         required=False, optional=True,
         which=["openocd.exe", "openocd"],
         globs=[r"C:\xpack-openocd*\bin\openocd.exe",
                r"C:\Program Files\OpenOCD*\bin\openocd.exe"],
         ver=["--version"],
         url="https://github.com/xpack-dev-tools/openocd-xpack/releases",
         hint="pyocd 的替代品"),

    dict(key="stm32prog", name="STM32CubeProgrammer CLI", kind="flash", group="flasher",
         required=False, optional=True,
         which=["STM32_Programmer_CLI.exe"],
         globs=[r"C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe"],
         ver=["--version"],
         url="https://www.st.com/en/development-tools/stm32cubeprog.html",
         hint="ST 官方工具，也能烧 hex/bin"),

    dict(key="dfp", name="Keil DFP: STM32F1xx_DFP", kind="misc", group="pack",
         required=False, optional=True, which=[], dir_ok=True,
         globs=[r"C:\Keil_v5\ARM\PACK\Keil\STM32F1xx_DFP\*",
                r"D:\Keil\ARM\PACK\Keil\STM32F1xx_DFP\*"],
         ver=None,
         url="https://www.keil.arm.com/packs/",
         hint="pyocd --pack 指向这个目录（目录本身，不是 .pack 文件）"),

    dict(key="git", name="git", kind="misc", group="misc",
         required=False, optional=True,
         which=["git.exe", "git"], globs=[], ver=["--version"],
         url="https://git-scm.com/download/win",
         hint="发布到 GitHub / 拉别人的 skill 才需要"),
]

# ---------------------------------------------------------------- ESP32
ESP_TOOLS = [
    dict(key="idf", name="ESP-IDF (idf.py)", kind="esp-build", group="esp-idf",
         required=True, optional=False, which=[], globs=[], ver=None,
         url="https://docs.espressif.com/projects/esp-idf/en/latest/esp32/get-started/windows-setup.html",
         hint="装 ESP-IDF Tools Installer，或 git clone 后跑 install.bat"),

    dict(key="idfexport", name="export.bat / export.ps1", kind="esp-build", group="esp-idf",
         required=True, optional=False, which=[], globs=[], ver=None,
         url="", hint="每次新开 shell 必须先 export，否则 idf.py 不在 PATH、工具链找不到"),

    dict(key="xtensa", name="xtensa-esp-elf-gcc", kind="esp-build", group="esp-toolchain",
         required=True, optional=False, which=[], globs=[], ver=["--version"],
         url="https://docs.espressif.com/projects/esp-idf/en/latest/esp32/get-started/",
         hint="ESP32/S2/S3 用 xtensa；由 install.bat 自动装进 <Espressif>/tools"),

    dict(key="riscv", name="riscv32-esp-elf-gcc", kind="esp-build", group="esp-toolchain",
         required=False, optional=True, which=[], globs=[], ver=["--version"],
         url="https://docs.espressif.com/projects/esp-idf/en/latest/esp32c3/get-started/",
         hint="只有 C3/C6/H2 这类 RISC-V 目标才需要"),

    dict(key="esptool", name="esptool", kind="esp-flash", group="esp-flasher",
         required=True, optional=False, which=[], globs=[], ver=["version"],
         url="https://github.com/espressif/esptool",
         hint="IDF 自带一份在 python_env 里；也可 pip install esptool"),

    dict(key="idfpython", name="IDF python 环境 (python_env)", kind="esp-build", group="esp-idf",
         required=False, optional=True, which=[], globs=[], ver=None,
         url="", hint="Windows 安装器会在 <Espressif>/python_env 建 venv"),

    dict(key="espocd", name="openocd-esp32 (JTAG)", kind="esp-flash", group="esp-debug",
         required=False, optional=True, which=[], globs=[], ver=None,
         url="https://github.com/espressif/openocd-esp32",
         hint="只在用 JTAG 调试时需要；串口烧写用不到"),
]


def find_idf():
    env = os.environ.get("IDF_PATH", "").strip()
    if env and os.path.isdir(env):
        return env
    for pat in (r"C:\Espressif\frameworks\esp-idf-*",
                r"D:\Espressif\frameworks\esp-idf-*",
                r"C:\esp\esp-idf", r"D:\esp\esp-idf",
                os.path.expanduser("~/esp/esp-idf")):
        hits = sorted(glob.glob(pat), reverse=True)
        for h in hits:
            if os.path.isdir(h):
                return h
    return None


def fill_esp(tools):
    """ESP 的路径依赖 IDF 根目录，动态填 globs。"""
    idf = find_idf()
    esp_root = None
    if idf:
        esp_root = os.path.dirname(os.path.dirname(idf))   # <Espressif>
    for t in tools:
        k = t["key"]
        if k == "idf":
            t["found_override"] = os.path.isfile(os.path.join(idf, "tools", "idf.py")) if idf else False
            t["path_override"] = os.path.join(idf, "tools", "idf.py") if idf else ""
        elif k == "idfexport":
            p = os.path.join(idf, "export.bat") if idf else ""
            t["found_override"] = bool(p and os.path.isfile(p))
            t["path_override"] = p
        elif k == "xtensa":
            t["globs"] = [os.path.join(esp_root, r"tools\xtensa-esp-elf\*\xtensa-esp-elf\bin\xtensa-esp-elf-gcc.exe")] if esp_root else [r"C:\Espressif\tools\xtensa-esp-elf\*\xtensa-esp-elf\bin\xtensa-esp-elf-gcc.exe"]
        elif k == "riscv":
            t["globs"] = [os.path.join(esp_root, r"tools\riscv32-esp-elf\*\riscv32-esp-elf\bin\riscv32-esp-elf-gcc.exe")] if esp_root else [r"C:\Espressif\tools\riscv32-esp-elf\*\riscv32-esp-elf\bin\riscv32-esp-elf-gcc.exe"]
        elif k == "esptool":
            t["globs"] = [os.path.join(esp_root, r"python_env\*\Scripts\esptool.exe")] if esp_root else []
        elif k == "idfpython":
            t["globs"] = [os.path.join(esp_root, "python_env", "*")] if esp_root else []
            t["dir_ok"] = True
        elif k == "espocd":
            t["globs"] = [os.path.join(esp_root, r"tools\openocd-esp32\*\openocd-esp32\bin\openocd.exe")] if esp_root else []
    return idf


def check_one(t):
    found = t.get("path_override", "") if t.get("found_override") else None
    if not found:
        for w in t.get("which", []):
            found = shutil.which(w)
            if found:
                break
    if not found and t.get("globs"):
        found = _first_match(t["globs"], t.get("dir_ok", False))

    ver = None
    if found and t.get("ver"):
        exe = found
        if os.path.isdir(exe):
            ver = None
        else:
            ver = _run([exe] + t["ver"])

    return dict(key=t["key"], name=t["name"], kind=t["kind"], group=t["group"],
                required=t["required"], optional=t.get("optional", False),
                found=bool(found), path=found or "", version=ver or "",
                url=t.get("url", ""), hint=t.get("hint", ""))


def list_ports():
    try:
        p = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "[System.IO.Ports.SerialPort]::GetPortNames() -join ','"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=15,
            creationflags=CREATE_NO_WINDOW, text=True, errors="replace")
        names = [x.strip() for x in (p.stdout or "").strip().split(",") if x.strip()]
        return names
    except Exception:
        return []


def probe_pyocd(command):
    for cmd in ([command, "list"], [sys.executable, "-m", "pyocd", "list"]):
        try:
            p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=20, creationflags=CREATE_NO_WINDOW,
                               text=True, errors="replace")
            out = p.stdout or ""
        except Exception as e:
            return False, "pyocd 调不动: %s" % e
        if "No available debug probes" in out:
            return False, "没插调试器"
        for line in out.splitlines():
            up = line.upper()
            if "STLINK" in up or "ST-LINK" in up or "JLINK" in up:
                parts = line.split()
                return True, "找到探针 %s" % (parts[-2] if len(parts) >= 4 else "")
        tail = out.strip().splitlines()[-1][:80] if out.strip() else "无输出"
        return False, tail
    return False, "调用失败"


LABELS = {
    "compiler": "ARM 编译器（任一即可）", "build": "构建工具",
    "alt-build": "备用构建路线", "flasher": "烧写工具（任一即可）",
    "pack": "器件支持包", "misc": "其它",
    "esp-idf": "ESP-IDF 框架", "esp-toolchain": "交叉编译器",
    "esp-flasher": "烧写工具", "esp-debug": "调试工具（可选）",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["stm32", "esp32", "all"], default="all")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--compile-only", action="store_true")
    args = ap.parse_args()

    want_stm = args.target in ("stm32", "all")
    want_esp = args.target in ("esp32", "all")

    results = []
    if want_stm:
        results += [check_one(t) for t in STM_TOOLS]
    idf_root = None
    if want_esp:
        idf_root = fill_esp(ESP_TOOLS)
        results += [check_one(t) for t in ESP_TOOLS]
        for r in results[-len(ESP_TOOLS):]:
            r["target"] = "esp32"
    if want_stm:
        for r in results[:len(STM_TOOLS)]:
            r["target"] = "stm32"

    if args.compile_only:
        results = [r for r in results if r["kind"] in ("compile", "esp-build")]

    by_key = {r["key"]: r for r in results}

    def ok(key):
        r = by_key.get(key)
        return bool(r and r["found"])

    groups = {}
    for r in results:
        groups.setdefault(r["group"], []).append(r)
    group_ok = {g: any(i["found"] for i in items) for g, items in groups.items()}

    blockers = []
    if want_stm:
        if not group_ok.get("compiler"):
            blockers.append("[STM32] 没有 ARM 编译器（armclang 或 arm-none-eabi-gcc）")
        if not group_ok.get("build"):
            blockers.append("[STM32] 缺少 CMake/Ninja")
        if not args.compile_only and not group_ok.get("flasher"):
            blockers.append("[STM32] 没有烧写工具（pyocd / OpenOCD / CubeProgrammer）")
    if want_esp:
        if not ok("idf"):
            blockers.append("[ESP32] 找不到 ESP-IDF（tools/idf.py 不存在），或 IDF_PATH 没设")
        if not ok("idfexport"):
            blockers.append("[ESP32] 找不到 export.bat/export.ps1，没有它 idf.py 不在 PATH")
        if not group_ok.get("esp-toolchain"):
            blockers.append("[ESP32] 没有交叉编译器（xtensa-esp-elf-gcc 或 riscv32-esp-elf-gcc）")
        if not args.compile_only and not ok("esptool"):
            blockers.append("[ESP32] 找不到 esptool，无法烧写")

    ports = []
    probe = None
    if args.probe:
        if want_stm:
            pyocd_path = by_key.get("pyocd", {}).get("path") if ok("pyocd") else None
            if pyocd_path:
                o, m = probe_pyocd(pyocd_path)
                probe = dict(ok=o, message=m)
                if not o:
                    blockers.append("[STM32] 调试器不可用：" + m)
        if want_esp:
            ports = list_ports()
            if not ports:
                blockers.append("[ESP32] 没有任何串口设备（没插板子，或 USB 转串口驱动没装）")

    if args.json:
        print(json.dumps(dict(tools=results, groups=group_ok, probe=probe,
                              ports=ports, idf_path=idf_root,
                              blockers=blockers, ok=not blockers),
                         ensure_ascii=False, indent=2))
        return 0 if not blockers else 1

    print("=" * 74)
    print("嵌入式工具链自检")
    print("=" * 74)
    order = ["compiler", "build", "alt-build", "flasher", "pack", "misc",
             "esp-idf", "esp-toolchain", "esp-flasher", "esp-debug"]
    for g in order:
        if g not in groups:
            continue
        print("\n[%s]" % LABELS.get(g, g))
        for r in groups[g]:
            mark = "OK  " if r["found"] else ("MISS" if r["optional"] else "缺!!")
            print("  %-4s %-28s %-30s %s" % (mark, r["name"], (r["version"] or "")[:30], r["path"]))

    if probe:
        print("\n[调试器连接]")
        print("  %-4s %s" % ("OK" if probe["ok"] else "缺!!", probe["message"]))
    if args.probe and want_esp:
        print("\n[串口]")
        print("  %s" % (", ".join(ports) if ports else "无串口设备"))
    if idf_root:
        print("\n[IDF 根目录]  %s" % idf_root)

    print("\n" + "-" * 74)
    if blockers:
        print("结论：还不能一键编译+烧写")
        for b in blockers:
            print("  x " + b)
    else:
        parts = []
        if want_stm:
            c = next((r["name"] for r in results if r["kind"] == "compile" and r["found"]), "")
            f = next((r["name"] for r in results if r["kind"] == "flash" and r["found"]), "")
            parts.append("STM32: %s + %s" % (c, f))
        if want_esp:
            parts.append("ESP32: idf.py + esptool")
        print("结论：可以编译+烧写  (%s)" % "; ".join(parts))

    missing = [r for r in results if not r["found"]]
    if missing:
        print("\n缺失工具 / 下载地址：")
        for r in missing:
            tag = "可选" if r["optional"] else "必需"
            print("  - [%s] %s" % (tag, r["name"]))
            if r["url"]:
                print("      下载: %s" % r["url"])
            print("      提示: %s" % r["hint"])
    return 0 if not blockers else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
