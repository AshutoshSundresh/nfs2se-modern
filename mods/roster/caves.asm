; Code for the added cars (15 and up) and Class D, placed in unused space in .text.
; Defines come from patch_roster.py, which also builds the per-car tables these read. Every table starts at car 15.
; Output: a list of (address, length) and one of entry points, then the pieces.
bits 32

TOMBSTONE   equ 13
CLASS_D     equ 19
OLD_CARS    equ 15              ; cars the game came with

section head align=1
    dd main_start, main_len
    dd tombstone,  opp_len
    dd class_d,    badge_len
    dd emblem,     emblem_len
    dd shine_style, shine_len
    dd parked,     parked_len
    dd null_guard, player_sound, opponent_sound, split_sound1, split_sound2, detail_level, card, car_name, wing
    dd graph_check, grey_out, menu_name, smooth, own_colours
    dd tombstone, class_d, emblem, shine_style, shine_strength, parked

; ---------------------------------------------------------------- 0x48769B
section main vstart=0x48769B align=1 follows=head
main_start:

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

player_sound:                   ; edx = car; the stock lists have 15 names
    mov esi, [esp+edx*4+0x64]
    cmp edx, OLD_CARS
    jb .done
    mov esi, [edx*4+PLAYER_BANKS-OLD_CARS*4]
.done:
    push edi
    jmp 0x446F90

opponent_sound:
    cmp edx, OLD_CARS
    jb .stock
    cmp edx, LAST
    jbe .added
    xor edx, edx
.stock:
    jmp 0x446EE2
.added:
    mov esi, [edx*4+OPPONENT_BANKS-OLD_CARS*4]
    mov edi, esp
    jmp 0x446A61

%macro split 1                  ; split screen: both players' cars
    mov esi, [esp+edx*4+0xA0]
    cmp edx, OLD_CARS
    jb %1
    mov esi, [edx*4+PLAYER_BANKS-OLD_CARS*4]
    jmp %1
%endmacro
split_sound1:
    split 0x4469F5
split_sound2:
    split 0x446A61

detail_level:                   ; the added cars have no low-detail models of their own: always use level 0
    mov eax, [ebp+0x21C]
    mov eax, [eax]
    sub eax, OLD_CARS
    cmp eax, LAST-OLD_CARS
    ja .store
    xor edx, edx
.store:
    mov [esp+0x9C], edx
    jmp DETAIL_HOOK + 7

card:                           ; preview card. eax = car << 16, the stock list on the stack has 16 rows
    sar eax, 16
    mov ecx, ebp
    cmp eax, OLD_CARS
    jae .added
    mov eax, [esp+eax*4+0x40]
    jmp CARD_HOOK + 9
.added:
    mov eax, [eax*4+CARDS-OLD_CARS*4]
    jmp CARD_HOOK + 9

menu_name:                      ; eax = car, returns its name in the multiplayer lobby
    cmp eax, OLD_CARS
    jae car_name
    add eax, 96
    jmp GET_TEXT

smooth:                         ; eax = the model's parts, edx = car, just loaded
    pushad
    mov ecx, [edx+0x21C]
    mov ecx, [ecx]
    cmp ecx, OLD_CARS
    jb .done
    cmp ecx, LAST
    ja .done
    mov edx, [ecx*4+CREASES-OLD_CARS*4]
    call SMOOTH
.done:
    popad
    jmp AFTER_LOAD

car_name:                       ; eax = car, 15 or more, returns its name in the race results
    sub eax, OLD_CARS
    cmp eax, LAST-OLD_CARS
    ja .traffic
    mov eax, [eax*4+NAMES]
    ret
.traffic:
    mov eax, 116                ; "traffic"
    jmp GET_TEXT

wing:                           ; active wing. eax = the wing's node, edx = car. The model has it raised
    push ecx
    mov ecx, [edx+0x660]        ; 0 = flush, WING_FRAMES = raised
    cmp dword [edx+0x2B8], WING_SPEED
    jl .lower
    cmp ecx, WING_FRAMES
    jge .place
    inc ecx
    jmp .place
.lower:
    test ecx, ecx
    jle .place
    dec ecx
.place:
    mov [edx+0x660], ecx
    sub ecx, WING_FRAMES
    imul ecx, ecx, WING_STEP
    mov [eax+0x48], ecx
    pop ecx
    jmp FIXED_WING              ; no rotation
graph_check:                    ; in place of "cmp car, 11": added cars have a graph too
    push eax
    movsx eax, word [0x10E8778] ; car on the preview card
    cmp eax, OLD_CARS
    jl .compare
    cmp eax, LAST
    jg .compare
    xor eax, eax
.compare:
    cmp eax, 11
    pop eax
    ret

own_colours:                    ; car select: a remembered colour that is not one of an added car's becomes its first
    pushad
    mov ecx, OLD_CARS
