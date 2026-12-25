; New section for the M12's Showcase page. SECTION_VA comes from patch_showcase.py, which also copies the
; stock entries into the four tables and strips the address list at the end.
bits 32
org SECTION_VA

CAR         equ 0x1114A9F       ; selected car
GET_TEXT    equ 0x4202D9
DRAW_TEXT   equ 0x40AC42
GRAPH_ITEM  equ 0x4ACC6B        ; bit 0 = greyed out

%macro room 2                   ; pad the block that starts at %1 to %2 bytes
    times %2 - ($ - %1) db 0
%endmacro

history:    times 12 dd 0
            dd s_history
info:       times 12 dd 0
            dd s_info
slides:     times 12 dd 0
            dd s_slides
videos:     times 12 dd 0
            dd s_video
s_info:     db "m12", 0
s_slides:   db "sldm12", 0
s_history:  db "hism12", 0
s_video:    db "m12av", 0
            align 4, db 0

stat_entry:                     ; stats page, edx = car: the M12 uses the Isdera's layout with its own values
    push ebx
    push ecx
    push esi
    push edi
    sub esp, 0x90
    mov byte [stat_flag], 0
    cmp edx, 12
    jb .stock
    mov byte [stat_flag], 1
.stock:
    cmp edx, 11
    jbe .go
    mov edx, 11
.go:
    jmp 0x4181A4
    room stat_entry, 56

leave_showcase:                 ; the M12 is number 12 inside the Showcase and 15 outside
    cmp ebx, 0x4ACB2B
    jne .stock
    cmp byte [CAR], 12
    jne .stock
    mov byte [CAR], 15
.stock:
    mov eax, [esp+0x26]
    sar eax, 16
    jmp 0x414CE4
    room leave_showcase, 48

showcase_button:                ; stock greys Graph and Showcase out for cars above 11
    cmp byte [CAR], 11
    jbe 0x411CFA
    cmp byte [CAR], 15
    jne 0x4119D5
    or byte [GRAPH_ITEM], 1
    jmp 0x411CFA
    room showcase_button, 40

enter_showcase:
    xor eax, eax
    mov al, [CAR]
    cmp al, 15
    jne .go
    mov al, 12
    mov byte [CAR], 12
.go:
    jmp 0x417A3B
    room enter_showcase, 32

s_caption1: db "W8 Twin Turbo", 0
s_caption2: db "W2", 0
s_caption3: db "M12 ASR", 0
s_1971:     db "1971: Company founded", 0
s_1978:     db "1978: W2 prototype", 0
s_1989:     db "1989: W8 Twin Turbo", 0
s_1992:     db "1992: Avtech WX-3", 0
s_1995:     db "1995: M12 unveiled", 0
s_1996:     db "1996: M12 production", 0
            align 4, db 0
timeline:   dd s_1971, s_1978, s_1989, s_1992, s_1995, s_1996
history_flag: db 0
            align 4, db 0

%macro caption 3
    mov ecx, 0x12
    mov ebx, %1
    mov edx, %2
    mov eax, %3
    push 2
    push 3
    call DRAW_TEXT
%endmacro

history_captions:               ; esi = car
    cmp esi, 12
    jb .stock
    mov byte [history_flag], 1
    mov esi, 12
    caption 0xC8, 0xEC, s_caption1
    caption 0x15E, 0x29, s_caption2
    caption 0x15E, 0xEC, s_caption3
    jmp 0x41710E
.stock:
    mov byte [history_flag], 0
    push 2
    mov ebx, 0xC8
    jmp 0x4170A5
    room history_captions, 160

timeline_text:                  ; eax = text id: the M12 borrows the McLaren's timeline, ids 814-819
    cmp byte [history_flag], 0
    je .stock
    mov edx, eax
    sub edx, 814
    cmp edx, 6
    jae .stock
    mov eax, [edx*4+timeline]
    ret
.stock:
    jmp GET_TEXT
    room timeline_text, 48

graph_button:                   ; the graphs have no data for the M12: keep them greyed out
    mov ah, [GRAPH_ITEM]
    and ah, 0xFE
    cmp byte [CAR], 15
    jne .go
    or ah, 1
.go:
    jmp 0x411D3F
    room graph_button, 40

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
     align 4, db 0
stats:      dd v0, v1, v2, v3, v4, v5, v6, v7, v8, v9, v10, v11, v12, v13, v14, v15, v16, v17, v18
stat_flag:  db 0
            align 4, db 0

stat_text:                      ; eax = text id. edx must survive: menu drawing uses it as a position
    push edx
    cmp byte [stat_flag], 0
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
.general:
    mov eax, [edx*4+stats]
    pop edx
    ret
.performance:
    add edx, 7
    mov eax, [edx*4+stats]
    pop edx
    ret
.mechanical:
    add edx, 12
    mov eax, [edx*4+stats]
    pop edx
    ret
    room stat_text, 112

    ; address list, not part of the section
    dd history, info, slides, videos, stat_entry, leave_showcase, showcase_button, enter_showcase
    dd history_captions, timeline_text, graph_button, stat_text
