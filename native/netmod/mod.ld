/* code and constants together (they stay in the Archive), then the data (in RAM) */
ENTRY(mod_main)
SECTIONS {
  . = 0x08000000;
  .text : { *(.text .text.*) *(.rodata .rodata.*) . = ALIGN(4); }
  .rel.dyn : { *(.rel*) }
  .dynsym : { *(.dynsym) } .dynstr : { *(.dynstr) } .hash : { *(.hash) } .gnu.hash : { *(.gnu.hash) } .dynamic : { *(.dynamic) }
  . = 0x20000000;
  .got : { *(.got .got.*) . = ALIGN(4); }          /* r9 points here: ld counts from the start of the section that has the table */
  .data : { *(.data .data.*) . = ALIGN(4); }
  .bss : { *(.bss .bss.*) *(COMMON) . = ALIGN(4); }
  /DISCARD/ : { *(.comment) *(.ARM.*) *(.note*) }
}
