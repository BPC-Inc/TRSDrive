; TRSDRIVE: gets files from the PC and sends files to it, on LDOS 5, NEWDOS/80 2 and DOSPLUS 3.5
; for the Model I and III.
; By Steve Brown of 80retro.com with a solid assist from Claude.
; build.py makes DRIVE.CMD of this, with z80asm. trsdrive.py tells how the two talk.
;
;   DRIVE                      the list of files, full screen
;   DRIVE GET name (as name)   gets one file
;   DRIVE GET */BAS :1         gets a group of files, or with */* all of them
;   DRIVE PUT name             sends one file
;   DRIVE PUT */BAS:1          sends a group of files, or with :1 the whole disk
;   DRIVE WAIT :1              saves what the PC sends, until BREAK
;
; The Model I has no lowercase, so everything on the screen is in capitals.

; In the ROM, and the same on both models
kbd:    equ 002bh               ; key in A, or 0
dsp:    equ 0033h               ; shows A
pause:  equ 0060h               ; BC times 15 microseconds
cls:    equ 01c9h
cursor: equ 4020h
; LDOS, the same on both models, and on NEWDOS/80 and DOSPLUS too
exit:   equ 402dh
abort:  equ 4030h
error:  equ 4409h
fspec:  equ 441ch
init:   equ 4420h
open:   equ 4424h
close:  equ 4428h
kill:   equ 442ch
read:   equ 4436h
write:  equ 4439h
posn:   equ 4442h
; LDOS, with an address for each model
high1:  equ 4049h               ; the last byte that's free
high3:  equ 4411h
dodir1: equ 4463h               ; the directory of drive C at HL
dodir3: equ 4419h
ckdrv1: equ 44b8h               ; Z if there is a disk in drive C
ckdrv3: equ 4209h
osver1: equ 403eh               ; the version: 53H is 5.3
osver3: equ 441fh
ndver:  equ 4427h               ; NEWDOS/80 has 82H here. DOSPLUS has 35H at osver1,
                                ; and on a Model III what isdos3 looks for

card:   equ 31                  ; TRS-IO's port
video:  equ 3c00h
keys:   equ 3840h               ; the row of the keyboard with ENTER, BREAK and the arrows
rowlen: equ 58                  ; as in trsdrive.py, like perpage
perpage: equ 11
piece:  equ 2048                ; how much goes through the card at once
wide:   equ 64
pick:   equ 12                  ; a name in the list of what's marked on the PC, as in a row
picked: equ 256*pick            ; how much of the buffer that list has

UP:     equ 0bh                 ; the ROM says 5BH, KI/DVR of LDOS 0BH
DOWN:   equ 0ah
LEFT:   equ 08h
RIGHT:  equ 09h
ENTER:  equ 0dh
BREAK:  equ 01h
CLEAR:  equ 1fh

        org 5200h
begin:  jp start
; TRSDRIVE on the PC looks for this text and fills in its address, and "saveaddr" does the same
; in the file on disk. It has to be in the first 256 bytes of the file.
marker: defm "TRSDRIVE PC="
host:   defs 40,0               ; 192.168.1.23 or 192.168.1.23:8089, and a 0
hostend:

start:  ld (cmdline),hl
        ld sp,stack
        ld a,(0125h)            ; an I in the ROM of a Model III
        cp 'I'
        jr nz,model1
        ld a,1
        ld (model3),a
        ld hl,dodir3
        ld (dodir+1),hl
        ld hl,ckdrv3
        ld (ckdrv+1),hl
        ld hl,(high3)
        ld a,(ndver)
        cp 82h
        jr z,other
        push hl
        ld hl,init
        ld de,dosplus3
        ld b,dosplus3end-dosplus3
isdos3: ld a,(de)
        cp (hl)
        jr nz,notdos3
        inc de
        inc hl
        djnz isdos3
notdos3: pop hl
        jr z,other
        ld a,(osver3)
        jr known
model1: ld hl,(high1)
        ld a,(ndver)
        cp 82h
        jr z,other
        ld a,(osver1)
        cp 35h
        jr nz,known
other:  ld a,1
        ld (notldos),a
        ld a,50h                ; fine too
known:  and 0f0h
        cp 50h
        ld de,t_ldos
        jp nz,quitwith
        ; Whole sectors from buffer up to HIGH$
        ld de,buffer
        or a
        sbc hl,de
        ld de,t_memory
        jp c,quitwith
        inc hl
        ld l,0
        ld a,h
        cp 32
        jp c,quitwith
        ld (room),hl
        call nofdc
        ld a,0fh                ; no cursor
        call dsp

        ld hl,(cmdline)
        call skip
        cp ' '
        jp c,screen
        ; DRIVE GET or DRIVE PUT
        ld de,w_get
        call word
        jr z,cmdget
        ld de,w_put
        call word
        jr z,cmdput
        ld de,w_send
        call word
        jr z,cmdput
        ld de,w_wait
        call word
        jp z,cmdwait
usage:  ld de,t_usage
        jp quitwith

cmdget: ld de,rname
        call argument
        jr z,usage
        ld de,lname
        call argument
        call skip
        cp ' '
        jr nc,usage
        call needaddr
        jr c,cmdend
        ld hl,rname
        call isgroup
        jr nz,cmdg1
        call getgroup
        jr cmdend
cmdg1:  ld a,(lname)
        or a
        jr z,cmdg2
        cp ':'
        jr nz,cmdg3
        ld a,(lname+1)          ; the same name, on that drive
        ld (drive),a
        or a                    ; NZ
cmdg2:  push af
        ld hl,rname
        ld de,lname
        call copy0
        pop af
        call nz,ondrive
cmdg3:  call getfile
        jr cmdend
cmdput: ld de,lname
        call argument
        jr z,usage
        call skip
        cp ' '
        jr nc,usage
        call needaddr
        jr c,cmdend
        ld hl,lname
        call isgroup
        jr z,cmdgroup
        call putfile
        jr cmdend
cmdgroup: call putgroup
cmdend: push af
        ld a,0eh
        call dsp
        ld a,ENTER
        call dsp
        pop af
        jp c,failure            ; so that a JCL file stops too
        jp exit

cmdwait: ld de,lname
        call argument
        push af
        call skip
        cp ' '
        jr nc,cmdw1
        pop af
        jr z,cmdw2              ; no drive
        ld hl,lname
        call drivespec
        jp c,usage
        ld (target),a
cmdw2:  call needaddr
        jp c,cmdend
        call waitfor
        jp cmdend
cmdw1:  pop af
        jp usage

; The rest of the program is the full screen
screen: ld a,1
        ld (full),a
        ld hl,1
        ld (page),hl
        call frame
        call needaddr
        jp c,bye
reload: call loadpage
        jr c,failed
        call drawrows
        call clearmsg
        jr key
failed: call blankrows          ; the message is there already
        xor a
        ld (nrows),a
key:    call getkey
        cp UP
        jp z,goup
        cp DOWN
        jp z,godown
        cp LEFT
        jp z,goprev
        cp RIGHT
        jp z,gonext
        cp ENTER
        jp z,choose
        cp 'Q'
        jr z,bye
        cp BREAK
        jr z,bye
        cp 'R'
        jr z,again
        cp 'A'
        jp z,address
        cp ' '
        jp z,markone
        cp 'M'
        jp z,markmore
        ld b,a
        ld a,(view)
        or a
        ld a,b
        jr nz,diskkey
        cp 'S'
        jp nz,key
        ld a,1                  ; to the files on the disk
        jr turn
diskkey: cp 'G'
        jr nz,notg
        xor a                   ; to the files of the PC
turn:   ld (view),a
        ld a,1
        ld (page),a
        xor a
        ld (sel),a
        call frame
        jr reread
notg:   cp '0'
        jp c,key
        cp '8'
        jp nc,key
        ld (drive),a
        ld a,1
        jr turn
again:  call clearmsg
reread: xor a
        ld (fresh),a
        ld (picks),a
        jp reload
bye:    call cls
        ld a,0eh
        call dsp
        jp exit

goup:   ld a,(nrows)
        or a
        jp z,key
        ld a,(sel)
        or a
        jr z,uppage
        dec a
        jr moveto
uppage: ld a,0ffh               ; the last one of the page before
        ld (sel),a
        jr prev
godown: ld a,(nrows)
        or a
        jp z,key
        ld b,a
        ld a,(sel)
        inc a
        cp b
        jr nc,downpg
moveto: push af
        ld a,' '
        call mark
        pop af
        ld (sel),a
        ld a,'>'
        call mark
        call clearmsg
        jp key
downpg: xor a
        ld (sel),a
        jr next
goprev: xor a
        ld (sel),a
prev:   ld a,(page)
        dec a
        jr nz,topage
        ld a,(pages)
        jr topage
gonext: xor a
        ld (sel),a
next:   ld a,(pages)
        ld b,a
        ld a,(page)
        inc a
        cp b
        jr z,topage
        jr c,topage
        ld a,1
topage: ld b,a
        ld a,(page)
        cp b
        ld a,b
        ld (page),a
        jp nz,reload
        call fixsel             ; there's only one page
        call drawrows
        call clearmsg
        jp key

markone: ld a,(nrows)           ; marks a file, or not any more, and goes to the next
        or a
        jp z,key
        ld a,(view)
        or a
        jr nz,marko1
        call selrow
        push hl
        call findpick
        pop de
        ld (hl),0
        jr z,marko2
        ex de,hl
        call addpick
        jr marko2
