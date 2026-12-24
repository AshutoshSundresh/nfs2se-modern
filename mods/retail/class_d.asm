; Class D (opponent choice 19) and single bonus cars (16-18) for nfs2sen.exe.
; Placed in unused space at the end of the code. Output: 9 entry addresses, then the code.
; "strict near" keeps the code the same size in every build.
bits 32

OPPONENT    equ 0x4E0115        ; selected opponent
CARDS       equ 0x4D3900        ; 20 pointers to preview card names
NEXT_CAR    equ 0x4D3955        ; 0-2

section head align=1
    dd full_grid, one_opponent, summary, menu, card, saved, is_single, normalize, code_len

section code vstart=0x482D06 align=1 follows=head

next_bonus_car:                 ; eax = 12, 13, 14, 12, ... edx is kept
    movzx eax, byte [NEXT_CAR]
    push edx
    lea edx, [eax+1]
    cmp dl, 3
    jb strict near .store
    xor edx, edx
.store:
    mov [NEXT_CAR], dl
    pop edx
    add eax, 12
    ret

full_grid:
    mov dh, [OPPONENT]
    cmp dh, 19
    jne strict near .single
    call next_bonus_car
    jmp 0x406593
.single:
    cmp dh, 16
    jb strict near 0x40657C
    cmp dh, 18
    ja strict near 0x40657C
    sub dh, 4
    xor eax, eax
    mov al, dh
    jmp 0x406593

one_opponent:
    mov ah, [OPPONENT]
    cmp ah, 19
    jne strict near .single
    call next_bonus_car
    mov ebx, eax
    jmp 0x4064BB
.single:
    cmp ah, 16
    jb strict near 0x4072D4
    cmp ah, 18
    ja strict near 0x4072D4
    sub ah, 4
    xor ebx, ebx
    mov bl, ah
    jmp 0x4064BB

is_single:                      ; flags: below or equal = one car, above = a class
    mov al, [OPPONENT]
    cmp al, 16
    jb strict near .stock
    cmp al, 18
    ret
.stock:
    cmp al, 11
    ret

normalize:
    call is_single
    jbe strict near 0x40EF96
    jmp 0x40F2F2

menu:
    push eax
    mov al, [OPPONENT]
    cmp al, 12
    jb strict near .car
    cmp al, 15
    jbe strict near .class
    cmp al, 18
    jbe strict near .car
    cmp al, 19
    je strict near .class
.class:
    pop eax
    jmp 0x40C882
.car:
    pop eax
    jmp 0x40CB56

saved:                          ; bh = opponent from the settings file
    cmp bh, 14
    jbe strict near 0x40E55E
    cmp bh, 16
    jb strict near 0x40E528
    cmp bh, 18
    jbe strict near 0x40E55E
    cmp bh, 19
    je strict near 0x40E55E
    jmp 0x40E528

summary:                        ; Class D is shown as Class C here
    xor eax, eax
    mov al, [OPPONENT]
    cmp al, 19
    jne strict near .go
    mov al, 14
.go:
    cmp al, 16
    jb strict near .stock
    cmp al, 18
    ja strict near .stock
    sub al, 4
    mov [esp+0x192], ax
    jmp 0x40BA3D
.stock:
    jmp 0x40BF14

card:
    mov eax, [eax*4+CARDS]
    jmp 0x405ED0
code_len equ $ - $$
