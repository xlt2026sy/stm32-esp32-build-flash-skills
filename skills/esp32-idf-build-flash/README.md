# doctor.py —— 嵌入式工具链自检

与 STM32 skill 里的那份是同一个文件，支持 `--target`：

```
python doctor.py --target esp32 --probe    # 只查 ESP-IDF 链路
python doctor.py --target stm32 --probe    # 只查 Keil/pyocd 链路
python doctor.py                           # 两套都查
```

ESP32 侧会检查：IDF 根目录、tools/idf.py、export.bat/ps1、xtensa 与 riscv 交叉编译器、
esptool、openocd-esp32、python_env，以及 `--probe` 时的串口设备列表。

退出码 0 = 齐全；1 = 有缺项，缺失项会附下载地址。