marko1: ld a,(sel)
        add a,a
        ld e,a
        ld d,0
        ld hl,(first)
        add hl,de
        call entrymark
        ld a,(hl)
        xor 1
        ld (hl),a
marko2: call showmarks
        jp godown
markmore: ld a,(nrows)
        or a
        jp z,key
        ld hl,t_all             ; which is everything
        ld de,lname
        call copy0
        ld hl,t_which
        ld de,lname
        ld b,12
        call edit
        jp c,cancel
        ld hl,lname
        call pattern
        or a                    ; the drive is the one that's on the screen
        ld hl,t_badname
        jr nz,markm1
        ld a,(view)
        or a
        jr nz,markm2
        ld hl,(page)            ; it goes through all pages, and then back
        ld a,(sel)
        ld h,a
        push hl
        call pickgroup
        pop hl
        jp c,failed
        ld a,l
        ld (page),a
        ld a,h
        ld (sel),a
        call loadpage
        jp c,failed
        call drawrows
        ld a,(some)
        or a
        jr markm3
markm2: call markgroup
markm3: ld hl,t_nomatch
        jr z,markm1
        call showmarks
        ld hl,t_marked
        call say
        call marked
        call saybyte
        ld a,(view)
        or a
        ld hl,t_enter
        jr nz,markm4
        ld hl,t_entget
markm4: call print
        jp key
markm1: call say
        jp key

choose: ld a,(nrows)
        or a
        jp z,again
        call marked
        jr z,choose1
        ld a,(view)
        or a
        jr nz,choose2
        ld hl,t_ondrive
        call say
choose3: call getkey
        cp BREAK
        jp z,cancel
        cp '0'
        jr c,choose3
        cp '8'
        jr nc,choose3
        ld (target),a
choose2: call sendmarked
        call showmarks
        jp key
choose1: call selrow
        call rowname
        ld hl,rname
        ld de,lname
        call copy0
        ld a,(view)
        or a
        jr nz,send
        ld hl,t_saveas
        ld de,lname
        ld b,23
        call edit
        jr c,cancel
        call getfile
        jp key
send:   ld hl,lname             ; from the drive that's on the screen
sendd:  ld a,(hl)
        or a
        jr z,sendd2
        inc hl
        jr sendd
sendd2: ex de,hl
        call ondrive
        call putfile
        jp key
cancel: call clearmsg
        jp key

address: call askaddr
        jp c,cancel
        xor a
        ld (view),a
        ld (sel),a
        ld (picks),a
        inc a
        ld (page),a
        call frame
        jp reload

; ---- The full screen ----

frame:  call cls
        ld hl,t_title
        ld de,video
        call put0
        ld hl,video+wide
        call rule
        ld hl,video+13*wide
        call rule
        ld a,(view)
        or a
        ld hl,t_cloud
        ld de,t_ckeys
        jr z,frame2
        ld hl,t_disk
        ld de,t_dkeys
frame2: push de
        ld de,video+18
        call put0
        ld a,(view)
        or a
        jr z,frame3
        ld a,(drive)
        ld (de),a
frame3: pop hl
        ld de,video+15*wide
        jp put0

rule:   ld b,wide
rule1:  ld (hl),8ch
        inc hl
        djnz rule1
        ret

; Text up to a 0 from HL right to the screen at DE
put0:   ld a,(hl)
        or a
        ret z
        ld (de),a
        inc hl
        inc de
        jr put0

; Gets the rows of this page. Carry if that doesn't work
loadpage:
        ld a,(view)
        or a
        jp nz,diskpage
        call saywait
        ld hl,request
        ld (hl),'@'
        inc hl
        ld (hl),'L'
        inc hl
        ld a,(page)
        call dec2
        ld (hl),0
        call ask
        ret c
        ld hl,header+1
        call num2
        cp perpage+1
        jp nc,strange
        or a
        jp z,strange
        ld (nrows),a
        call num2
        ld (pages),a
        ld b,a
        ld a,(page)
        cp b
        jr c,load1
        ld a,b                  ; there are fewer than before
        ld (page),a
load1:  ld a,(nrows)
        ld b,a
        ld hl,0
        ld de,rowlen
load2:  add hl,de
        djnz load2
        ld b,h
        ld c,l
        ld hl,rows
        call recvn
        push af
        call hangup
        pop af
        ret c
fixsel: ld a,(nrows)            ; not past the end
        ld b,a
        ld a,(sel)
        cp b
        jr c,fixed
        ld a,b
        dec a
        ld (sel),a
fixed:  or a
        ret
strange: call hangup
        ld hl,t_strange
        jp fail

drawrows:
        ld hl,t_page            ; PAGE 1 OF 3
        ld de,video+48
        call put0
        ld a,(page)
        call dec2v
        ld hl,t_of
        call put0
        ld a,(pages)
        call dec2v
        ld a,' '
        ld (de),a
        ld hl,rows
        ld de,video+2*wide
        ld a,(nrows)
        ld b,a
draw1:  push bc
        ld a,' '
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld bc,rowlen
        ldir
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld (de),a
        inc de
        pop bc
        djnz draw1
        ld a,(nrows)
        call blankfrom
        call showmarks
        ld a,'>'
; Shows A before the row that's chosen
mark:   ld c,a
        ld a,(sel)
        call rowaddr
        inc hl
        ld (hl),c
        ret

; Shows * before the files that are marked
showmarks: ld a,(nrows)
        or a
        ret z
        ld b,a
        ld de,video+2*wide+2
        ld a,(view)
        or a
        ld hl,(first)
        jr nz,showm1
        ld hl,rows
showm1: push hl
        push de
        push bc
        ld a,(view)
        or a
        jr z,showm2
        call entrymark
        ld a,(hl)
        or a
        ld a,'*'
        jr nz,showm3
        jr showm4
showm2: call findpick
        ld a,'*'
        jr z,showm3
showm4: ld a,' '
showm3: pop bc
        pop de
        ld (de),a
        ld hl,wide
        add hl,de
        ex de,hl
        pop hl
        push de
        ld a,(view)
        or a
        ld de,2
        jr nz,showm5
        ld de,rowlen
showm5: add hl,de
        pop de
        djnz showm1
        ret

blankrows: xor a
blankfrom: ld b,a               ; clears from row A
        ld a,perpage
        sub b
        ret z
        push af
        ld a,b
        call rowaddr
        pop bc
blank1: ld c,wide
blank2: ld (hl),' '
        inc hl
        dec c
        jr nz,blank2
        djnz blank1
        ret

rowaddr: add a,2                ; HL is where row A is on the screen
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,video
        add hl,de
        ret

selrow: ld a,(sel)              ; HL is what's in the chosen row
        ld hl,rows
        ld de,rowlen
        or a
        ret z
        ld b,a
selr1:  add hl,de
        djnz selr1
        ret

; ---- The files on a disk ----

; LDOS gives 18 bytes for each file, and FFH after the last: the first 16 of its place in the
; directory, with what kind of file it is, 3 how much of the last sector it uses and 5 its name,
; and how many sectors it has. The 5th is of no use here, so that's 1 if the file is marked.
diskpage:
        ld a,(fresh)
        or a
        jp nz,diskfill
        call saywait
        ld a,(notldos)
        or a
        jr z,diskp1
        call readdir
        jr nz,diskp3
        jr diskp2
diskp1: ld a,(drive)
        sub '0'
        ld c,a
ckdrv:  call ckdrv1             ; this address and the next are changed for a Model III
        jr z,diskp4
nodisk: ld hl,t_nodisk
        ld de,drive             ; with a 0 after it
        jp fail2
diskp3: inc a                   ; readdir tells that there's no disk
        jr z,nodisk
        dec a
        jp diskfail
diskp4: ld a,(drive)
        sub '0'
        ld c,a
        ld b,1
        ld hl,buffer
dodir:  call dodir1
        jp nz,diskfail
diskp2: ; A list of where they are, in the order of the alphabet, comes after them
        ld hl,buffer
        ld de,18
dir1:   ld a,(hl)
        inc a
        jr z,dir2
        add hl,de
        jr dir1
dir2:   inc hl
        ld (index),hl
        xor a
        ld (count),a
        ld hl,buffer
dir3:   ld a,(hl)
        cp 0ffh
        jr z,dir9
        and 0d0h                ; in use, and not of the system. Hidden is fine
        cp 10h
        jr nz,dir8
        ld a,(count)
        cp 255
        jr z,dir9
        push hl
        ex de,hl                ; DE is the new one
        ld hl,(index)
        ld b,a
        inc b
dir4:   dec b                   ; B is how many come after it
        jr z,dir6
        push hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        call before
        pop hl
        jr c,dir5
        inc hl
        inc hl
        jr dir4
dir5:   push de                 ; makes room
        push hl
        ld l,b
        ld h,0
        add hl,hl
        ld b,h
        ld c,l
        pop hl
        push hl
        add hl,bc
        dec hl
        ld d,h
        ld e,l
        inc de
        inc de
        lddr
        pop hl
        pop de
dir6:   ld (hl),e
        inc hl
        ld (hl),d
        ld hl,count
        inc (hl)
        pop hl
        push hl
        ld de,4                 ; not marked
        add hl,de
        ld (hl),d
        pop hl
dir8:   ld de,18
        add hl,de
        jr dir3
dir9:   ld a,1
        ld (fresh),a
        ld a,(count)
        ld hl,t_nofiles
        or a
        jp z,fail
        ld b,0                  ; how many pages
        dec a
