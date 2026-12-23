        .set noreorder
        .set noat
        .text
        .globl vwf_adv
vwf_adv:
        ori     $t1, $zero, 0x829f
        subu    $t1, $s4, $t1
        sltiu   $t2, $t1, 0x60
        beqz    $t2, 1f
        lbu     $a0, 100($s2)
        lui     $t2, %hi(vwf_widths)
        addu    $t2, $t2, $t1
        lbu     $a0, %lo(vwf_widths)($t2)
1:      jr      $ra
        nop

        .globl vwf_widths
vwf_widths:
        .space  0x60