.car:
    mov edx, [ecx*2+CAR_COLOURS]
    add dh, dl
    mov ebx, 0x1114AA1          ; player 1's colour per car
    call .check
    mov ebx, 0x1114ABC          ; player 2's
    call .check
    inc ecx
    cmp ecx, LAST
    jbe .car
    popad
    jmp 0x412590
.check:
    cmp [ebx+ecx], dl
    jb .first
    cmp [ebx+ecx], dh
    jb .fine
.first:
    mov [ebx+ecx], dl
.fine:
    ret

grey_out:                       ; car select, esi = player's screen: added cars keep the Graph button
    mov al, [0x1114A9F]         ; player 1's car
    cmp esi, 0x4ACD03
    je .car
    mov al, [0x1114ABA]         ; player 2's
    cmp esi, 0x4ACDB3
    jne .grey
.car:
    cmp al, OLD_CARS
    jb .grey
    cmp al, LAST
    ja .grey
    and byte [0x4ACC6B], 0xFE
    jmp .showcase
.grey:
    or byte [0x4ACC6B], 1
.showcase:
    or byte [0x4ACC93], 1
    jmp GREY_OUT + 14

main_len equ $ - $$

; ---------------------------------------------------------------- 0x44C64C
section opp vstart=0x44C64C align=1 follows=main

tombstone:                      ; opponent colour in eax, car at [ebx-0C]: Tombstones are always purple
    cmp dword [ebx-0x0C], TOMBSTONE
    jne .stock
    mov eax, 24
    jmp COLOUR_HOOK + 16
.stock:
    mov ecx, COLOURS
    jmp COLOUR_HOOK + 5
opp_len equ $ - $$

; ---------------------------------------------------------------- g_code_room
section badge vstart=CODE_ROOM align=1 follows=opp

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

emblem:                         ; di = badge being drawn: 3 and 4 are the players' cars, edx = car * 4
    mov ecx, [esp+eax]          ; from car 15 the stock table has the knockout and class badges
    cmp edx, OLD_CARS*4
    jb .stock
    cmp di, 3
    jb .stock
    cmp di, 4
    ja .stock
    mov ecx, [edx+EMBLEMS-OLD_CARS*4]
.stock:
    push ecx
    push dword EMBLEM_FORMAT
    jmp EMBLEM_HOOK + 9
emblem_len equ $ - $$

; ---------------------------------------------------------------- g_code_room
section shine vstart=CODE_ROOM+128 align=1 follows=emblem_

shine_style:                    ; eax = car, returns its row in the reflection table
    cmp eax, OLD_CARS
    jb .stock
    cmp eax, LAST
    jbe .f50
.stock:
    dec eax
    cmp eax, 13
    ja .default
    jmp STYLE_HOOK + 6
.default:
    jmp STYLE_HOOK + 0x2B
.f50:                           ; the added cars have the F50's body parts
    mov eax, 4
    ret

shine_strength:                 ; edx = car, paint brightness at [esp+8]
    mov eax, [esp+8]
    sar eax, 2
    cmp edx, OLD_CARS
    jb STRENGTH_HOOK + 7
    cmp edx, LAST
    ja STRENGTH_HOOK + 7
    add eax, 0x40
    imul eax, [edx*4+SHINES-OLD_CARS*4]
    shr eax, 8
    jmp STRENGTH_HOOK + 10
shine_len equ $ - $$

; ---------------------------------------------------------------- g_code_room
section parked_ vstart=CODE_ROOM+208 align=1 follows=shine

parked:                         ; a track's parked car was just made as a copy of racer eax, with only its distant model
    mov eax, [eax*4+RACERS]
    mov edi, [esp+0x8C]         ; the parked car
    mov ecx, [eax+0x21C]
    mov ecx, [ecx]
    cmp ecx, LAST
    ja .done                    ; traffic has one model
    mov edx, [edi+0x21C]
    mov [edx], ecx              ; the same car as the racer
    and dword [edi+0x65C], 0    ; its lights are counted again
    push eax
    push edi
    call .build
    pop edi
    pop eax
    mov ecx, [eax+0xB4]         ; as heavy and as hard to turn as the racer
    mov [edi+0xB4], ecx
    mov ecx, [eax+0xB8]
    mov [edi+0xB8], ecx
    mov ecx, [eax+0xF4]
    mov [edi+0xF4], ecx
    mov ecx, [eax+0xF8]
    mov [edi+0xF8], ecx
.done:
    add esp, 0xA8
    jmp PARKED_HOOK + 6
.build:                         ; the rest of the model loader as a call: body, wheels and distant models
    push ebx
    push ecx
    push edx
    push esi
    push edi
    push ebp
    sub esp, 0xA8
    mov [esp+0x8C], edi
    mov ebp, [ecx*4+MODELS]
    mov eax, ecx
    call STYLE_HOOK
    mov [esp+0x7C], eax
    jmp BUILD_BODY
parked_len equ $ - $$