dir10:  inc b
        sub perpage
        jr nc,dir10
        ld a,b
        ld (pages),a
        ld a,(page)
        cp b
        jr c,diskfill
        ld a,b
        ld (page),a

diskfill:
        ld hl,(index)           ; the first of this page
        ld a,(count)
        ld c,a
        ld a,(page)
        ld b,a
        jr fill2
fill1:  ld de,perpage*2
        add hl,de
        ld a,c
        sub perpage
        ld c,a
fill2:  djnz fill1
        ld (first),hl
        ld a,c
        cp perpage
        jr c,fill3
        ld a,perpage
fill3:  ld (nrows),a
        ld b,a
        ld de,rows
fill4:  push bc
        push hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        call fillrow
        pop hl
        inc hl
        inc hl
        pop bc
        djnz fill4
        jp fixsel

; Does what dodir does, for NEWDOS/80 and DOSPLUS: their directory looks the same, but they have no
; routine that gives it. NZ if it can't, and then A is the error, or FFH if there's no disk
readdir:
        ld a,(drive)
        call isabsent
        jr c,readd1
        ld a,(drive)
        ld (n_dirdrv),a
        ld hl,n_dir             ; NEWDOS/80 opens it like any file
        ld de,fcb
        call fspec
        ld hl,secbuf
        ld b,0
        call open
        jr z,readd2
        and 3fh
        cp 25                   ; not allowed: DOSPLUS never does
        jr nz,readd1
        xor a                   ; the first sector of the disk tells where the directory is
        call direct
        call readsec
        jr nz,readd1
        ld a,(secbuf+2)
        call direct
readd2: call readsec            ; which space and which places are in use
        call z,readsec
        ret nz
        ld de,buffer
        ld bc,2*256+34          ; B is this sector, and C where it ends
readd3: push bc
        push de
        call readsec
        pop de
        pop bc
        ret nz
        ld a,b
        cp 3
        jr nz,readd4
        ld a,(secbuf+20)        ; this one starts with DIR/SYS, so here's its size
        cp 35
        jr nc,readd4
        ld c,a
readd4: push bc
        ld hl,secbuf
        ld b,8
readd5: push bc
        push hl
        ld a,(hl)
        and 0d0h
        cp 10h
        jr nz,readd6
        ld bc,16
        ldir
        inc hl                  ; past the passwords
        inc hl
        inc hl
        inc hl
        ldi
        ldi
readd6: pop hl
        ld bc,32
        add hl,bc
        pop bc
        djnz readd5
        pop bc
        inc b
        ld a,b
        cp c
        jr c,readd3
        ld a,0ffh
        ld (de),a
        xor a
        ret
readd1: or 0ffh
        ret
; Makes an FCB for what's on the disk from track A, which isn't for a file. It's only for reading,
; and never closed
direct: push af
        ld hl,fcb
        ld de,fcb+1
        ld (hl),0
        ld bc,14
        ldir
        ld (hl),0ffh
        ld bc,17
        ldir
        pop af
        ld l,a
        ld h,31                 ; as long as can be
        ld (fcb+14),hl          ; where it starts
        ld a,80h
        ld (fcb),a
        ld hl,secbuf
        ld (fcb+3),hl
        ld a,(drive)
        sub '0'
        ld (fcb+6),a
        ld a,34
        ld (fcb+12),a           ; sectors
        ret
; Reads the next sector to secbuf. Those of the directory have a mark, which is error 6
readsec: ld de,fcb
        call read
        ret z
        and 3fh
        cp 6
        ret

; Carry if the name of file DE comes before that of HL
before: push bc
        push de
        ld bc,5
        add hl,bc
        ex de,hl
        add hl,bc
        ex de,hl
        ld b,11
bef1:   ld a,(de)
        cp (hl)
        jr nz,bef2
        inc hl
        inc de
        djnz bef1
bef2:   pop de
        pop bc
        ret

; Makes a row at DE of the file at HL, just like those of the PC. DE goes to the next row
fillrow:
        push hl
        push de
        ld h,d                  ; empty
        ld l,e
        inc de
        ld (hl),' '
        ld bc,rowlen-1
        ldir
        pop de
        pop hl
        push de
        push hl
        call nameof
        pop hl
        inc hl
        inc hl
        inc hl
        ld a,(hl)               ; how much of the last sector
        ld de,13
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        call sizeof
        call decimal
        pop de                  ; at the right of 8 places after the name, like the PC does it
        push de
        ld hl,13+1
        add hl,de
        ex de,hl
        ld hl,digits
        ld bc,7
        ldir
        pop hl
        ld de,rowlen
        add hl,de
        ex de,hl
        ret

; The name of the file at HL, to DE. DE ends after it
nameof: ld bc,5
        add hl,bc
        ld b,8
fr1:    ld a,(hl)
        cp ' '
        jr z,fr2
        ld (de),a
        inc de
fr2:    inc hl
        djnz fr1
        ld a,(hl)
        cp ' '
        ret z
        ld a,'/'
        ld (de),a
        inc de
        ld b,3
fr3:    ld a,(hl)
        ld (de),a
        inc hl
        inc de
        djnz fr3
        ret

; HL is where the list has a file. Then it's where that file is marked
entrymark: ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        inc hl
        inc hl
        inc hl
        inc hl
        ret

; The size in CHL of a file with DE sectors that uses A bytes of the last, or 0 for all of it
sizeof: ld l,a
        or a
        jr z,size1
        dec de
size1:  ld h,e
        ld c,d
        ret

; ---- A group of files ----

; Z if the name at HL is a group: */BAS:1, /BAS:1 or :1
isgroup: ld a,(hl)
        cp '/'
        ret z
        cp ':'
        ret z
isgr1:  ld a,(hl)
        cp '*'
        ret z
        cp '?'
        ret z
        inc hl
        or a
        jr nz,isgr1
        inc a                   ; NZ
        ret

; Makes 11 places in wanted of the group at HL, as in the directory, with ? where anything is fine.
; A is what comes after it, and HL where that is
pattern: ld de,wanted
pattern1:
        ld b,8
        ld a,(hl)
        cp '/'
        jr z,patt1
        cp ':'
        jr z,patt1
        call field
        jr patt2
patt1:  call anything
patt2:  ld b,3
        ld a,(hl)
        cp '/'
        jr nz,patt3
        inc hl
        call field
        ld a,(hl)
        ret
patt3:  call anything
        ld a,(hl)
        ret
field:  ld a,(hl)
        or a
        jr z,field2
        cp '/'
        jr z,field2
        cp ':'
        jr z,field2
        inc hl
        cp '*'
        jr z,anything
        ld (de),a
        inc de
        djnz field
        ld a,(hl)               ; a * after a name that's full
        cp '*'
        ret nz
        inc hl
        ret
field2: ld a,' '
        jr field3
anything: ld a,'?'
field3: ld (de),a
        inc de
        djnz field3
        ret

; Marks the files that are wanted too. Z if there are none
markgroup: xor a
        ld (some),a
        ld hl,(index)
        ld a,(count)
        ld b,a
markg1: push bc
        push hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push hl
        ld de,5
        add hl,de
        call matches
        pop hl
        jr nz,markg4
        ld de,4
        add hl,de
        ld a,1
        ld (hl),a
        ld (some),a
markg4: pop hl
        inc hl
        inc hl
        pop bc
        djnz markg1
        ld a,(some)
        or a
        ret

; Z if the 11 characters at HL are a name that's wanted
matches: ld de,wanted
        ld b,11
match1: ld a,(de)
        cp '?'
        jr z,match2
        cp (hl)
        ret nz
match2: inc hl
        inc de
        djnz match1
        xor a
        ret

; The files of the PC come in pages, so the names of those that are marked are kept in the buffer.
; A 0 is where one was

; Z if the row at HL is in there, and then HL is where. Otherwise HL is only somewhere harmless
findpick: ld a,(picks)
        or a
        jr z,findp4
        ld b,a
        ld de,buffer
findp1: push bc
        push hl
        push de
        ld b,pick
findp2: ld a,(de)
        cp (hl)
        jr nz,findp3
        inc hl
        inc de
        djnz findp2
        pop hl
        pop de
        pop bc
        xor a
        ret
findp3: pop de
        ld hl,pick
        add hl,de
        ex de,hl
        pop hl
        pop bc
        djnz findp1
findp4: ld hl,spare
        or 1
        ret

; Puts the row at HL in there, if it isn't yet and there's room
addpick: push hl
        call findpick
        pop hl
        ret z
        push hl
        ld hl,buffer
        ld de,pick
        ld a,(picks)
        or a
        jr z,addp2
        ld b,a
addp1:  ld a,(hl)
        or a
        jr z,addp3
        add hl,de
        djnz addp1
addp2:  ld a,(picks)
        inc a
        jr z,addp4
        ld (picks),a
addp3:  ex de,hl
        pop hl
        ld bc,pick
        ldir
        ret
addp4:  pop hl
        ret

; Marks the files of the PC that are wanted too, and some is 0 if there are none. Carry if it can't
pickgroup: xor a
        ld (some),a
        inc a
pickg1: ld (page),a
        call loadpage
        ret c
        ld hl,rows
        ld a,(nrows)
        ld b,a
pickg2: push bc
        push hl
        call rowname
        ld hl,rname
        ld de,having
        call pattern1
        ld hl,having
        call matches
        pop hl
        jr nz,pickg3
        ld a,1
        ld (some),a
        push hl
        call addpick
        pop hl
