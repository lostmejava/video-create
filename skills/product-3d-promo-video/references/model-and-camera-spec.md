# Model, Screen, LED & Camera Specification (Noxcom optical switch v9)

All coordinates in **meters**, world origin near product center. Front face at **−Y**, rear at **+Y**, **+Z up**. Model asset in scripts: `assets/optical_switch_v9.glb` (MD5 `7d1a9951b4278947da3e9576a0945685`); HDRI `assets/studio_small_09_1k.hdr`.

## 1. Enclosure & overall bounds

| Object | x | y | z |
|---|---|---|---|
| `enclosure_body` | −0.1500 … +0.1500 | −0.1750 … +0.1750 | 0.0000 … 0.1600 |
| Front handles (`handle_left/right`) | −0.1485…−0.1355 / +0.1355…+0.1485 | −0.2255 … −0.1730 | 0.0180 … 0.1420 |
| Rear handles (`rear_handle_left/right`) | same x ranges | +0.1730 … +0.2095 | 0.0180 … 0.1420 |
| Full bounds used by cameras/lights | ≈ −0.170 … +0.170 | −0.2255 … +0.2095 | −0.0103 … +0.1703 |

Model center `center ≈ (0.0, −0.008, 0.080)`; `max_v.z = 0.1703`.

## 2. Front panel landmarks (as seen from front camera at −Y)

| Element | World coords | Notes / px reference |
|---|---|---|
| Screen face (`SCREEN_UI`) | x −0.123 … −0.015, z 0.0655 … 0.1265, y ≈ −0.181 | UV planar-mapped from world bbox by scripts; UI emission 3.8 |
| Status LEDs (`led_standby/led_run/led_fault`) | x −0.120 / −0.110 / −0.100, z 0.0325…0.0375, y −0.1815…−0.1785 | 5 mm circles; order left→right: STANDBY amber, RUN green, FAULT red |
| LED silk labels (`lbl_standby/run/fault`) | x centers ≈ −0.126 / −0.1125 / −0.0975, z 0.026…0.029 | white print |
| INT button (`int_button/collar`) | x ≈ −0.060, z ≈ 0.022 | green mushroom button |
| OUT1–8 green caps | two columns x=0.026 and 0.048; rows z=0.122, 0.0925, 0.0645, 0.038; front y ≈ −0.196 | cap centers; caps ~13 mm dia |
| Logo (`logo_*`) | x ≈ −0.078, z ≈ 0.1455 | white print |

For camera checks project these 8 port centers: `[(x, −0.192, z) for x in (0.026, 0.048) for z in (0.122, 0.0925, 0.0645, 0.038)]`.

**LED state rule (running)**: `led_run` lit (emission color `(0.008,1.0,0.035)`, strength 8.0); `led_standby` base `(0.23,0.105,0.012)` emission 0; `led_fault` base `(0.23,0.012,0.010)` emission 0. This block is in `front_scan.py/front_end.py/orbit_v9b.py` right before `scene.frame_set(scene.frame_start)`.

## 3. Rear panel landmarks (seen from rear camera at +Y; image right = world −X)

| Port | World x / z center | Depth/extent | Notes |
|---|---|---|---|
| Trigger (`rear_trigger/rim`) | x 0.0262…0.0329, z 0.0352…0.0418 | y 0.1711…0.1775 | flush hole; **no screws around** |
| USB Type-B (`rear_usb_shell/tongue/contacts`) | x 0.0563…0.0687, z 0.0334…0.0446 | y 0.1696…0.1775 | sloped-shoulder shell, ivory tongue, 4 gold contacts |
| LAN RJ45 (`rear_lan_jack/contacts/LEDs`) | x 0.0770…0.0930, z 0.0322…0.0458 | y 0.1630…0.1775 | 8 gold spring fingers tilted −20°, green/yellow LED top corners |
| Power hex plate (`rear_power_plate`) | x −0.0876…−0.0284, z 0.027…0.069 (flange −0.093…−0.023, z 0.021…0.075) | y 0.1775…0.1807 | red rocker at x −0.0503…−0.0396, z 0.0405…0.0555; static ON (v10 has no switch animation) |
| Fan grille (`rear_fan_grille`) | x −0.0798…−0.0362, z 0.0832…0.1268 | y 0.1775…0.1799 | punched holes + 4 corner screws |

