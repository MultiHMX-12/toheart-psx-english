SECTIONS { . = 0x80094D8C; .text : { *(.text) *(.text.*) *(.rvars) *(.rodata*) *(.data*) *(.bss*) } /DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.pdr) *(.comment) *(.gnu.attributes) } }