pickg3: ld de,rowlen
        add hl,de
        pop bc
        djnz pickg2
        ld a,(pages)
        ld b,a
        ld a,(page)
        cp b
        inc a
        jr c,pickg1
        or a
        ret

; The name in the row at HL, to rname
rowname: ld de,rname
        ld bc,pick
        ldir
        ld hl,rname+pick
rown1:  ld (hl),0
        dec hl
        ld a,(hl)
        cp ' '
        jr z,rown1
        ret

; How many files are marked, in A. Z if there are none
marked: ld a,(view)
        or a
        jr nz,marked2
        ld a,(picks)
        or a
        ret z
        ld b,a
        ld c,0
        ld hl,buffer
        ld de,pick
marked3: ld a,(hl)
        or a
        jr z,marked4
        inc c
marked4: add hl,de
        djnz marked3
        ld a,c
        or a
        ret
marked2: ld hl,(index)
        ld a,(count)
        ld b,a
        ld c,0
marked1: push hl
        call entrymark
        ld a,(hl)
        pop hl
        inc hl
        inc hl
        add a,c
        ld c,a
        djnz marked1
        or a
        ret

; Sends the group in lname. Carry if not all of it is sent
putgroup: ld hl,lname
        call pattern
        or a
        ld de,t_whichdrive
        jr z,putg1
        cp ':'
        jr nz,putg2
        call drivespec
        jr c,putg2
        ld (drive),a
        ld a,1
        ld (view),a
        call diskpage
        ret c
        call markgroup
        jp nz,sendmarked
putg3:
        ld hl,t_nomatch
        jp fail
putg1:  ex de,hl
        jp fail
putg2:  ld hl,t_badname
        jp fail

; Gets the group in rname, to the drive in lname if there is one. Carry if not all of it is here
getgroup: xor a
        ld (target),a
        ld hl,rname             ; */BAS:1 is fine too
        call pattern
        or a
        call nz,getg1
        jr c,putg2
        ld hl,lname
        ld a,(hl)
        or a
        call nz,getg1
        jr c,putg2
        call pickgroup
        ret c
        ld a,(some)
        or a
        jr z,putg3
        jr sendmarked
getg1:  call drivespec
        ret c
        ld (target),a
        ret

; The drive in A, of a : and 0 to 7 at HL. Carry if that's not what's there
drivespec: ld a,(hl)
        cp ':'
        jr nz,drives1
        inc hl
        ld a,(hl)
        cp '0'
        ret c
        cp '8'
        jr nc,drives1
        ld b,a
        inc hl
        ld a,(hl)
        or a
        ld a,b
        ret z
drives1: scf
        ret

; Sends the files that are marked, or gets those of the PC, and what's done isn't marked any more.
; When one can't be done it goes on with the next, but not without the PC, after BREAK or with a full
; disk. Carry if not all are done
sendmarked: call marked
        ld (members),a
        ld a,1
        ld (group),a
        xor a
        ld (member),a
        ld (sent),a
        ld (always),a
        ld hl,(index)
        ld de,(count)
        ld a,(view)
        or a
        jr nz,sendm0
        ld hl,buffer
        ld de,(picks)
sendm0: ld (next1),hl
        ld a,e
sendm1: ld (togo),a
        or a
        jp z,sendm5
        ld a,(view)
        or a
        jr nz,sendm7
        ld hl,(next1)
        ld a,(hl)
        push hl
        ld de,pick
        add hl,de
        ld (next1),hl
        pop hl
        or a
        jr z,sendm4
        push hl
        call rowname
        ld hl,rname
        ld de,lname
        call copy0
        ld a,(target)
        or a
        call nz,ondrive1
        call onemore
        call getfile
        jr sendm9
sendm7: ld hl,(next1)
        push hl
        inc hl
        inc hl
        ld (next1),hl
        pop hl
        call entrymark
        ld a,(hl)
        or a
        jr z,sendm4
        push hl
        ld de,-4
        add hl,de
        ld de,lname
        call nameof
        call ondrive
        call onemore
        call putfile
sendm9: pop hl
        jr c,sendm2
        ld (hl),0
        ld hl,sent
        inc (hl)
        jr sendm3
sendm2: ld a,(goon)
        or a
        jr z,sendm6
sendm3: ld a,(members)          ; the message about just one says it all
        dec a
        call nz,nextline
sendm4: ld a,(togo)
        dec a
        jr sendm1
sendm6: ld a,(full)             ; the message tells why it stopped
        or a
        jr nz,sendm8
        ld a,(members)
        dec a
        call nz,nextline
sendm5: ld a,(members)
        dec a
        jr z,sendm8
        ld hl,t_filessent
        ld de,t_unsent
        ld a,(view)
        or a
        jr nz,sendm10
        ld hl,t_filessaved
        ld de,t_unsaved
sendm10: push de
        call say
        ld a,(sent)
        call saybyte
        pop hl
        call unsent
        jr z,sendm8
        push af
        call print
        pop af
        call saybyte
        ld a,(full)
        or a
        ld hl,t_still
        call nz,print
sendm8: xor a
        ld (group),a
        call unsent
        ret z
        scf
        ret
unsent: ld a,(sent)
        ld b,a
        ld a,(members)
        sub b
        ret
onemore: ld hl,member
        inc (hl)
        xor a
        ld (goon),a
        ret
nextline: ld a,(full)           ; without the full screen, each file has a line
        or a
        ret nz
        ld a,ENTER
        jp dsp
saybyte: ld l,a
        ld h,0
        xor a
        jp saynum

; Adds the drive that's on the screen to a name that ends at DE
ondrive: ld a,(drive)
ondrive1: ex de,hl
        ld (hl),':'
        inc hl
        ld (hl),a
        inc hl
        ld (hl),0
        ret

; ---- Waiting for files that the PC sends ----

; Asks every 2 seconds whether there's a file, and tells what became of it, as the person sits at the
; PC. Goes on when the PC is gone, as that may come back. Carry if the PC doesn't know about this
waitfor: ld a,1
        ld (waiting),a
        ld a,'S'
        ld (fetch),a
        xor a
        ld (stopped),a
wait1:  xor a                   ; the line about waiting has to be there
        ld (mood),a
wait2:  ld a,(mood)
        or a
        jr nz,wait3
        inc a
        ld (mood),a
        ld hl,t_waiting
        call say
wait3:  xor a
        ld (header),a
        ld hl,r_wait
        ld de,request
        call copy0
        call ask
        jr nc,wait4
        ld a,(stopped)
        or a
        jp nz,waitend
        ld a,(header)
        cp '-'
        ld hl,t_old
        jp z,fail
        ld a,2                  ; what's wrong is on the line now
        ld (mood),a
        jr wait6
wait4:  ld hl,header+1
        call num7
        ld a,l
        ld (replace),a          ; 1 for a file, 2 if it may replace one, 0 for none
        or a
        jr nz,wait7
        call hangup
        ld a,(mood)
        cp 2
        jr z,wait1              ; the PC is back
wait6:  ld b,40
wait5:  push bc
        ld bc,3333
        call pause
        call stopkey
        pop bc
        jr c,waitend
        djnz wait5
        jr wait2
wait7:  ld hl,rows
        ld bc,pick
        call recvn
        jr c,wait8
        call hangup
        ld hl,rows
        call rowname
        ld hl,rname
        ld de,lname
        call copy0
        ld a,(target)
        or a
        call nz,ondrive1
        xor a
        ld (reason),a
        call getfile
        jr c,wait8
        ld a,'S'                ; saved
        ld (reason),a
wait8:  call nextline
        ld a,(stopped)
        or a
        jr nz,waitend
        ld a,(reason)
        or a
        jr z,wait9              ; the connection broke, so it tries again
        ld hl,request
        ld (hl),'@'
        inc hl
        ld (hl),'D'
        inc hl
        ld (hl),a
        inc hl
        ex de,hl
        ld hl,rname
        call copy0
        call ask
        call hangup
        jp wait1
wait9:  xor a
        ld (mood),a
        jr wait6
waitend: ld hl,t_waited
        call say
        or a
        ret

; ---- Getting and sending a file. Carry if it isn't done, and a message either way ----

; Gets rname from the PC and saves it as lname
getfile:
        xor a
        ld (made),a
        ld (fresh),a            ; the file goes where the directory is
        call parse
        ret c
        ld hl,secbuf
        ld b,0
        call open
        jr z,there
        and 3fh
        cp 24                   ; file not in directory
        jr z,getit
        ld c,a
        ld a,(notldos)          ; DOSPLUS looks on all drives and stops at one without a disk
        or a
        jr z,getfil3
        ld hl,lname
getfil1: ld a,(hl)
        cp ':'
        jr z,getfil3
        or a
        jr z,getfil2
        inc hl
        jr getfil1
getfil2: ex de,hl               ; so look just on drive 0
        ld a,'0'
        call ondrive1
        jr getfile
getfil3: ld a,c
        jp diskfail
there:  ld hl,lname             ; the new one goes to the same drive
there1: ld a,(hl)
        cp ':'
        jr z,there2
        inc hl
        or a
        jr nz,there1
        dec hl
        ld (hl),':'
        inc hl
        ld a,(fcb+6)
        add a,'0'
        ld (hl),a
        inc hl
        ld (hl),0