Lighting for rear shot: rear cameras at +Y looking −Y; image right corresponds to −X (smaller x) → Trigger appears right of USB/LAN.

## 4. Camera conventions & framing math

- Camera key format: `(frame, V(loc), V(tgt), lens_mm)`; sensor width 36 mm, 1920×1080; no DOF; clip 0.005–100.
- Aim helper used by scripts: `(tgt − loc).to_track_quat("-Z", "Y")` (up = world Z).
- Frame width at target distance `d`: `W_m = 2·d·18/lens`; height = `W_m·9/16`; pixel scale `fpx = lens/36·1920`.
- Offline projector (local check before Blender render, from `UI/_design.py`):

```python
import numpy as np, math
W,H,SW=1920,1080,36
def cam(loc,tgt):
    loc=np.array(loc,float); tgt=np.array(tgt,float)
    d=tgt-loc; f=d/np.linalg.norm(d); z=-f
    x=np.cross([0,0,1],z); x/=np.linalg.norm(x)
    y=np.cross(z,x); R=np.stack([x,y,z],axis=1); return loc,R
def ray_hit(loc,R,lens,px,py,plane_y=-0.181):
    fpx=lens/SW*W; xc=(px-W/2)/fpx; yc=-(py-H/2)/fpx
    dw=R@np.array([xc,yc,-1.0]); t=(plane_y-loc[1])/dw[1]
    return loc+t*dw
def corner_land(loc,tgt,lens):      # 4 frame corners intersecting front plane (x,z)
    l,R=cam(loc,tgt)
    return [tuple(np.round(ray_hit(l,R,lens,px,py)[[0,2]],3)) for px,py in [(0,0),(W,0),(W,H),(0,H)]]
def proj(loc,tgt,lens,p):           # world point -> pixel
    l,R=cam(loc,tgt); v=R.T@(np.array(p,float)-l); fpx=lens/SW*W
    return (round(W/2+(v[0]/-v[2])*fpx), round(H/2-(v[1]/-v[2])*fpx))
```

- Scan v6 check: frame 1 `corner_land` ≈ x −0.174..0.061, z 0.054..0.189; frame 144 ≈ x −0.179..0.058, z −0.033..0.103. Ports px x 1627..1864 (right side); left body edge px ≈210–260; top edge y≈234 at f1, bottom edge y≈824 at f144.
- Ending still check: camera `(0,−0.86,0.128)→(0,−0.05,0.085)`, lens 60: bbox width ~84 % of 4K frame, product spans z ≈ −0.01..0.17; preview composite uses product width 820 px on 1920 canvas.

## 5. Materials & lighting (reference)

- Rendering: Cycles GPU (OptiX), 144 spp (scan/orbit), 256 spp (4K ending still), 48 spp (rear v10); adaptive 0.02; denoise on; View Standard, Exposure −0.30, Gamma 1.0; motion blur off (`MV_NOBLUR=1`); env `MV_LSCALE=0.10`, `MV_FRONT=1.0`, `MV_ENV=0.10`.
- Lights (relative to model bbox; energies × MV_LSCALE): Key softbox 8 (warm white), Front fill 7, Rear rim 24, Rear back-fill 48, Left strip 34, Right strip 34, Top strip 22.
- Material dispatch by object name: `SCREEN_UI*` emissive UI; `lbl_*`/`logo_*` white emission 0.35; `*cap*`/`int_button`/`int_collar` green plastic rough 0.42; metal tokens (`screw/flange/barrel/pin/contact/tongue/tip`) dark steel base `#0a0d12` metallic 1.0 rough 0.18; black enclosure tokens (`enclosure/top_lid/front_bezel/panel/handle/heat_fin/bumper/guard/eave/lid`) `#050607` rough 0.24 spec 0.16 coat 0.08 + micro-noise bump; other dark satin aluminum `#2a2b2d` metallic 0.85 rough 0.45.
- Rear v9 geometry originally rebuilt in `rear_ports_v7.py` (now baked into `optical_switch_v9.glb`): IEC C14, LAN shield+8 gold fingers+LEDs, USB‑B sloped shell/tongue/contacts, hex power plate + red switch, punched fan grille with 4 cross-slot screws, flush Trigger. See full workflow doc for the old module if a different product needs a build() geometry module.
