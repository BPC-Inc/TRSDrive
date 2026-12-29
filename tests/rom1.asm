; By Steve Brown of 80retro.com with a solid assist from Claude.
; What a Model I has in its ROM and a Model III doesn't: starting from a disk, the keyboard and the
; screen. rom1.py puts this over a Model III ROM to test programs with the Model I version of LDOS.
; It's written for that and isn't Radio Shack's code, so it can differ from a real Model I in details.
        org 3000h
cold:   di
        im 1
        ld hl,4000h
        ld sp,hl
        ld de,4001h
        ld bc,01ffh
        ld (hl),0
        ldir
        ld sp,41fch
        ld hl,first             ; the Model III's own, for BASIC
        ld de,4000h
        ld bc,4ch
        ldir
        ld de,41e2h
        ld bc,46h
        ldir
        ld hl,vectors
        ld de,4012h
        ld bc,vecend-vectors
        ldir
        call 01c9h
        ld a,1                  ; sector 0 of track 0
        ld (37e1h),a
        ld hl,37ech
        ld (hl),3
        call busy
        ld a,1
        ld (37e1h),a
        ld de,0
        ld (37eeh),de
        ld (hl),88h
        call settle
        ld bc,4200h
rd1:    ld a,(hl)
        bit 1,a
        jr nz,rd2
        rrca
        jr c,rd1
        jp 4200h
rd2:    ld a,(37efh)
        ld (bc),a
        inc bc
        jr rd1
busy:   call settle
busy1:  ld a,(hl)
        rrca
        jr c,busy1
        ret
settle: ld b,20
settle1: djnz settle1
        ret

vectors: defb 0fbh,0c9h,0                       ; 4012: interrupts
        defb 1,0e3h,3,0,0,0,"KI"                ; 4015: keyboard
        defb 7,58h,4,0,3ch,0,"DO"               ; 401D: screen
        defb 6,8dh,5,43h,0,0,"PR"               ; 4025: printer
        defb 0c3h,0,50h, 0c7h,0,0, 3eh,0,0c9h   ; 402D, 4030, 4033
        defs 22,0                               ; 4036: which keys are down, and 403D: the kind of screen
vecend:

; A device: B is 1 for reading, 2 for writing A, 4 for control. DE is its block
device: push hl
        push ix
        push de
        pop ix
        push de
        ld hl,devend
        push hl
        ld c,a
        ld a,(de)
        and b
        cp b
        jp nz,4033h
        cp 2
        ld l,(ix+1)
        ld h,(ix+2)
        jp (hl)
devend: pop de
        pop ix
        pop hl
        pop bc
        ret

; Only a key that wasn't down the last time counts
keyboard: ld hl,4036h
        ld bc,3801h
        ld d,0
kb1:    ld a,(bc)
        ld e,a
        xor (hl)
        ld (hl),e
        and e
        jr nz,kb2
        inc hl
        ld a,d
        add a,8
        ld d,a
        rlc c
        jp p,kb1
        xor a
        ret
; DOSPLUS looks for a key itself and only comes here, with the row in D and its bits in E
found:  ld a,d
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,e
kb2:    dec d
kb3:    inc d
        rrca
        jr nc,kb3
        ld hl,plain
        ld a,(3880h)
        and 3
        jr z,kb4
        ld hl,shifted
kb4:    ld e,d
        ld d,0
        add hl,de
        ld a,(hl)
        or a
        ret
plain:  defb "@ABCDEFGHIJKLMNOPQRSTUVWXYZ",0,0,0,0,0,"0123456789:;,-./",0dh,1fh,1,5bh,0ah,8,9,20h
shifted: defb "@abcdefghijklmnopqrstuvwxyz",0,0,0,0,0,"0",21h,22h,23h,24h,25h,26h,27h,"()*+<=>?",0dh,1fh,1,1bh,1ah,18h,19h,20h

screen: ld l,(ix+3)
        ld h,(ix+4)
        jr nc,put
get:    ld a,(hl)
        ret
put:    ld a,(ix+5)             ; what's under the cursor
        or a
        jr z,put1
        ld (hl),a
put1:   ld a,c
        cp 20h
        jr c,control
put2:   ld (hl),a
        inc hl
place:  ld a,h                  ; HL is the new place of the cursor
        cp 40h
        jr c,place1
        push bc
        push de
        ld hl,3c40h             ; scroll
        ld de,3c00h
        ld bc,3c0h
        ldir
        ld h,d
        ld l,e
        push hl
        call toend
        pop hl
        pop de
        pop bc
place1: ld a,(ix+5)
        or a
        jr z,place2
        ld a,(hl)
        ld (ix+5),a
        ld (hl),5fh
place2: ld (ix+3),l
        ld (ix+4),h
        ld a,c
        ret
toend:  ld (hl),20h
        inc hl
        ld a,h
        cp 40h
        jr nz,toend
        ret
control: ld de,place
        push de
        cp 8
        jr z,back
        cp 0dh
        jr z,newline
        cp 0ah
        jr z,newline
        cp 0eh
        jr z,curon
        cp 0fh
        jr z,curoff
        cp 1bh
        jr z,upline
        cp 1ch
        jr z,home
        cp 1dh
        jr z,linestart
        cp 1eh
        jr z,lineend
        cp 1fh
        ret nz
        push hl
        call toend
        pop hl
        ret
back:   ld a,l
        or a
        jr nz,back1
        ld a,h
        cp 3ch
        ret z
back1:  dec hl
        ld (hl),20h
        ret
newline: call linestart
        ld de,64
        add hl,de
        ret
curon:  ld a,(ix+5)
        or a
        ret nz
        ld a,(hl)
        ld (ix+5),a
        ret
curoff: ld (ix+5),0
        ret
upline: ld de,0ffc0h
        ld a,h
        cp 3ch
        jr nz,up1
        ld a,l
        cp 40h
        ret c
up1:    add hl,de
        ret
home:   ld hl,3c00h
        ret
linestart: ld a,l
        and 0c0h
        ld l,a
        ret
lineend: push hl
le1:    ld (hl),20h
        inc hl
        ld a,l
        and 3fh
        jr nz,le1
        pop hl
        ret
nothing: xor a
        ret
first:
