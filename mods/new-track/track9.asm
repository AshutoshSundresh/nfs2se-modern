; Ninth menu track. Assembled flat at SECTION_VA; the jump table at the start is read by install_track.py.
; Menu index 8 = track number 9.
bits 32
org SECTION_VA

SPRINTF equ 0x483454

    dd idx_to_num, num_to_idx, logo_x, stats_name, prh_name, info_lang, info_level, race_name
    dd previews, info_names, rec_names, km, miles, load_names, name_list, badge
    dd race_traffic, menu_traffic, menu2_traffic, traffic_label

; 0x40c887: ax = menu index -> ax = track number
idx_to_num:
    cwde
    cmp eax, 8
    jbe .ok
    xor eax, eax
.ok:
    mov eax, [numbers + eax*4]
    ret

; 0x41f460: eax = track number -> eax = menu index
num_to_idx:
    cmp eax, 9
    jbe .ok
    xor eax, eax
.ok:
    mov eax, [indexes + eax*4]
    ret

; 0x41f0f9: ax = menu index -> ax = logo x position
logo_x:
    cwde
    cmp eax, 8
    jbe .ok
    xor eax, eax
.ok:
    movsx eax, word [logo_xs + eax*2]
    ret

; 0x41fe3d: ax = menu index (+0x14 for the default records), edx = buffer
stats_name:
    cmp ax, 8
    je .stf
    cmp ax, 0x1c
    je .ssf
    push ebx
    push ecx
    push esi
    push edi
    push ebp
    jmp 0x41fe42
.stf:
    push ext_stf
    jmp .go
.ssf:
    push ext_ssf
.go:
    push s_race
    push dword [0x11151a4]
    push fmt3
    push edx
    jmp name_common

; 0x429556: same, for the per-car statistics; 'b' prefix for the backward direction
prh_name:
    cmp ax, 8
    je .stf
    cmp ax, 0x1c
    je .ssf
    push ebx
    push ecx
    push esi
    push edi
    push ebp
    jmp 0x42955b
.stf:
    push ext_stf
    jmp .go
.ssf:
    push ext_ssf
.go:
    push s_prh
    push dword [0x11151bc]
    cmp dword [0x1113f08], 1
    je .back
    push fmt3
    push edx
    jmp name_common
.back:
    push fmtb
    push edx

; five sprintf arguments pushed; keeps every register but returns eax as passed in
name_common:
    mov [saved_eax], eax
    mov [saved_ecx], ecx
    mov [saved_edx], edx
    call SPRINTF
    add esp, 20
    mov eax, [saved_eax]
    mov ecx, [saved_ecx]
    mov edx, [saved_edx]
    cwde
    ret

; 0x42104d: info screen, location text image
info_lang:
    cmp esi, 8
    jne .stock
    mov eax, 0x4a9c71       ; "engl"
    jmp .draw
.stock:
    mov eax, [esp + eax]
.draw:
    call 0x40b25e
    jmp 0x421055

; 0x421074: info screen, difficulty text id
info_level:
    cmp esi, 8
    jne .stock
    mov eax, 164 << 16      ; "advanced"
    jmp 0x42107b
.stock:
    mov eax, [esp + esi*2 + 0x18e]
    jmp 0x42107b

; 0x41aef0: track name text id during the race
race_name:
    cmp eax, 8
    jne .stock
    mov eax, NAME_ID
    jmp .done
.stock:
    add eax, 0x40
.done:
    mov edx, 0x7a
    jmp 0x41aef8

; No traffic: menu index 8 takes the same branches as index 0 (Proving Grounds).
%macro no_traffic 3             ; name, address when traffic is off, address otherwise
%1:
    cmp byte [0x1114a90], 0
    je %2
    cmp byte [0x1114a90], 8
    je %2
    jmp %3
%endmacro

no_traffic race_traffic, 0x40baa3, 0x40b99b     ; 0x40b98e: race setup
no_traffic menu_traffic, 0x4142a5, 0x414613     ; 0x414298: grey out the menu row
no_traffic menu2_traffic, 0x4167bd, 0x416932    ; 0x416925: same, other menu

; 0x415307: option text id in dx, esi = menu row. The greyed-out traffic row reads "off".
traffic_label:
    cmp dword [esi + 0x0c], 0x1114ad8   ; the traffic setting
    jne LABEL_NEXT
    cmp byte [0x1114a90], 0
    je .off
    cmp byte [0x1114a90], 8
    jne LABEL_NEXT
.off:
    mov dx, 0xdb
    mov eax, [esp + 0x68]
    cmp ax, 1
    jmp 0x41530f

align 4
numbers     dd 0, 2, 4, 5, 3, 6, 7, 8, 9    ; replaced by the exe's own table for 0-7
indexes     dd 0, 0, 0, 0, 0, 0, 0, 0, 0, 8 ; replaced by the exe's own table for 0-8
previews    times 8 dd 0
            dd s_trk9
info_names  times 8 dd 0
            dd s_race
rec_names   times 8 dd 0
            dd s_race
km          times 8 dd 0
            dd s_km
miles       times 8 dd 0
            dd s_miles
load_names  times 9 dd 0
            dd s_race
logo_xs     times 8 dw 0
            dw LOGO_X
name_list   dw 0x40, 0x41, 0x42, 0x43, 0x44, 0x45, 0x46, 0x47, NAME_ID, 0
badge       db "rwy", 0
s_trk9      db "trk9", 0
s_race      db "race", 0
s_prh       db "prh09", 0
s_km        db KM, 0
s_miles     db MILES, 0
ext_stf     db ".stf", 0
ext_ssf     db ".ssf", 0
fmt3        db "%s%s%s", 0
fmtb        db "%sb%s%s", 0
align 4
saved_eax   dd 0
saved_ecx   dd 0
saved_edx   dd 0
tables      equ numbers
    dd numbers, indexes, logo_xs
