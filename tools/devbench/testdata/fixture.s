; Disassembler fixture: code, data, a jump table, hardware pokes, nested calls.
        org $00010000
start:  movea.l #$00020000,a7
        bsr.w   init
        lea     msg(pc),a0
        moveq   #0,d0
loop:   move.b  (a0)+,d1
        beq.s   done
        addq.w  #1,d0
        bra.s   loop
done:   move.w  d0,count.l
        move.w  #$0777,$ffff8240.w
        move.w  #$0000,$00ff8246.l
        jsr     table_call.l
        trap    #1
        rts
init:   movem.l d0-d3/a0-a1,-(a7)
        clr.w   count.l
        lea     -4(a7),a1
        movem.l (a7)+,d0-d3/a0-a1
        rts
table_call:
        moveq   #2,d0
        lsl.w   #2,d0
        lea     table(pc),a0
        movea.l 0(a0,d0.w),a0
        jmp     (a0)
fn0:    addq.l  #1,count.l
        rts
fn1:    subq.l  #1,count.l
        rts
fn2:    dbf     d0,fn2
        rts
msg:    dc.b    $48,$65,$6c,$6c,$6f,$00
        dc.b    $00
table:  dc.l    fn0,fn1,fn2
count:  dc.w    0
        dc.w    $a000,$f200
