; Extra menu tracks. The tables and names come from patch_track.py, which also reads the address list at the start.
; Menu indexes 0-7 are the stock tracks, 8 to LAST the added ones.
bits 32
org CODE_VA

SPRINTF equ 0x483454
TRACK equ 0x1113490             ; number of the track being raced

    dd idx_to_num, num_to_idx, logo_x, stats_name, prh_name, info_lang, info_level, race_name
    dd race_traffic, menu_traffic, menu2_traffic, traffic_label, tuning, start_camera, traffic_car
    dd ground_search, ground_next, ground_previous, col_name, fog

; 0x40c887: ax = menu index -> ax = track number
idx_to_num:
    cwde
    cmp eax, LAST
    jbe .ok
    xor eax, eax
.ok:
    mov eax, [numbers + eax*4]
    ret

; 0x41f460: eax = track number -> eax = menu index
num_to_idx:
    cmp eax, LAST_NUMBER
    jbe .ok
    xor eax, eax
.ok:
    mov eax, [indexes + eax*4]
    ret

; 0x41f0f9: ax = menu index -> ax = logo x position
logo_x:
    cwde
    cmp eax, LAST
    jbe .ok
    xor eax, eax
.ok:
    movsx eax, word [logo_xs + eax*2]
    ret

; ax = menu index, or that + 0x14 -> ecx = menu index; name_common restores ecx
track_index:
    mov [saved_ecx], ecx
    movsx ecx, ax
    cmp ecx, 0x14
    jb .done
    sub ecx, 0x14
.done:
    ret

; 0x41fe3d: ax = menu index (+0x14 for the default records), edx = buffer
stats_name:
    cmp ax, 8
    jb .stock
    cmp ax, LAST
    jbe .stf
    cmp ax, 0x1c
    jb .stock
    cmp ax, 0x14 + LAST
    jbe .ssf
.stock:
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
    call track_index
    push dword [rec_names + ecx*4]
    push dword [0x11151a4]
    push fmt3
    push edx
    jmp name_common

; 0x429556: same, for the per-car statistics; 'b' prefix for the backward direction
prh_name:
    cmp ax, 8
    jb .stock
    cmp ax, LAST
    jbe .stf
    cmp ax, 0x1c
    jb .stock
    cmp ax, 0x14 + LAST
    jbe .ssf
.stock:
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
    call track_index
    push dword [prh_names + ecx*4]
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
    jb .stock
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
    jb .stock
    movzx eax, word [levels + esi*2]
    shl eax, 16
    jmp 0x42107b
.stock:
    mov eax, [esp + esi*2 + 0x18e]
    jmp 0x42107b

; 0x41aef0: track name text id during the race
race_name:
    cmp eax, 8
    jb .stock
    movzx eax, word [name_list + eax*2]
    jmp .done
.stock:
    add eax, 0x40
.done:
    mov edx, 0x7a
    jmp 0x41aef8

; Tracks without traffic take the same branches as index 0 (Proving Grounds).
%macro no_traffic 3             ; name, address when traffic is off, address otherwise
%1:
    push eax
    movzx eax, byte [0x1114a90]
    cmp byte [empty_roads + eax], 0
    pop eax
    jne %2
    jmp %3
%endmacro

no_traffic race_traffic, 0x40baa3, 0x40b99b     ; 0x40b98e: race setup
no_traffic menu_traffic, 0x4142a5, 0x414613     ; 0x414298: grey out the menu row
no_traffic menu2_traffic, 0x4167bd, 0x416932    ; 0x416925: same, other menu

; 0x415307: option text id in dx, esi = menu row. The greyed-out traffic row reads "off".
traffic_label:
    cmp dword [esi + 0x0c], 0x1114ad8   ; the traffic setting
    jne LABEL_NEXT
    push eax
    movzx eax, byte [0x1114a90]
    cmp byte [empty_roads + eax], 0
    pop eax
    je LABEL_NEXT
    mov dx, 0xdb
    mov eax, [esp + 0x68]
    cmp ax, 1
    jmp 0x41530f

