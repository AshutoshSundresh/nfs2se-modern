; Code for the Vector M12 (car 15) and Class D, placed in unused space in .text.
; Defines come from patch_roster.py. Output: a table of (address, length), then the pieces.
bits 32

M12         equ 15
TOMBSTONE   equ 13
CLASS_D     equ 19
%define HEAVY(x) (((x) * 3 + 5) / 10)   ; the M12 has 0.3x the McLaren's inverse mass and inertia

section head align=1
    dd car_list,   main_len
    dd tombstone,  opp_len
    dd class_d,    badge_len
    dd emblem,     emblem_len
    dd shine_style, shine_len

%macro at 1
    times %1 - 0x48769B - ($ - $$) db 0
%endmacro

; ---------------------------------------------------------------- 0x48769B
section main vstart=0x48769B align=1 follows=head

car_list:                       ; car select: one UTF-16 character per car
    dw __utf16__('`abcdefghijklmno'), 0

    at 0x4876C0
null_guard:                     ; resource finder: a null key means "not found"
    test edx, edx
    jz .none
    push ecx
    push esi
    push edi
    push ebp
    mov ecx, eax
    jmp 0x480BF9
.none:
    xor eax, eax
    ret

    at 0x4876D8
card_name:
    db "carg", 0

    at 0x4876E0
car_update:                     ; per-car physics update, eax = car. edx must survive for the caller
    push ecx
    push ebp
    mov ecx, eax
    cmp byte [eax+0x8D], 0
    jz .inactive
    push edx
    mov edx, [eax+0x21C]
    test edx, edx
    jz .go_on
    mov edx, [edx]
    cmp edx, M12
    jne .go_on
    ; the engine leaves default values here for car 15, which makes it fly on contact
    mov dword [eax+0xB4], HEAVY(0x0B570A)
    mov dword [eax+0xB8], HEAVY(0x001693)
    mov dword [eax+0xF4], HEAVY(0x22051E)
    mov dword [eax+0xF8], HEAVY(0x000786)
    mov dword [eax+0xFC], 0
.go_on:
    pop edx
    jmp 0x462863
.inactive:
    pop ebp
    pop ecx
    ret

    at 0x487740
player_bank:    db "sM12", 0
opponent_bank:  db "oM12", 0
player_sound:                   ; edx = car; the stock list has 15 names
    cmp edx, M12
    je .m12
    mov esi, [esp+edx*4+0x64]
    jmp short .done
.m12:
    mov esi, player_bank
.done:
    push edi
    jmp 0x446F90
opponent_sound:
    cmp edx, M12
    jb .stock
    je .m12
    xor edx, edx
.stock:
    jmp 0x446EE2
.m12:
    mov esi, opponent_bank
    mov edi, esp
    jmp 0x446A61

    at 0x487868
detail_level:                   ; the M12's low-detail models are a Ferrari F50: always use level 0
    mov eax, [ebp+0x21C]
    cmp dword [eax], M12
    jne .store
    xor edx, edx
.store:
    mov [esp+0x9C], edx
    jmp DETAIL_HOOK + 7
main_len equ $ - $$

; ---------------------------------------------------------------- 0x44C64C
section opp vstart=0x44C64C align=1 follows=main

tombstone:                      ; opponent colour in eax, car at [ebx-0C]: Tombstones are always purple
    cmp dword [ebx-0x0C], TOMBSTONE
    jne .stock
    mov eax, 24
    jmp COLOUR_HOOK + 16
.stock:
    mov ecx, 150
    jmp COLOUR_HOOK + 5
opp_len equ $ - $$

; ---------------------------------------------------------------- 0x4A83B4
section badge vstart=0x4A83B4 align=1 follows=opp

class_d:                        ; the menu names Class D's badge C5 or Cd: make it D5 or Dd
    cmp byte [OPPONENT], CLASS_D
    jne .stock
    cmp byte [esp+0x160], 'C'
    jne .stock
    cmp byte [esp+0x161], '5'
    je .fix
    cmp byte [esp+0x161], 'd'
    jne .stock
.fix:
    mov byte [esp+0x160], 'D'
.stock:
    cmp bh, 2
    jnz BADGE_JUMP
    jmp BADGE_HOOK + 9
badge_len equ $ - $$

; ---------------------------------------------------------------- 0x47CBA9
section emblem_ vstart=0x47CBA9 align=1 follows=badge

emblem:                         ; car 15 lands on the knockout badge "tko" in the emblem table: use "vec"
    mov ecx, [esp+eax]
    cmp byte [CAR], M12
    jne .stock
    cmp ecx, 0x4A9418
    jne .stock
    mov ecx, .name
.stock:
    push ecx
    push dword EMBLEM_FORMAT
    jmp EMBLEM_HOOK + 9
.name:
    db "vec", 0
emblem_len equ $ - $$

; ---------------------------------------------------------------- 0x4A8310
section shine vstart=0x4A8310 align=1 follows=emblem_

shine_style:                    ; eax = car, returns its row in the reflection table
    cmp eax, M12
    je .f50
    dec eax
    cmp eax, 13
    ja .default
    jmp STYLE_HOOK + 6
.default:
    jmp STYLE_HOOK + 0x2B
.f50:                           ; the M12 has the F50's body parts
    mov eax, 4
    ret

shine_strength:                 ; edx = car, paint brightness at [esp+8]
    mov eax, [esp+8]
    sar eax, 2
    cmp edx, M12
    jne STRENGTH_HOOK + 7
    add eax, 0x40
    imul eax, eax, SHINE
    shr eax, 8
    jmp STRENGTH_HOOK + 10
shine_len equ $ - $$