there2: call close              ; it stays as it is until the new one is here
        ld a,(waiting)
        or a
        jr z,there4
        ld a,(replace)          ; the PC asks whether that's fine
        cp 2
        jr z,getit
        ld a,'T'
        ld (reason),a
        ld hl,lname
        ld de,t_already
        jp fail2
there4:
        ld a,(always)
        or a
        jr nz,getit
        ld hl,t_there
        ld a,(group)
        or a
        jr z,there3
        ld hl,t_thergroup
there3: call confirm
        ret c
getit:  ld hl,request
        ld (hl),'@'
        inc hl
        ld a,(fetch)
        ld (hl),a
        inc hl
        ex de,hl
        ld hl,rname
        call copy0
        call ask
        ret c
        ld hl,header+1
        call num7
        ld (total),hl
        ld a,c
        ld (total+2),a
        ld hl,0
        ld (done),hl
        xor a
        ld (done+2),a
        ld hl,t_getting
        ld (doing),hl
getmore:
        ; As much as fits in memory, before the disk is touched
        ld hl,buffer+picked
        ld (where),hl
        ld hl,(room)
        ld de,-picked
        add hl,de
        ld (left),hl
get1:   call progress
        call stopkey
        jp c,getstop
        call remains            ; CHL
        ld a,c
        or h
        or l
        jr z,get4
        call atmost             ; BC is the smallest of that, piece and left
        ld a,b
        or c
        jr z,get4
        push bc
        ld hl,(where)
        call recvn
        pop bc
        jp c,getlost
        ld hl,(where)
        add hl,bc
        ld (where),hl
        ld hl,(left)
        or a
        sbc hl,bc
        ld (left),hl
        call advance
        jr get1
get4:   ld a,(made)
        or a
        jr nz,get4a
        call create
        jr nz,getdisk
get4a:  ld hl,buffer+picked
get5:   ex de,hl                ; DE is what's next
        ld hl,(where)
        or a
        sbc hl,de
        jr c,get6
        jr z,get6
        ex de,hl
        ld de,secbuf
        ld bc,256
        ldir
        push hl
        ld de,fcb
        call write
        pop hl
        jr nz,getdisk
        jr get5
get6:   call remains
        ld a,c
        or h
        or l
        jr nz,getmore
        ld a,(total)            ; how much of the last sector is used
        ld (fcb+8),a
        or a
        jr z,get7
        ld a,(notldos)          ; LDOS counts that sector, and the others don't
        or a
        jr z,get7
        ld hl,(fcb+12)
        dec hl
        ld (fcb+12),hl
get7:
        ld de,fcb
        call close
        jr nz,getdisk
        call hangup
        ld hl,t_saved
        ld de,lname
        call say2
        or a
        ret

getdisk: push af                ; A is the error
        ld a,'N'
        ld (reason),a
        pop af
        push af
        and 3fh
        cp 37                   ; the old one is protected, but the next file may be fine
        call z,another
        call hangup
        call getkill
        pop af
        ld hl,t_notsaved
        jp diskfail2
getstop: call hangup
        call getkill
        ld hl,t_stopped
        jp fail
getlost: call getkill           ; the message is there already
        scf
        ret
getkill: ld a,(made)            ; no half files
        or a
        ret z
        ld de,fcb
        call kill
        ret

; Makes the new file, in place of the old one. NZ and the error in A if that doesn't work
create: call parse
        ld hl,secbuf
        ld b,0
        call open
        jr nz,create1
        call kill
        ret nz
create1: call parse
        ld hl,secbuf
        ld b,0
        call init
        ret nz
        ld a,1
        ld (made),a
        xor a
        ret

; Sends lname
putfile:
        call parse
        ret c
        call stopkey
        jp c,putstop
        ld hl,secbuf
        ld b,0
        call open
        jr z,putopen
        call another
        ld hl,lname             ; which file it's about
        jp diskfail2
putopen: ld hl,fcb+1            ; LDOS lets its own programs only run. This is just for reading a copy:
        ld a,(hl)               ; nothing changes on the disk
        and 0f8h
        ld (hl),a
        ld a,(fcb+8)
        ld de,(fcb+12)
        ld hl,notldos
        inc (hl)
        dec (hl)
        jr z,puto1
        inc de                  ; as LDOS would have it
        or a
        jr nz,puto1
        dec de
puto1:  call sizeof
        ld (total),hl
        ld a,c
        ld (total+2),a
        or h
        or l
        jr nz,putsome
        call another
        ld hl,lname
        ld de,t_empty
        jp fail2
putsome:
        ld hl,lname             ; the name without password and drive
        ld de,rname
put1:   ld a,(hl)
        cp '.'
        jr z,put2
        cp ':'
        jr z,put2
        or a
        jr z,put2
        ld (de),a
        inc hl
        inc de
        jr put1
put2:   xor a
        ld (de),a
        ld a,'E'
        call putask
        ret c
        call hangup
        ld hl,header+1
        call num7
        ld a,l
        or a
        jr z,put3
        ld a,(always)
        or a
        jr nz,put3
        ld hl,t_onpc
        ld de,rname
        ld a,(group)
        or a
        jr z,put2a
        ld hl,t_ongroup
put2a:  call confirm2
        ret c
put3:   ld a,'P'
        call putask
        ret c
        ld hl,0
        ld (done),hl
        xor a
        ld (done+2),a
        ld hl,t_sending
        ld (doing),hl
        ld hl,(room)            ; the last piece of the memory, as the list of files is at the start
        ld de,buffer-piece
        add hl,de
        ld (where),hl
put4:   call progress
        call stopkey
        jr c,putstop
        call remains
        ld a,c
        or h
        or l
        jr z,put7
        ld de,piece
        ld (left),de
        call atmost
        push bc
        ld a,c                  ; that many sectors
        or a
        ld a,b
        jr z,put5
        inc a
put5:   ld b,a
        ld hl,(where)
        ex de,hl
put6:   push bc
        push de
        ld de,fcb
        call read
        pop de
        jr nz,putdisk
        ld hl,secbuf
        ld bc,256
        ldir
        pop bc
        djnz put6
        pop bc
        push bc
        ld hl,(where)
        call sendn
        pop bc
        ret c
        call advance
        jr put4
put7:   ld hl,header            ; is it saved?
        call reply
        ret c
        call hangup
        ld hl,t_sent
        ld de,rname
        call say2
        or a
        ret
putdisk: pop bc
        pop bc
        push af
        call another
        call hangup             ; the PC doesn't save what isn't complete
        pop af
        ld hl,lname
        jp diskfail2
putstop: call hangup
        ld hl,t_stopped
        jp fail

another: push af                ; a group goes on after this one
        ld a,1
        ld (goon),a
        pop af
        ret

; Asks "@Ename" or "@Pname size"
putask: ld hl,request
        ld (hl),'@'
        inc hl
        ld (hl),a
        inc hl
        ex de,hl
        cp 'P'
        ld hl,rname
        push af
        call copy0
        pop af
        jp nz,ask
        ld a,' '
        ld (de),a
        inc de
        push de
        ld hl,(total)
        ld a,(total+2)
        ld c,a
        call decimal
        pop de
        ld hl,digits
putask1: ld a,(hl)              ; from the first digit
        cp ' '
        jr nz,putask2
        inc hl
        jr putask1
putask2: call copy0
        jp ask

; What's left to do, in CHL
remains: ld hl,(total)
        ld de,(done)
        or a
        sbc hl,de
        ld a,(done+2)
        ld b,a
        ld a,(total+2)
        sbc a,b
        ld c,a
        ret
; BC is the smallest of CHL, piece and (left)
atmost: ld a,c
        ld bc,piece
        or a
        jr nz,atm1
        call smaller
atm1:   ld hl,(left)
smaller: or a
        sbc hl,bc
        ret nc
        add hl,bc
        ld b,h
        ld c,l
        ret
advance: ld hl,(done)           ; BC more are done
        add hl,bc
        ld (done),hl
        ret nc
        ld hl,done+2
        inc (hl)
        ret

progress:
        ld hl,t_nothing
        call say
        ld a,(group)
        or a
        jr z,progr1
        ld a,(member)           ; 3/12
        call saybyte
        ld a,'/'
        call dsp
        ld a,(members)
        call saybyte
        ld a,' '
        call dsp
progr1: ld hl,(doing)
        call print
        ld hl,rname
        call print
        ld a,' '
        call dsp
        ld hl,(done)
        ld a,(done+2)
        call saynum
        ld hl,t_of
        call print
        ld hl,(total)
        ld a,(total+2)
saynum: ld c,a
        call decimal
        ld hl,digits
sayn1:  ld a,(hl)
        cp ' '
        jp nz,print
        inc hl
        jr sayn1

; Puts lname in the FCB
parse:  ld a,(absent)
        or a
        jr z,parse0
        ld hl,lname             ; so keep NEWDOS/80 away from some drives
pars1:  ld a,(hl)
        cp ':'
        jr z,pars2
        or a
        jr z,pars3
        inc hl
        jr pars1
pars2:  inc hl
        ld a,(hl)
        call isabsent
        jr nc,parse0
        ld de,nodrive
        ld (de),a
        ld hl,t_nodisk
        jp fail2
; Without a drive it would look on all, and that never ends. So this looks on the others, and takes drive 0
; if the file isn't there
pars3:  ld (nameend),hl
        ld c,'0'
pars4:  ld a,c
        call isabsent
        jr c,pars5
        call parson
        jr c,pars6
        push bc
        ld hl,secbuf
        ld b,0
        call open
        push af
        ld de,fcb
        call z,close
        pop af
        pop bc
        jr z,pars6
        and 3fh
        cp 25                   ; there, but protected
        jr z,pars6