; 0x40cd3d: returns the car number of the next traffic car in eax. traffic_lists has 12 bytes per added track.
traffic_car:
    push edx
    movzx edx, byte [0x1114a90]
    cmp edx, 8
    jb .stock
    cmp edx, LAST
    ja .stock
    lea edx, [edx + edx*2]
    lea edx, [traffic_lists + edx*4 - 8*12]
    movzx eax, byte [edx]
    test eax, eax
    jz .stock
    call 0x40ce0c               ; eax = count -> eax = one not used yet in this race
    movzx eax, byte [edx + eax + 1]
    pop edx
    ret
.stock:
    mov dl, [0x1114a90]
    jmp 0x40cd44

; 0x442074: fills the per-track tuning table, which skips track number 1. Give it the values used for numbers over 8.
tuning:
    pushad
    mov esi, tuning_row
    mov edi, 0x110ca14
    mov ecx, 7
    cld
    rep movsd
    popad
    push ebx
    push ecx
    push edx
    push 0x190
    jmp 0x44207c

align 4
tuning_row  dd 0xc, 0x1f4, 0, 1, 0x10000, 0x10000, 0x190
saved_eax   dd 0
saved_ecx   dd 0
saved_edx   dd 0
ext_stf     db ".stf", 0
ext_ssf     db ".ssf", 0
fmt3        db "%s%s%s", 0
fmtb        db "%sb%s%s", 0

; 0x442667: pushes the name format of the flight to the grid. esi = track number.
; Tracks in backward_starts have another one for backward races, where the road behind the grid is different.
start_camera:
    cmp esi, 15
    ja .usual
    cmp byte [backward_starts + esi], 0
    je .usual
    cmp dword [0x1113F08], 0        ; backward
    je .usual
    push .backward
    jmp 0x44266C
.usual:
    push 0x4AA8FD                   ; "%s%02da.can"
    jmp 0x44266C
.backward: db "%s%02db.can", 0

; 0x44a74e: eax = extension of the track's geometry file, which also lists its pictures.
; Tracks in backward_signs have another one for backward races, with their arrow signs turned round.
col_name:
    mov eax, [TRACK]
    cmp eax, 15
    ja .usual
    cmp byte [backward_signs + eax], 0
    je .usual
    cmp dword [0x1113F08], 0        ; backward
    je .usual
    mov eax, .backward
    jmp 0x44A753
.usual:
    mov eax, 0x4AAB90               ; ".col"
    jmp 0x44A753
.backward: db "b.col", 0

; The search for the ground patch under a point takes the patches of a road point as one strip: each shares an edge with the
; one before, so only its two new corners are read, and the search stops once the patches lead away from the point.
; The added tracks' patches are in no such order: read all four corners, and look at every patch.

; zero flag clear on an added track
on_added:
    push eax
    mov eax, [TRACK]
    cmp eax, 15
    jbe .ok
    xor eax, eax
.ok:
    cmp byte [added + eax], 0
    pop eax
    ret

; 0x44b350: ebx = whether the search may stop early, kept at [esp+0x34]
ground_search:
    mov [esp+0x1C], eax
    mov ebp, edx
    mov [esp+0x34], ebx
    call on_added
    jz .done
    mov dword [esp+0x34], 0
.done:
    jmp 0x44B35A

; 0x44bf29 and 0x44bea9 go one patch on or back. 0x44bfa7 reads a whole patch and takes the same arguments.
ground_next:
    call on_added
    jnz 0x44BFA7
    push esi
    push edi
    push ebp
    sub esp, 4
    jmp 0x44BF2F

ground_previous:
    call on_added
    jnz 0x44BFA7
    push esi
    push edi
    push ebp
    sub esp, 4
    jmp 0x44BEAF

; 0x42fbf3: ebx = track number -> eax = colour that distant things fade to
fog:
    mov eax, 0xFF848284
    cmp ebx, 15
    ja .done
    mov eax, [fogs + ebx*4]
.done:
    jmp 0x42FBF8
