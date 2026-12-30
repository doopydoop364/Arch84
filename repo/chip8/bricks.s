; bricks: 4 left, 6 right. 64 bricks, then the next wall. Three balls.
; v0-v3 for all kinds of things, v5 0, v6 bricks left, v7 points, v8 balls left, va vb ball, vc vd its way, ve paddle, vf hit
start:  cls
        ld v5 0
        ld v7 0
        ld v8 3
        ld ve 28
        ld vb 30
        ld i paddle
        drw ve vb 1
        call score
        call lives
        call wall
serve:  ld va ve            ; a new ball, in the middle above the paddle
        add va 3
        ld vb 20
        ld vc 1
        rnd v0 1
        sne v0 0
        ld vc 0xFF
        ld vd 1
        ld i ball
        drw va vb 1
        ld v0 40            ; a moment to look
        ld dt v0
ready:  call move
        ld v1 dt
        se v1 0
        jp ready
loop:   ld v0 2
        ld dt v0
        call move
        ld i ball
        drw va vb 1         ; away
        add va vc
        add vb vd
        sne va 0            ; walls
        ld vc 1
        sne va 63
        ld vc 0xFF
        sne vb 6
        ld vd 1
        sne vb 31
        jp lost
        ld i ball
        drw va vb 1
        se vf 0
        call hit
tick:   ld v1 dt
        se v1 0
        jp tick
        jp loop
move:   ld v0 ve            ; the paddle
        ld v1 4
        sknp v1
        add v0 0xFE
        ld v1 6
        sknp v1
        add v0 2
        sne v0 0xFE
        ret
        sne v0 58
        ret
        sne v0 ve
        ret
        ld v1 30
        ld i paddle
        drw ve v1 1
        ld ve v0
        drw ve v1 1
        ret
hit:    ld v1 2
        ld st v1
        ld v1 16
        ld v0 vb
        sub v0 v1           ; vf: 16 or lower down, so the paddle
        sne vf 1
        jp bounce
        ld i ball
        drw va vb 1         ; the ball away: the brick is whole again
        ld v0 va
        ld v1 0xFC
        and v0 v1
        ld i brick
        drw v0 vb 1         ; and gone
        ld i ball
        drw va vb 1
        ld v0 0
        sub v0 vd           ; back
        ld vd v0
        call score          ; the old number away
        add v7 1
        call score
        add v6 0xFF
        se v6 0
        ret
        ld i ball           ; the next wall
        drw va vb 1
        call wall
        ld vb 20
        ld vd 1
        ld i ball
        drw va vb 1
        ret
bounce: ld vd 0xFF
        ld v0 va
        sub v0 ve           ; where on the paddle: the ends send it to their side
        ld v1 3
        sub v0 v1
        sne vf 0
        ld vc 0xFF
        ld v0 va
        sub v0 ve
        ld v1 5
        sub v0 v1
        sne vf 1
        ld vc 1
        ret
lost:   ld v1 20
        ld st v1
        call lives
        add v8 0xFF
        call lives
        se v8 0
        jp serve
        ld i over
        ld v0 20
        ld v1 17
        ld v2 6
        ld v3 5
end:    drw v0 v1 5
        add i v3
        add v0 v2
        se v0 44
        jp end
        ld v0 key
        jp start
wall:   ld i brick
        ld v6 64
        ld v1 8
row:    ld v0 0
one:    drw v0 v1 1
        add v0 4
        se v0 64
        jp one
        add v1 2
        se v1 16
        jp row
        ret
score:  ld i number         ; draws it, or takes it away
        bcd v7
        load v2
        ld v3 0
        digit v0
        drw v3 v5 5
        ld v3 5
        digit v1
        drw v3 v5 5
        ld v3 10
        digit v2
        drw v3 v5 5
        ret
lives:  ld v3 59
        digit v8
        drw v3 v5 5
        ret
ball:   db 0x80
paddle: db 0xFF
brick:  db 0xE0
over:   db 0xF0 0x80 0xE0 0x80 0xF0     ; E N D .
        db 0x90 0xD0 0xB0 0x90 0x90
        db 0xE0 0x90 0x90 0x90 0xE0
        db 0 0 0 0 0x80
number: db 0 0 0