pars5:  inc c
        ld a,c
        cp '8'
        jr nz,pars4
        ld c,'0'
pars6:  call parson
        push af
        ld hl,(nameend)
        ld (hl),0
        pop af
        ret
parson: ld de,(nameend)         ; as parse0, on drive C
        ld a,c
        call ondrive1
        push bc
        call parse0
        pop bc
        ret
parse0: ld a,(lname)
        cp '*'                  ; that's a device
        jr z,parse1
        ld hl,lname
        ld de,parsing
        call copy0
        ex de,hl
        ld (hl),ENTER           ; NEWDOS/80 goes past a 0
        ld hl,parsing
        ld de,fcb
        call fspec
        jr nz,parse1
        ld b,a
        ld a,(notldos)
        or a
        ld a,b
        jr z,parse2
        ld a,(hl)               ; the others don't give it in A
parse2: cp '!'                  ; is there more after it?
        jr nc,parse1
        or a
        ret
parse1: ld hl,t_badname
        jp fail

; ---- The card ----

; Asks the PC what's in request, and gets the first 8 characters of the answer in header.
; Carry if there's no connection now, with a message
ask:    ld a,(model3)
        or a
        jr z,ask1
        ld a,(4210h)            ; the Model III has to let the card in. LDOS keeps this byte
        or 10h
        ld (4210h),a
        out (0ech),a
ask1:   ld hl,c_socket
        ld b,4
        call outs
        call finish
        ret c
        ld hl,t_socket
        jp nz,cardfail
        call inb
        ld (socket),a
        ld a,3                  ; connect
        call command
        ld hl,host
ask2:   ld a,(hl)
        inc hl
        or a
        jr z,ask3
        cp ':'
        jr z,ask4
        call outb
        jr ask2
ask3:   ld de,8089              ; the port, if there's none after the address
        jr ask5
ask4:   call num16
ask5:   xor a
        call outb
        ld a,e
        call outb
        ld a,d
        call outb
        call finish
        ret c
        ld hl,t_reach
        jp nz,cardfail2
        ld hl,request
        ld bc,0
ask6:   ld a,(hl)
        or a
        jr z,ask7
        inc hl
        inc bc
        jr ask6
ask7:   ld (hl),ENTER
        inc bc
        ld hl,request
        call sendn
        ret c
        ld hl,header
; Gets an answer of 8 characters at HL. Carry and its message if it isn't good
reply:  push hl
        ld bc,8
        call recvn
        pop hl
        ret c
        ld a,(hl)
        cp '+'
        ret z
        cp '-'
        jp nz,strange
        ld hl,errtext           ; what went wrong is in the rest
        ld bc,60
reply1: push bc
        call recv1
        pop bc
        jr c,reply2
        ld a,d
        or e
        jr z,reply2
        add hl,de
        ld a,c
        sub e
        ld c,a
        jr nz,reply1
reply2: ld (hl),0
        ld a,(request+1)        ; it doesn't want this file, but maybe the next
        cp 'P'
        call z,another
        cp 'G'
        call z,another
        call hangup
        ld hl,errtext
        jp fail

; Sends BC bytes from HL. Carry and a message if that doesn't work
sendn:  ld a,4
        call command
        ld a,c
        call outb
        ld a,b
        call outb
        xor a
        call outb
        call outb
send1:  ld a,(hl)
        call outb
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,send1
        call finish
        ret c
        ld hl,t_broke
        jp nz,cardfail2
        ld b,4
send2:  call inb
        djnz send2
        or a
        ret

; Gets BC bytes at HL. The card may give fewer than asked, so this goes on until they're all here
recvn:  push bc
        call recv1
        pop bc
        ret c
        ld a,d
        or e
        jr z,recvend
        push hl
        ld h,b
        ld l,c
        or a
        sbc hl,de
        ld b,h
        ld c,l
        pop hl
        add hl,de
        ld a,b
        or c
        jr nz,recvn
        ret
recvend: ld hl,t_closed
        call hangup
        jp fail

; Gets at most BC bytes at HL, which stays the same. DE is how many
recv1:  ld a,6
        call command
        xor a                   ; wait for them
        call outb
        ld a,c
        call outb
        ld a,b
        call outb
        xor a
        call outb
        call outb
        call finish
        ret c
        jr z,recv2
        ld hl,t_broke
        jp cardfail2
recv2:  call inb
        ld e,a
        call inb
        ld d,a
        call inb
        call inb
        push hl
        push de
        ld a,d
        or e
        jr z,recv4
recv3:  in a,(card)
        ld (hl),a
        inc hl
        dec de
        ld a,d
        or e
        jr nz,recv3
recv4:  pop de
        pop hl
        or a
        ret

; Ends the connection. Whatever happens is fine
hangup: push hl
        push bc
        push de
        ld a,(socket)
        inc a
        jr z,hang1
        ld a,8
        call command
        call finish1
        ld a,0ffh
        ld (socket),a
hang1:  pop de
        pop bc
        pop hl
        ret

; Command A for the socket
command: push af
        ld a,1
        call outb
        pop af
        call outb
        ld a,(socket)
outb:   out (card),a
        ret
inb:    in a,(card)
        ret
outs:   ld a,(hl)
        call outb
        inc hl
        djnz outs
        ret

; Waits until the card is done. NZ if it says that it went wrong. Carry and a message if BREAK is
; pressed or it takes more than a minute. Changes only A
finish: call finish1
        ret nc
        ld a,0ffh               ; don't bother it again
        ld (socket),a
        call release
        ld hl,t_noanswer
        jp fail
finish1: push bc
        push de
        ld de,40*256            ; D is about 1.5 seconds
fin1:   ld b,0
fin2:   ld a,(model3)
        or a
        jr nz,fin3
        ld a,(37e0h)            ; bit 5, on a Model I
        and 20h
        jr fin4
fin3:   in a,(0e0h)
        and 08h
fin4:   jr z,fin5
        djnz fin2
        ld a,(keys)
        and 04h                 ; BREAK
        jr nz,fin7
        dec e
        jr nz,fin1
        dec d
        jr nz,fin1
        jr fin6
fin7:   ld a,1
        ld (stopped),a
fin6:   pop de
        pop bc
        scf
        ret
fin5:   pop de
        pop bc
        call inb
        or a
        ret

; The card gives its error next. HL is the message
cardfail: push af
        ld a,0ffh
        ld (socket),a
        pop af
cardfail2: call inb
        push af
        call hangup
        call say
        pop af
        ld l,a
        ld h,0
        xor a
        push hl
        ld hl,t_error
        call print
        pop hl
        call saynum
        scf
        ret

; ---- The address of the PC ----

; Asks for it if there is none. Carry if there still is none
needaddr: ld a,(host)
        or a
        ret nz
        ld a,(full)
        or a
        jr z,askaddr
        ld hl,t_first1
        ld de,video+4*wide
        call put0
        ld hl,t_first2
        ld de,video+6*wide
        call put0
        ld hl,t_first3
        ld de,video+7*wide
        call put0
askaddr: ld hl,host             ; a copy, so that BREAK leaves it as it was
        ld de,newhost
        call copy0
        ld hl,t_address
        ld de,newhost
        ld b,38
        call edit
        ret c
        ld hl,newhost
        ld de,host
        ld bc,hostend-host
        ldir
; Puts it in the program on disk too
        ld hl,n_self
        ld de,fcb
        call fspec
        ld hl,secbuf
        ld b,0
        call open
        jr nz,nosave
        ld de,fcb
        call read
        jr nz,nosave2
        ld hl,secbuf+4          ; after the 4 bytes that start a part of a /CMD file
        ld de,begin
        ld b,host-begin
save1:  ld a,(de)               ; is that this program?
        cp (hl)
        ld a,31
        jr nz,nosave2
        inc hl
        inc de
        djnz save1
        ex de,hl
        ld bc,hostend-host
        ldir
        ld de,fcb
        ld bc,0
        call posn               ; and not @REW, as writing would then end the file here
        jr nz,nosave2
        call write
        jr nz,nosave2
        call close
        jr nz,nosave
        or a
        ret
nosave2: push af
        ld de,fcb
        call close
        pop af
nosave: ld hl,t_nosave          ; it works, but only for now
        call diskfail2
        ld a,(full)
        or a
        call nz,getkey
        or a
        ret

; ---- Messages and keys ----

; Messages are on the 15th line of the full screen, or on the line where the cursor is
say:    push hl
        ld a,(full)
        or a
        jr z,sayhere
        ld hl,video+14*wide
        ld (cursor),hl
sayhere: ld a,1dh               ; to the start of the line, and clear it
        call dsp
        ld a,1eh
        call dsp
        pop hl
print:  ld a,(hl)
        or a
        ret z
        call dsp
        inc hl
        jr print
say2:   push de                 ; HL, then DE
        call say
        pop hl
        jr print
saywait: ld hl,t_wait
        jr say
clearmsg: ld hl,t_nothing
        jr say
fail:   call say                ; HL is what went wrong
        scf
        ret
fail2:  call say2               ; HL, then DE
        scf
        ret
; LDOS tells what error A is, after HL
diskfail: ld hl,t_nothing
diskfail2: push af
        push hl
        call say
        pop hl
        ld a,(hl)
        or a
        ld a,' '
        call nz,dsp
        pop af
        and 3fh
        or 0c0h                 ; short, and come back
        call error
        ld a,(full)             ; it went to the next line
        or a
        jr nz,diskf2
        ld a,1bh                ; back up
        call dsp
