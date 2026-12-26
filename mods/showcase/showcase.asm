; New section for the added cars' Showcase pages. SECTION_VA comes from patch_showcase.py, which also copies the
; stock entries into the four tables and strips the address list at the end.
bits 32
org SECTION_VA

CAR         equ 0x1114A9F       ; selected car
GET_TEXT    equ 0x4202D9
DRAW_TEXT   equ 0x40AC42
; The added cars are 15 and up in the game, and 12 and up in the Showcase
FIRST       equ 15
FIRST_PAGE  equ 12
CARS        equ 3               ; Vector M12, Bugatti EB110 SS, Bugatti EB 18/3 Chiron

history:    times 12 dd 0
            dd m12_history, eb_history, eb_history
info:       times 12 dd 0
            dd m12_info, eb_info, ch_info
slides:     times 12 dd 0
            dd m12_slides, eb_slides, ch_slides
videos:     times 12 dd 0
            dd m12_video, eb_video, ch_video
m12_info:    db "m12", 0
m12_slides:  db "sldm12", 0
m12_history: db "hism12", 0
m12_video:   db "m12av", 0
eb_info:     db "eb11", 0
eb_slides:   db "sldeb11", 0
eb_history:  db "hiseb11", 0
eb_video:    db "eb11av", 0
ch_info:     db "eb18", 0
ch_slides:   db "sldeb18", 0
ch_video:    db "eb18av", 0
            align 4, db 0

stat_entry:                     ; stats page, edx = car: added cars use the Isdera's layout with their own values
    push ebx
    push ecx
    push esi
    push edi
    sub esp, 0x90
    mov byte [stat_page], 0
    cmp edx, FIRST_PAGE
    jb .stock
    mov [stat_page], dl
    sub byte [stat_page], FIRST_PAGE-1
.stock:
    cmp edx, 11
    jbe .go
    mov edx, 11
.go:
    jmp 0x4181A4

leave_showcase:                 ; back to the car's number outside the Showcase
    cmp ebx, 0x4ACB2B
    jne .stock
    cmp byte [CAR], FIRST_PAGE
    jb .stock
    cmp byte [CAR], FIRST_PAGE+CARS-1
    ja .stock
    add byte [CAR], FIRST-FIRST_PAGE
.stock:
    mov eax, [esp+0x26]
    sar eax, 16
    jmp 0x414CE4

showcase_button:                ; stock greys the Showcase button out for cars above 11
    cmp byte [CAR], 11
    jbe 0x411CFA
    cmp byte [CAR], FIRST
    jb 0x4119D5
    cmp byte [CAR], FIRST+CARS-1
    ja 0x4119D5
    jmp 0x411CFA

enter_showcase:
    xor eax, eax
    mov al, [CAR]
    cmp al, FIRST
    jb .go
    cmp al, FIRST+CARS-1
    ja .go
    sub al, FIRST-FIRST_PAGE
    mov [CAR], al
.go:
    jmp 0x417A3B

; History page: three captions, then six lines of timeline. Both Bugattis share one page.
m12_h0:     db "W8 Twin Turbo", 0
m12_h1:     db "W2", 0
m12_h2:     db "M12 ASR", 0
m12_t0:     db "1971: Company founded", 0
m12_t1:     db "1978: W2 prototype", 0
m12_t2:     db "1989: W8 Twin Turbo", 0
m12_t3:     db "1992: Avtech WX-3", 0
m12_t4:     db "1995: M12 launched", 0
m12_t5:     db "1996: M12 production", 0
eb_h0:      db "EB110 SS", 0
eb_h1:      db "Type 57SC Atlantic", 0
eb_h2:      db "Type 73A", 0
eb_t0:      db "1909: Company founded", 0
eb_t1:      db "1936: Type 57SC Atlantic", 0
eb_t2:      db "1987: Company revived", 0
eb_t3:      db "1991: EB110 GT", 0
eb_t4:      db "1998: EB118", 0
eb_t5:      db "1999: EB 18/3 Chiron Concept", 0
            align 4, db 0
captions:   dd m12_h0, m12_h1, m12_h2
            dd eb_h0, eb_h1, eb_h2
            dd eb_h0, eb_h1, eb_h2
timeline:   dd m12_t0, m12_t1, m12_t2, m12_t3, m12_t4, m12_t5
            dd eb_t0, eb_t1, eb_t2, eb_t3, eb_t4, eb_t5
            dd eb_t0, eb_t1, eb_t2, eb_t3, eb_t4, eb_t5
history_page: db 0              ; 1 = first added car, 0 = a stock car
            align 4, db 0

%macro caption 3
    lea eax, [esi+esi*2]
    mov eax, [eax*4+captions-FIRST_PAGE*12+%3*4]
    mov ecx, 0x12
    mov ebx, %1
    mov edx, %2
    push 2
    push 3
    call DRAW_TEXT
%endmacro

history_captions:               ; esi = car
    cmp esi, FIRST_PAGE
    jb .stock
    lea eax, [esi-FIRST_PAGE+1]
    mov [history_page], al
    caption 0xC8, 0xEC, 0
    caption 0x15E, 0x29, 1
    caption 0x15E, 0xEC, 2
    jmp 0x41710E
