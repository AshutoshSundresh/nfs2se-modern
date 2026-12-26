; Lets the game's wall check (0x46ab64) use car_wall in walls.c, and the chase camera (0x44d38a) use camera_place.
; ecx is the car all through the wall check.
; patch_track.py reads the address list at the start.
bits 32
org CODE_VA

    dd enter, offset, left, right, frame, forward, camera

; 0x46ab8e: edx = the car's road point
enter:
    push ecx
    push edx
    push dword [FOLDER]
    push dword [TRACK]
    push edx
    push ecx
    call CAR_WALL
    add esp, 16
    pop edx
    pop ecx
    mov [point], eax
    test eax, eax
    jz .stock
    mov edx, eax
.stock:
    mov [esp+0x44], edx
    mov ebp, [edx+0x0F]
    jmp 0x46AB95

; 0x46ac86: edx = distance from the middle of the road
offset:
    cmp dword [point], 0
    je .stock
    mov edx, [WALL_ROAD_OFFSET]
.stock:
    mov [ecx+0xC0], edx
    jmp 0x46AC8C

; 0x46ae1c, 0x46ae74 and 0x46b392 look the road point up again
left:
    mov edx, [point]
    test edx, edx
    jnz .done
    mov edx, [NODES]
    shl ebx, 2
    add edx, ebx
.done:
    jmp 0x46AE27

right:
    cmp dword [point], 0
    jne .own
    mov edx, [NODES]
    shl eax, 2
    add eax, edx
    jmp 0x46AE7F
.own:
    mov eax, [point]
    jmp 0x46AE7F

forward:
    mov edx, [point]
    test edx, edx
    jnz .done
    mov edx, [NODES]
    shl ebx, 2
    add edx, ebx
.done:
    jmp 0x46B39D

; 0x46b36b: ebx = directions of the surface that was hit
frame:
    lea ebx, [ecx+0x118]
    cmp dword [point], 0
    je .stock
    mov ebx, WALL_FRAME
.stock:
    jmp 0x46B371

; 0x44d3f4: ebp = the camera's place in its record, eax = its road point. CAMERA_KEEP uses the place at ebp as it is.
camera:
    push eax
    push ecx
    push dword [FOLDER]
    push dword [TRACK]
    push ebp
    push dword [ebp-0x10]
    call CAMERA_PLACE
    add esp, 16
    mov edx, eax
    pop ecx
    pop eax
    test edx, edx
    jz .stock
    mov ebp, edx
    jmp CAMERA_KEEP
.stock:
    xor edx, edx
    mov dx, [eax+0x1C]
    jmp 0x44D3FA

point: dd 0