diskf2: scf
        ret

; DE is there already. Carry if it shouldn't be replaced
confirm: ld de,lname
confirm2: ld (asking),de
        push hl
        ld h,d
        ld l,e
        call say
        pop hl
        call print
conf1:  call getkey
        cp 'Y'
        jr z,conf2
        cp 'N'
        jr z,conf4
        cp BREAK
        jr z,conf3
        cp 'A'                  ; yes to all
        jr nz,conf1
        ld a,(group)
        or a
        jr z,conf1
        ld (always),a
        or a
        ret
conf4:  call another
conf3:  ld hl,(asking)
        ld de,t_notdone
        jp fail2
conf2:  or a
        ret

; Lets someone change the text at DE, of at most B characters, after the question HL.
; Carry if BREAK is pressed
edit:   ld a,b
        ld (longest),a
        ld (question),hl
        ld (editing),de
ed1:    ld hl,(question)
        ld de,(editing)
        call say2
        ld a,'_'
        call dsp
        call getkey
        cp BREAK
        scf
        ret z
        ld hl,(editing)         ; HL goes to its end, and B is its length
        ld b,0
ed2:    ld c,(hl)
        inc c
        dec c
        jr z,ed3
        inc hl
        inc b
        jr ed2
ed3:    cp ENTER
        jr z,ed5
        cp LEFT
        jr z,ed4
        cp CLEAR
        jr z,ed6
        cp '!'
        jr c,ed1
        cp 5bh
        jr nc,ed1
        ld c,a
        ld a,(longest)
        cp b
        jr z,ed1
        ld (hl),c
        inc hl
        ld (hl),0
        jr ed1
ed4:    ld a,b
        or a
        jr z,ed1
        dec hl
        ld (hl),0
        jr ed1
ed5:    ld a,b
        or a
        jr z,ed1
        ret
ed6:    ld hl,(editing)
        ld (hl),0
        jr ed1

; Carry if BREAK is down
stopkey: ld a,(keys)
        and 04h
        ret z
        call release
        ld a,1
        ld (stopped),a
        scf
        ret
release: push bc                ; waits until it's up again and forgets about it
        push de
rel1:   ld a,(keys)
        and 04h
        jr nz,rel1
rel2:   call kbd
        or a
        jr nz,rel2
        pop de
        pop bc
        ret

; Waits for a key, in capitals. Arrows repeat, which the Model I doesn't do by itself
getkey: push hl
        push de
        push bc
gk1:    call kbd
        cp BREAK
        jr z,gkbreak
        or a
        jr nz,gk3
        ld bc,60
        call pause
        call isnewdos           ; NEWDOS/80 keeps BREAK for itself
        jr nz,gk1a
        ld a,(keys)
        and 04h
        jr nz,gkbreak
        ld (broke),a
        jr gk1a
gkbreak: call isnewdos
        ld a,BREAK
        jr nz,gk3
        ld hl,broke             ; just once until it's up again
        cp (hl)
        jr z,gk1a
        ld (hl),a
        jr gk3
gk1a:
        ld a,(held)
        or a
        jr z,gk1
        ld b,a
        ld a,(keys)
        and b
        jr nz,gk2
        ld (held),a
        jr gk1
gk2:    ld hl,(repeat)
        dec hl
        ld (repeat),hl
        ld a,h
        or l
        jr nz,gk1
        ld hl,40
        ld (repeat),hl
        ld a,(lastkey)
        jr gk5
gk3:    and 7fh
        cp 5bh
        jr nz,gk4
        ld a,UP
gk4:    cp 'a'
        jr c,gk6
        cp 'z'+1
        jr nc,gk6
        sub 20h
gk6:    ld (lastkey),a
        ld hl,arrows            ; which bit of the keyboard is it?
        ld b,4
gk7:    cp (hl)
        inc hl
        ld c,(hl)
        inc hl
        jr z,gk8
        djnz gk7
        ld c,0
gk8:    ld hl,held
        ld (hl),c
        ld hl,300
        ld (repeat),hl
gk5:    pop bc
        pop de
        pop hl
        ret
; NEWDOS/80 for the Model III can wait forever for a floppy drive if the computer has no controller for
; those, as with FreHD in a Model III without them. The Model III in TRS-IO++ has none either. It gives other
; answers, that NEWDOS/80 can handle, but there's no use in trying. So then this finds out which
; drives are meant to be floppy drives, from the table in the third sector of drive 0
nofdc:  call isnd3
        ret nz
        in a,(0f0h)
        inc a
        jr z,nofdc2
        in a,(0f1h)             ; does the controller remember a track?
        ld b,a
        ld a,55h
        out (0f1h),a
        ld c,0
nofdc1: dec c
        jr nz,nofdc1
        in a,(0f1h)
        ld c,a
        ld a,b
        out (0f1h),a
        ld a,c
        cp 55h
        ret z
nofdc2: ld hl,n_boot
        ld de,fcb
        call fspec
        ld hl,secbuf
        ld b,0
        call open
        ret nz
        call readsec
        call z,readsec
        call z,readsec
        ret nz
        ld hl,secbuf+2          ; 16 bytes for each drive
        ld de,16
        ld b,8
nofdc3: ld a,(hl)
        and 10h                 ; a hard disk
        sub 1                   ; carry if it isn't
        rr c
        add hl,de
        djnz nofdc3
        ld a,c
        ld (absent),a
        ret

; Carry if drive A, such as '1', is one of those. Keeps all but the flags
isabsent: push bc
        push af
        sub '0'
        cp 8
        jr nc,isabs2            ; no carry
        ld b,a
        inc b
        ld a,(absent)
isabs1: rrca
        djnz isabs1
        pop bc
        ld a,b
        pop bc
        ret
isabs2: pop bc
        ld a,b
        pop bc
        or a
        ret

; Z on NEWDOS/80 for the Model III
isnd3:  ld a,(model3)
        dec a
        ret nz
isnewdos: ld a,(ndver)          ; and this is Z on that for the Model I too
        cp 82h
        ret
arrows: defb UP,08h,DOWN,10h,LEFT,20h,RIGHT,40h

; ---- Numbers and words ----

; 7 digits at HL, to CHL
num7:   ex de,hl
        ld hl,0
        ld c,0
        ld b,7
num7a:  push bc
        push de
        ld a,c                  ; 10 times AHL
        ld d,h
        ld e,l
        add hl,hl
        adc a,a
        add hl,hl
        adc a,a
        add hl,de
        adc a,c
        add hl,hl
        adc a,a
        pop de
        ld c,a
        ld a,(de)
        inc de
        sub '0'
        add a,l
        ld l,a
        jr nc,num7b
        inc h
        jr nz,num7b
        inc c
num7b:  ld a,c
        pop bc
        ld c,a
        djnz num7a
        ret

; 2 digits at HL, to A. HL goes past them
num2:   ld a,(hl)
        inc hl
        sub '0'
        ld b,a
        add a,a
        add a,a
        add a,b
        add a,a
        add a,(hl)
        inc hl
        sub '0'
        ret

; The digits at HL, to DE
num16:  ld de,0
num16a: ld a,(hl)
        sub '0'
        ret c
        cp 10
        ret nc
        push hl
        ld h,d
        ld l,e
        add hl,hl
        add hl,hl
        add hl,de
        add hl,hl
        ld e,a
        ld d,0
        add hl,de
        ex de,hl
        pop hl
        inc hl
        jr num16a

; A below 100, as 1 or 2 digits at HL
dec2:   ld b,'0'
dec2a:  sub 10
        jr c,dec2b
        inc b
        jr dec2a
dec2b:  add a,'0'+10
        ld c,a
        ld a,b
        cp '0'
        jr z,dec2c
        ld (hl),a
        inc hl
dec2c:  ld (hl),c
        inc hl
        ret
dec2v:  ex de,hl
        call dec2
        ex de,hl
        ret

; CHL as 7 places in digits, with spaces before it and a 0 after it
decimal: ld de,digits
        ld ix,powers
        ld b,7
deca:   push bc
        ld b,'0'
decb:   ld a,l                  ; CHL minus the power
        sub (ix+0)
        ld l,a
        ld a,h
        sbc a,(ix+1)
        ld h,a
        ld a,c
        sbc a,(ix+2)
        ld c,a
        jr c,decc
        inc b
        jr decb
decc:   ld a,l
        add a,(ix+0)
        ld l,a
        ld a,h
        adc a,(ix+1)
        ld h,a
        ld a,c
        adc a,(ix+2)
        ld c,a
        ld a,b
        ld (de),a
        inc de
        inc ix
        inc ix
        inc ix
        ld a,c
        pop bc
        ld c,a
        djnz deca
        xor a
        ld (de),a
        ld hl,digits
        ld b,6
decd:   ld a,(hl)
        cp '0'
        ret nz
        ld (hl),' '
        inc hl
        djnz decd
        ret
powers: defb 40h,42h,0fh, 0a0h,86h,01h, 10h,27h,0, 0e8h,3,0, 100,0,0, 10,0,0, 1,0,0

copy0:  ld a,(hl)               ; text with a 0 after it, from HL to DE. DE ends at the 0
        ld (de),a
        or a
        ret z
        inc hl
        inc de
        jr copy0

skip:   ld a,(hl)               ; past spaces
        cp ' '
        ret nz
        inc hl
        jr skip

