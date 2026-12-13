/* f103.ld - GCC 链接脚本，对应 armlink 的 dht11.sct */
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
    KEEP(*(RESET))          /* 向量表必须在 Flash 最开头 */
    *(.text*)
    *(.rodata*)
    . = ALIGN(4);
  } > FLASH

  .data :
  {
    *(.data*)
    . = ALIGN(4);
  } > RAM AT > FLASH

  .bss (NOLOAD) :
  {
    *(.bss*)
    *(COMMON)
    . = ALIGN(4);
  } > RAM

  /* 诊断窗口：固定地址，不占镜像，上电值未定义（固件自己初始化） */
  .shadow 0x20004000 (NOLOAD) :
  {
    *(.shadow)
  } > RAM

  .ARM.exidx : { *(.ARM.exidx*) } > FLASH
}
