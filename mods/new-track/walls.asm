; Lets the game's wall check (0x46ab64) use car_wall in walls.c, the chase camera (0x44d38a) use camera_place, and the
; flight to the grid (0x44ee38) use flight_place. The wall check also lets the car meet the cable cars, tram_hit in trams.c,
; and the computer's drivers see them, tram_look.
; ecx is the car all through the wall check.
; patch_track.py reads the address list at the start.
bits 32
org CODE_VA

    dd enter, offset, left, right, frame, forward, camera, flight, look

; 0x43af76: eax = a car of the computer's, in the middle of scoring its lanes
look:
    push eax
    call SEE_CARS               ; the game's own look at the other cars
    push ecx
    push edx
    push dword [esp+8]
    call TRAM_LOOK
    add esp, 4
    pop edx
    pop ecx
    pop eax
    ret

; 0x46ab8e: edx = the car's road point
enter:
    push ecx
    push edx
    push dword [FOLDER]         ; the cable cars first
    push dword [TRACK]
    push ecx
    call TRAM_HIT
    add esp, 12
    mov edx, [esp]
    mov ecx, [esp+4]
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

; 0x44ef12: eax = the car, [esp+0x7C] = the camera's distance from it, ebp = offset of the camera's record
flight:
    cmp dword [ebp+0x4AEEFB], 0     ; which camera file: 0 is the flight to the grid
    jne .stock
    push eax
    push ecx
    lea ecx, [esp+0x84]
    push dword [FOLDER]
    push dword [TRACK]
    push dword [BACKWARD]
    push dword [POINT_COUNT]
    push dword [NODES]
    push ecx
    push eax
    call FLIGHT_PLACE
    add esp, 28
    pop ecx
    pop eax
.stock:
    mov edx, [esp+0x7C]
    mov eax, [eax+0x9C]
    jmp 0x44EF1C

point: dd 0