capital: ld a,(hl)
        cp 'a'
        ret c
        cp 'z'+1
        ret nc
        sub 20h
        ret

; Z if the word at HL is the one at DE. Then HL goes past it
word:   push hl
word1:  ld a,(de)
        or a
        jr z,word2
        ld b,a
        call capital
        cp b
        jr nz,word3
        inc hl
        inc de
        jr word1
word2:  ld a,(hl)               ; it has to end there
        cp '!'
        jr nc,word3
        pop de
        xor a
        ret
word3:  pop hl
        or 1
        ret

; The next name on the command line, to DE. Z if there is none
argument: call skip
        ld b,24
arg1:   call capital
        cp '!'
        jr c,arg2
        ld (de),a
        inc hl
        inc de
        djnz arg1
arg2:   xor a
        ld (de),a
        ld a,b
        cp 24
        ret

; Shows DE and stops, for what can't go on
quitwith: ex de,hl
        call print
        ld a,ENTER
        call dsp
; With the ROM of a Model 4, NEWDOS/80 for the Model III clears the first byte of abort when ENTER is held a
; moment: it keeps other things where that ROM has the number of the key
failure: call isnd3
        jp nz,abort
        ld a,3eh                ; as in 3E 43 EF: LD A,43H and RST 28H
        ld (abort),a
        jp abort

; ---- Text ----

c_socket: defb 1,1,1,1
w_get:  defb "GET",0
w_put:  defb "PUT",0
w_send: defb "SEND",0
w_wait: defb "WAIT",0
r_wait: defb "@W",0
n_self: defb "DRIVE/CMD",ENTER
n_boot: defb "BOOT/SYS:0",ENTER
n_dir:  defb "DIR/SYS:"
n_dirdrv: defb "0",ENTER
t_title: defb "TRSDRIVE "
        include "version.inc"    ; "0.17.1", from trsdrive.py by way of build.py
        defb 0
t_cloud: defb "GOOGLE DRIVE",0
t_disk: defb "DISK IN DRIVE ",0
t_page: defb "PAGE ",0
t_of:   defb " OF ",0
t_ckeys: defb "ENTER GET  SPACE MARK  M GROUP/ALL  S SEND  A ADDRESS  Q QUIT",0
t_dkeys: defb "ENTER SEND  SPACE MARK  M GROUP/ALL  0-7 DRIVE  G GOOGLE  Q QUIT",0
t_all:  defb "*/*",0
t_which: defb "MARK WHICH FILES, SUCH AS */BAS: ",0
t_marked: defb "FILES MARKED: ",0
t_enter: defb ". ENTER SENDS THEM.",0
t_waiting: defb "WAITING FOR FILES FROM THE PC. BREAK STOPS.",0
t_waited: defb "STOPPED WAITING.",0
t_already: defb " IS ON THE DISK ALREADY.",0
t_old:  defb "THE PC NEEDS A NEWER TRSDRIVE FOR THIS.",0
t_entget: defb ". ENTER GETS THEM.",0
t_ondrive: defb "SAVE THEM ON WHICH DRIVE (0-7)?",0
t_filessaved: defb "FILES SAVED: ",0
t_unsaved: defb "   NOT SAVED: ",0
t_thergroup: defb " IS ON THE DISK. REPLACE IT (Y/N/A=ALL)?",0
t_nomatch: defb "THERE ARE NO FILES LIKE THAT.",0
t_whichdrive: defb "ADD THE DRIVE, SUCH AS */BAS:1.",0
t_filessent: defb "FILES SENT: ",0
t_unsent: defb "   NOT SENT: ",0
t_still: defb ", STILL MARKED",0
t_wait: defb "ONE MOMENT...",0
t_nothing: defb 0
t_saveas: defb "SAVE AS: ",0
t_there: defb " IS ON THE DISK. REPLACE IT (Y/N)?",0
t_onpc: defb " IS THERE. REPLACE IT AND KEEP THE OLD ONE (Y/N)?",0
t_ongroup: defb " IS THERE. REPLACE, KEEP THE OLD ONE (Y/N/A=ALL)?",0
t_getting: defb "GETTING ",0
t_sending: defb "SENDING ",0
t_saved: defb "SAVED ",0
t_sent: defb "SENT ",0
t_notdone: defb " NOT REPLACED.",0
t_stopped: defb "STOPPED. IT ISN'T SAVED.",0
t_notsaved: defb "NOT SAVED:",0
t_empty: defb " IS EMPTY.",0
t_nofiles: defb "THERE ARE NO FILES ON THIS DISK.",0
t_nodisk: defb "THERE'S NO DISK IN DRIVE ",0
t_badname: defb "THAT ISN'T A NAME FOR A FILE.",0
t_socket: defb "THE TRS-IO CARD ISN'T READY.",0
t_reach: defb "I CAN'T REACH THE PC. IS TRSDRIVE RUNNING?",0
t_broke: defb "THE CONNECTION BROKE.",0
t_closed: defb "THE CONNECTION BROKE. IT ISN'T COMPLETE.",0
t_noanswer: defb "NO ANSWER FROM THE PC.",0
t_strange: defb "THAT ANSWER ISN'T FROM TRSDRIVE. CHECK THE ADDRESS.",0
t_error: defb " ERROR ",0
t_address: defb "ADDRESS OF THE PC: ",0
t_nosave: defb "I CAN'T KEEP THE ADDRESS:",0
t_first1: defb "   WHICH PC HAS YOUR FILES?",0
t_first2: defb "   THE TRSDRIVE WINDOW ON THE PC SHOWS ITS ADDRESS, SUCH AS",0
t_first3: defb "   192.168.1.23. YOU ONLY HAVE TO TYPE IT ONCE.",0
; How init and open start in DOSPLUS 3.5 for the Model III, which has its version only on the disk
dosplus3: defb 3eh,14h,0efh,00h,3eh,13h,0efh,00h
dosplus3end:
t_ldos: defb "DRIVE NEEDS LDOS 5, NEWDOS/80 2 OR DOSPLUS 3.5.",0
t_memory: defb "THERE ISN'T ENOUGH MEMORY FOR DRIVE.",0
t_usage: defb "DRIVE                   LIST OF FILES",ENTER
        defb "DRIVE GET NAME/EXT      GET A FILE",ENTER
        defb "DRIVE GET NAME/EXT NEWNAME/EXT:1",ENTER
        defb "DRIVE GET */BAS :1      GET A GROUP",ENTER
        defb "DRIVE GET */* :1        GET EVERYTHING",ENTER
        defb "DRIVE PUT NAME/EXT:1    SEND A FILE",ENTER
        defb "DRIVE PUT */BAS:1       SEND A GROUP",ENTER
        defb "DRIVE PUT :1            SEND A WHOLE DISK",ENTER
        defb "DRIVE WAIT :1           TAKE WHAT THE PC SENDS",0

; ---- What changes ----

model3: defb 0
notldos: defb 0                 ; 1 for NEWDOS/80 and DOSPLUS
full:   defb 0                  ; 1 for the full screen
view:   defb 0                  ; 0 for the files of the PC, 1 for those on the disk
drive:  defb "0.",0
fresh:  defb 0                  ; 1 if the directory is in the buffer
page:   defb 1,0
pages:  defb 1
nrows:  defb 0
sel:    defb 0
fetch:  defb 'G'                ; how to ask for a file: S for one that the PC sends
waiting: defb 0                 ; 1 for DRIVE WAIT
stopped: defb 0                 ; 1 if BREAK was pressed
reason: defb 0                  ; what to tell the PC: S for saved, T for there already, N for not saved
group:  defb 0                  ; 1 while it sends a group
picks:  defb 0,0                ; how many places the list of names has, of files of the PC
target: defb 0                  ; the drive for those, or 0 for any
always: defb 0                  ; 1 to replace all that are there
made:   defb 0                  ; 1 if there's a new file on the disk
socket: defb 0ffh
held:   defb 0
absent: defb 0                  ; a bit for each drive that nofdc found, 0 for none
nodrive: defb "0.",0
nameend: defw 0
broke:  defb 0                  ; 1 while BREAK is down, for isnewdos
lastkey: defb 0
repeat: defw 0
endprog:
; From here on it isn't in the file
cmdline: equ endprog
room:   equ cmdline+2
index:  equ room+2
count:  equ index+2             ; and a place that DE gets too
first:  equ count+2             ; where the list has the first of this page
wanted: equ first+2
having: equ wanted+11
spare:  equ having+11
some:   equ spare+1
members: equ some+1             ; how many files the group has, and which one this is
member: equ members+1
sent:   equ member+1
next1:  equ sent+1
togo:   equ next1+2
goon:   equ togo+1              ; 1 if the next file may go better
asking: equ goon+1
replace: equ asking+2
mood:   equ replace+1            ; 1 if the line about waiting is on the screen, 2 if it's about what's wrong
total:  equ mood+1
done:   equ total+3
doing:  equ done+3
where:  equ doing+2
left:   equ where+2
longest: equ left+2
question: equ longest+1
editing: equ question+2
digits: equ editing+2
header: equ digits+8
request: equ header+8
rname:  equ request+48
lname:  equ rname+26
newhost: equ lname+28
parsing: equ newhost+40
errtext: equ parsing+28
fcb:    equ errtext+62
rows:   equ fcb+32
stack:  equ rows+rowlen*perpage+300
secbuf: equ stack
buffer: equ secbuf+256