.stock:
    mov byte [history_page], 0
    push 2
    mov ebx, 0xC8
    jmp 0x4170A5

; Cars of one make share a history page: like stock, previous and next treat the pair as one car
EB110_PAGE  equ 13
CHIRON_PAGE equ 14
history_previous:               ; ebx = car
    cmp ebx, 10
    je 0x41744D
    cmp ebx, CHIRON_PAGE
    jne 0x417370
    mov dword [esp+0x1FC], EB110_PAGE
    jmp 0x417370

history_next:                   ; esi = car
    cmp esi, 9
    je 0x41757D
    cmp esi, EB110_PAGE
    jne 0x4174B5
    mov dword [esp+0x1FC], CHIRON_PAGE
    jmp 0x4174B5

timeline_text:                  ; eax = text id: added cars borrow the McLaren's timeline, ids 814-819
    cmp byte [history_page], 0
    je .stock
    cmp eax, 814
    jb .stock
    cmp eax, 819
    ja .stock
    push edx
    movzx edx, byte [history_page]
    imul edx, 6
    add edx, eax
    mov eax, [edx*4+timeline-(6+814)*4]
    pop edx
    ret
.stock:
    jmp GET_TEXT

; Stats page of each car
v0:  db "$184,000", 0           ; general, ids 442-448
v1:  db "production", 0
v2:  db "3600 lbs", 0
v3:  db "42% / 58%", 0
v4:  db "188.2 in.", 0
v5:  db "79.5 in.", 0
v6:  db "44.5 in.", 0
v7:  db "190 mph", 0            ; performance, ids 611-615
v8:  db "4.8 sec", 0
v9:  db "10.0 sec", 0
v10: db "manual", 0
v11: db "5 speed", 0
v12: db "48 valve, V-12", 0     ; mechanical, ids 534-540
v13: db "5707 cc", 0
v14: db "490 bhp @ 6800 rpm", 0
v15: db "425 lb-ft @ 5200 rpm", 0
v16: db "7600 rpm", 0
v17: db "12.6 in. / 12.2 in.", 0
v18: db "235/40ZR18 / 325/30ZR18", 0

e0:  db "$600,000", 0
e1:  db "production", 0
e2:  db "3126 lbs", 0
e3:  db "n/a", 0
e4:  db "173.2 in.", 0
e5:  db "76.4 in.", 0
e6:  db "44.3 in.", 0
e7:  db "218 mph", 0
e8:  db "3.2 sec", 0
e9:  db "n/a", 0
e10: db "manual", 0
e11: db "6 speed", 0
e12: db "60 valve, V-12, Quad Turbo", 0
e13: db "3499 cc", 0
e14: db "611 bhp @ 8250 rpm", 0
e15: db "479 lb-ft @ 4200 rpm", 0
e16: db "8700 rpm", 0
e17: db "12.7 in. / 12.7 in.", 0
e18: db "245/40ZR18 / 325/30ZR18", 0

c0:  db "not for sale", 0
c1:  db "prototype", 0
c2:  db "3748 lbs", 0
c3:  db "n/a", 0
c4:  db "174.0 in.", 0
c5:  db "78.5 in.", 0
c6:  db "45.3 in.", 0
c7:  db "205 mph (est)", 0
c8:  db "n/a", 0
c9:  db "n/a", 0
c10: db "manual", 0
c11: db "5 speed", 0
c12: db "72 valve, W-18", 0
c13: db "6255 cc", 0
c14: db "555 bhp @ 6800 rpm", 0
c15: db "479 lb-ft @ 4000 rpm", 0
c16: db "n/a", 0
c17: db "n/a", 0
c18: db "265/30ZR20 / 335/30ZR20", 0
     align 4, db 0
STATS       equ 19              ; values per car
stats:      dd v0, v1, v2, v3, v4, v5, v6, v7, v8, v9, v10, v11, v12, v13, v14, v15, v16, v17, v18
            dd e0, e1, e2, e3, e4, e5, e6, e7, e8, e9, e10, e11, e12, e13, e14, e15, e16, e17, e18
            dd c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15, c16, c17, c18
stat_page:  db 0                ; 1 = first added car, 0 = a stock car
            align 4, db 0

stat_text:                      ; eax = text id. edx must survive: menu drawing uses it as a position
    push edx
    cmp byte [stat_page], 0
    je .stock
    mov edx, eax
    sub edx, 442
    cmp edx, 7
    jb .general
    mov edx, eax
    sub edx, 611
    cmp edx, 5
    jb .performance
    mov edx, eax
    sub edx, 534
    cmp edx, 7
    jb .mechanical
.stock:
    pop edx
    jmp GET_TEXT
.mechanical:
    add edx, 5
.performance:
    add edx, 7
.general:
    movzx eax, byte [stat_page]
    imul eax, STATS
    add eax, edx
    mov eax, [eax*4+stats-STATS*4]
    pop edx
    ret

    ; address list, not part of the section
    dd history, info, slides, videos, stat_entry, leave_showcase, showcase_button, enter_showcase
    dd history_captions, timeline_text, stat_text, history_previous, history_next
