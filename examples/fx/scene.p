; ---------------------------------------------------------------- the scene (shared by the Linux demo and the boot demo)
const SW 1024
const SH 640

fn say fb:buf x:i64 y:i64 k:i64
  b = static TXT
  n = call text k
  s = slice b 0 n
  call fx_text fb x y s
endfn

fn disc fb:buf cx:i64 cy:i64 r:i64 col:i64
  x = sub cx r
  y = sub cy r
  d = mul r 2
  call fx_rect x y d d r
  call fx_fill fb col 256
endfn

fn material tint:i64 alpha:i64 blur:i64 passes:i64 rad:i64
  call fxset FX_TINT tint
  call fxset FX_ALPHA alpha
  call fxset FX_BLUR blur
  call fxset FX_PASSES passes
  call fxset FX_RAD rad
endfn

fn ink col:i64 sc:i64
  call fxset FX_INK col
  call fxset FX_SCALE sc
endfn

fn scene fb:buf t:i64
  call fx_init SW SH
  call fxset FX_T t
  ; deep water wallpaper with coloured glows
  call fx_wall fb 0x060d24 0x08303f
  call fxset FX_ALPHA 170
  call fx_glow fb 210 140 420 0x6a3cff
  call fxset FX_ALPHA 150
  call fx_glow fb 860 560 460 0x00c8ff
  call fxset FX_ALPHA 120
  call fx_glow fb 930 90 300 0xff4f9a
  ; caustic light over everything
  call fxset FX_SCALE 2
  call fxset FX_LIGHT 180
  call fx_caustic fb 0 0 SW SH
  ; bright shapes behind the glass, so each material has something to bend and blur
  call disc fb 170 330 70 0xff7a1a
  call disc fb 430 120 55 0x2be3a0
  call disc fb 700 250 80 0xff3d7f
  call disc fb 915 380 60 0x7d5cff
  call disc fb 330 560 45 0xffd23f
  call ink 0x050b1e 8
  call say fb 560 408 T_TITLE
  call ink 0xffffff 8
  call say fb 556 404 T_TITLE
  ; Aero window
  call fx_rect 50 60 430 300 16
  call fx_shadow fb 10 22 150
  call material 0x2f6fd8 92 10 2 16
  call fxset FX_KIND KIND_AERO
  call fx_panel fb 50 60 430 300
  call disc fb 448 82 8 0xff5f57
  call disc fb 424 82 8 0xfebc2e
  call disc fb 400 82 8 0x28c840
  call ink 0xffffff 3
  call say fb 74 74 T_AERO
  call ink 0xd8e8ff 2
  call say fb 74 110 T_AERO2
  call fx_rect 74 150 382 186 10
  call material 0xffffff 40 6 2 10
  call fxset FX_KIND KIND_FROST
  call fx_panel fb 74 150 382 186
  call ink 0x1d2b48 2
  call say fb 92 168 T_AERO3
  ; Frost panel
  call fx_rect 540 50 434 170 22
  call fx_shadow fb 10 22 120
  call material 0xeef4ff 78 18 3 22
  call fxset FX_KIND KIND_FROST
  call fx_panel fb 540 50 434 170
  call ink 0x13203a 4
  call say fb 566 76 T_FROST
  call ink 0x2a3a5c 2
  call say fb 568 128 T_FROST2
  ; plain blur card
  call fx_rect 540 250 190 130 18
  call fx_shadow fb 8 18 110
  call material 0x0c1424 50 6 2 18
  call fxset FX_KIND KIND_BLUR
  call fx_panel fb 540 250 190 130
  call ink 0xffffff 3
  call say fb 560 272 T_BLUR
  ; liquid glass lens over the bright disc
  call fx_rect 770 230 170 170 85
  call fx_shadow fb 12 20 90
  call fxset FX_STR 900
  call material 0xffffff 14 2 1 85
  call fxset FX_KIND KIND_LIQUID
  call fx_panel fb 770 230 170 170
  ; liquid glass dock
  call fx_rect 150 470 724 112 56
  call fx_shadow fb 12 24 120
  call fxset FX_STR 520
  call material 0xffffff 22 3 2 56
  call fxset FX_KIND KIND_LIQUID
  call fx_panel fb 150 470 724 112
  call ink 0xffffff 3
  call say fb 200 497 T_LIQUID
  call ink 0xe0f4ff 2
  call say fb 202 535 T_REFR
  call fx_rect 0 598 1024 42 0
  call fx_fill fb 0x040814 150
  call ink 0xbfe9ff 2
  call say fb 20 612 T_CAPTION
  call ink 0x7fdcff 2
  call say fb 846 612 T_CAUSTIC
endfn
