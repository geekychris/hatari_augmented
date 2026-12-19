; Hand-assembled dbtest.c.  ";@ N" marks the instruction that starts C line N.
        org $00010000
start:  bsr.w   main
halt:   bra.s   halt
main:   link    a6,#0           ;@ 19
        clr.w   counter.l       ;@ 21
        move.l  #3,-(a7)        ;@ 22
        bsr.w   sum
        addq.l  #4,a7
        move.l  d0,d3
        move.w  #$0777,$ffff8240.w ;@ 23
        moveq   #4,d1           ;@ 24
loop:   addq.w  #1,counter.l    ;@ 25
        subq.w  #1,d1           ;@ 24
        bne.s   loop
        move.l  d3,d0           ;@ 26
        unlk    a6              ;@ 27
        rts
sum:    link    a6,#0           ;@ 12
        move.l  8(a6),d0        ;@ 13
        cmpi.l  #1,d0
        bgt.s   recurse
        bra.s   done            ;@ 14
recurse: move.l 8(a6),d0        ;@ 15
        subq.l  #1,d0
        move.l  d0,-(a7)
        bsr.w   sum
        addq.l  #4,a7
        add.l   8(a6),d0
done:   unlk    a6              ;@ 16
        rts
counter: dc.w   0
end:
