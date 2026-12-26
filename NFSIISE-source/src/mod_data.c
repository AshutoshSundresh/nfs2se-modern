/* Data for the mods in mods/. The patch scripts find these by name in the linker map. */

/* Room in .text for some of the code in mods/roster/caves.asm. */
__asm__(".text\n.globl _g_code_room\n_g_code_room: .space 384\n");

/* Menu settings moved out of the way of the added cars' colours, two per car (mods/roster). */
unsigned char g_menu_flags[8] = {0};

/* Tables for the added cars, filled in by mods/roster. */
const unsigned char g_roster_data[1024] = {0};

/* Memory blocks of ten body part positions each, about one block per car in full detail. The first entry is unused;
   the game's own table has room for 16 (mods/roster). */
unsigned int g_part_blocks[41] = {0};

/* Minimap dot colours, filled in by the game at the start of a race. One per palette entry. */
unsigned int mclaren_color_table[161] = {0};

/* Car colours: hue, saturation, value (0-255) and a fourth value the game keeps with them.
 * 0-88 are the stock palette with a few changes. Then McLaren F1 (89-123), Ferrari F355 (124-143),
 * Vector M12 (144-151), Bugatti EB110 (152-159) and Chiron 18/3 (160). mods/mclaren-colors sets which entries each car uses. */
const int mclaren_ext_palette[161*4] = {
     0,   0, 210,  80,  /*   0 stock 0 */
     0,   0,  60, 110,  /*   1 stock 1 */
   254, 215, 249,  96,  /*   2 stock 2 */
   253, 219, 133, 100,  /*   3 stock 3 */
   249, 179, 101,  81,  /*   4 stock 4 */
    28, 253, 209,  58,  /*   5 stock 5 */
    13, 225, 249,  89,  /*   6 stock 6 */
    42, 151,  89,  92,  /*   7 stock 7 */
    89, 175,  63, 105,  /*   8 stock 8 */
   150, 255, 230, 106,  /*   9 stock 9 */
   169, 165, 177, 117,  /*  10 stock 10 */
   211, 205, 132,  79,  /*  11 stock 11 */
   127, 207, 100, 100,  /*  12 stock 12 */
    25, 196, 200,  73,  /*  13 stock 13 */
     0,   0, 120,  86,  /*  14 stock 14 */
   248, 197, 210,  95,  /*  15 stock 15 */
   120, 163, 211, 102,  /*  16 stock 16 */
   163,  86, 211, 102,  /*  17 stock 17 */
    26,  89, 250,  94,  /*  18 stock 18 */
    43, 211, 239, 102,  /*  19 stock 19 */
    15, 204, 244, 159,  /*  20 stock 20 */
    26, 218, 255, 123,  /*  21 stock 21 */
    53, 167, 176, 145,  /*  22 stock 22 */
   246, 112, 247, 105,  /*  23 stock 23 */
   228, 255, 125, 143,  /*  24 stock 24 */
    88, 223, 101, 231,  /*  25 stock 25 */
     8,  24,  48, 152,  /*  26 stock 26 */
   136,  24, 240, 136,  /*  27 stock 27 */
   249, 240, 135, 128,  /*  28 stock 28 */
    32,  24, 255,  48,  /*  29 stock 29 */
   252, 219, 217,  80,  /*  30 F50 Rosso Corsa #D91F2B */
    32, 232, 244,  80,  /*  31 F50 Giallo Modena #F4BF16 */
   249, 211, 187,  80,  /*  32 F50 Rosso Barchetta #BB2037 */
   147,  14, 195,  80,  /*  33 F50 Grigio Argento #B8BEC3 */
   149,  23,  22,  80,  /*  34 F50 Nero #141516 */
   128,   8, 224, 112,  /*  35 stock 35 */
   254, 248, 176,  96,  /*  36 stock 36 */
   163, 240, 129,  97,  /*  37 stock 37 */
    40, 248, 238,  73,  /*  38 stock 38 */
   206, 248,  46,  72,  /*  39 stock 39 */
    70,   8, 255,  73,  /*  40 stock 40 */
    78,   8,  31, 177,  /*  41 stock 41 */
   253, 223, 165, 127,  /*  42 stock 42 */
   170, 194,  70,  80,  /*  43 stock 43 */
     5, 248, 198,  48,  /*  44 stock 44 */
   254, 248, 216, 104,  /*  45 stock 45 */
    31, 245, 255,  49,  /*  46 stock 46 */
   109, 223, 165, 127,  /*  47 stock 47 */
    45,  16,  86,  56,  /*  48 stock 48 */
   162, 224,  55,  97,  /*  49 stock 49 */
    70,   8, 255,  73,  /*  50 stock 50 */
     8,  24,  48, 152,  /*  51 stock 51 */
   254, 255, 224, 104,  /*  52 stock 52 */
    26, 254, 255,  58,  /*  53 stock 53 */
   176, 225, 136, 112,  /*  54 stock 54 */
    70,   8, 255,  73,  /*  55 stock 55 */
     3, 217, 235,  80,  /*  56 MachIII Hot Poppy #EB3223 */
    94, 109, 124,  80,  /*  57 MachIII Jungle Green Pearl #477C52 */
   163, 208,  97,  97,  /*  58 stock 58 */
    45,   0, 254, 104,  /*  59 stock 59 */
     8,  24,  48, 152,  /*  60 stock 60 */
    26, 254, 255,  58,  /*  61 stock 61 */
   142, 229,  55,  74,  /*  62 stock 62 */
   128,   9, 224,  64,  /*  63 stock 63 */
     0,   0, 200, 128,  /*  64 stock 64 */
   252, 240, 135, 120,  /*  65 stock 65 */
    42,   2, 241,  80,  /*  66 GT90 only #F1F1EF */
   254, 248, 216, 104,  /*  67 stock 67 */
   136,  24, 240, 136,  /*  68 stock 68 */
     8,  24,  16, 128,  /*  69 stock 69 */
    26, 254, 255,  58,  /*  70 stock 70 */
   163, 240, 129,  97,  /*  71 stock 71 */
   157,  74, 250, 110,  /*  72 stock 72 */
    78,   8,  31, 177,  /*  73 stock 73 */
   163, 208,  97,  97,  /*  74 stock 74 */
   254, 248, 176,  96,  /*  75 stock 75 */
   131, 230,  27,  56,  /*  76 stock 76 */
    26, 254, 255,  58,  /*  77 stock 77 */
     2, 255, 176, 120,  /*  78 stock 78 */
   206, 248,  54, 104,  /*  79 stock 79 */
   107, 176,  30, 128,  /*  80 stock 80 */
   128,   8, 255, 104,  /*  81 stock 81 */
   254, 248, 216, 104,  /*  82 stock 82 */
    26, 254, 255,  58,  /*  83 stock 83 */
    45,   0,  14,  80,  /*  84 stock 84 */
   163, 208,  97,  97,  /*  85 stock 85 */
    45,   0, 254,  86,  /*  86 stock 86 */
   254, 248, 216, 104,  /*  87 stock 87 */
     0,   0,  24,  96,  /*  88 stock 88 */
   109, 101,  68,  80,  /*  89 AMG Green Velvet */
   220,  63,  73,  80,  /*  90 Aubergine */
   152,   9, 192,  80,  /*  91 Base Silver */
    64,  15,  33,  80,  /*  92 Black Metallic */
   249, 210, 152,  80,  /*  93 Blood Red Solid */
    12,  80,  93,  80,  /*  94 Brazilian Brown Metallic */
   150, 245, 179,  80,  /*  95 Brilliant Blue Metallic */
   122, 176,  58,  80,  /*  96 British Racing Green */
   246, 166, 170,  80,  /*  97 Calypso Red Pearl */
   153,  24,  53,  80,  /*  98 Carbon */
   159, 173, 124,  80,  /*  99 Cobalt Blue */
   228,  36, 100,  80,  /* 100 Creighton Brown */
    33, 196, 230,  80,  /* 101 Dandelion Yellow */
   155, 170,  66,  80,  /* 102 Dark Blue Mica */
   242, 190,  79,  80,  /* 103 Dark Burgundy */
    85,  81,  69,  80,  /* 104 Dark Metallic Green */
   182, 115,  71,  80,  /* 105 Dark Purple Pearl */
   151,  18, 128,  80,  /* 106 Dark Silver */
   140,  20,  91,  80,  /* 107 Dorchester Grey */
   150, 184, 148,  80,  /* 108 Genesis Blue Metallic */
   153, 165,  74,  80,  /* 109 Genesis Dark Blue */
   249, 225, 202,  80,  /* 110 Grand Prix Red */
    20, 238, 246,  80,  /* 111 Historic Orange */
   156,  40,  19,  80,  /* 112 Jet Black */
   149,  20,  26,  80,  /* 113 Jet Black 10pct Flake */
   154,  11, 193,  80,  /* 114 Magnesium Silver */
   146,  11, 209,  80,  /* 115 Mercedes Brilliant Silver */
   152,  78, 138,  80,  /* 116 Mid Blue Pearl */
   154, 163,  64,  80,  /* 117 Midnight Blue Pearl */
   145,  54, 192,  80,  /* 118 Pale Blue Metallic */
   142,   7, 207,  80,  /* 119 Special Silver */
    28,   3, 242,  80,  /* 120 Special White */
    36, 178, 243,  80,  /* 121 Titanium Yellow */
    42,   3, 242,  80,  /* 122 Marlboro White */
    14, 192, 213,  80,  /* 123 Yquem */
     1, 226, 178,  80,  /* 124 F355 Rosso Corsa #B21914 */
   250, 255, 132,  80,  /* 125 F355 Rosso Fiorano #84000E */
   250, 242, 138,  80,  /* 126 F355 Rosso Barchetta #8A0717 */
    36, 191, 251,  80,  /* 127 F355 Giallo Modena #FBDD3F */
   173, 113,  36,  80,  /* 128 F355 Blu Pozzi #151424 */
   158, 141,  87,  80,  /* 129 F355 Blu Tour de France #273457 */
   146, 136,  94,  80,  /* 130 F355 Blu NART #2C485E */
   151, 124, 169,  80,  /* 131 F355 Azzurro California #577CA9 */
   120,  89,  46,  80,  /* 132 F355 Verde British Racing #1E2E2B */
    49,  52,  64,  80,  /* 133 F355 Verde Zeltweg #3E4033 */
     0,   0,  16,  80,  /* 134 F355 Nero #101010 */
   198,  24,  32,  80,  /* 135 F355 Nero Daytona #1F1D20 */
   143,  10, 196,  80,  /* 136 F355 Argento Nurburgring #BCC1C4 */
   157,  21, 122,  80,  /* 137 F355 Grigio Titanio #70737A */
     8,  23, 186,  80,  /* 138 F355 Grigio Ingrid #BAACA9 */
     0,   0, 255,  80,  /* 139 F355 Bianco Avus #FFFFFF */
   162, 134,  84,  80,  /* 140 F355 Blu Swaters #283054 */
   171, 123,  83,  80,  /* 141 F355 Blu Le Mans #2C2B53 */
   129, 133,  67,  80,  /* 142 F355 Verde Mugello #204243 */
   142,  72, 176,  80,  /* 143 F355 Blu Chiaro Metallico #7E9FB0 */
   129, 253, 167,  80,  /* 144 Vector M12 Metallic Teal #019FA7 */
   251, 244, 229,  80,  /* 145 Vector M12 Racing Red #E50920 */
    36, 232, 255,  80,  /* 146 Vector M12 Competition Yellow #FFDC16 */
   199, 114,  66,  80,  /* 147 Vector M12 Deep Purple Metallic #392442 */
   153,  16, 203,  80,  /* 148 Vector M12 Titanium Silver #BEC3CB */
   168,  27,  25,  80,  /* 149 Vector M12 Jet Black #161619 */
    18, 204, 245,  80,  /* 150 Vector M12 Tangerine Orange #F58332 */
    61,   2, 241,  80,  /* 151 Vector M12 Arctic White #F0F1EF */
   146, 255, 237,  80,  /* 152 Bugatti EB110 Bugatti Blue #0084ED */
    38, 204, 251,  80,  /* 153 Bugatti EB110 Bugatti Yellow #FBE632 */
   163,   8, 200,  80,  /* 154 Bugatti EB110 Silver #C2C3C8 */
    42,   2, 242,  80,  /* 155 Bugatti EB110 Monaco White #F2F2F0 */
   170,  23,  22,  80,  /* 156 Bugatti EB110 Black #141416 */
   121, 171,  70,  80,  /* 157 Bugatti EB110 Dark Green #17463F */
   247, 226, 141,  80,  /* 158 Bugatti EB110 Dark Red #8D1028 */
   156,  37,  83,  80,  /* 159 Bugatti EB110 Gunmetal Grey #474B53 */
   154, 204, 174,  80,  /* 160 Bugatti Chiron 18/3 Racing Blue Metallic #2356AE */
};
