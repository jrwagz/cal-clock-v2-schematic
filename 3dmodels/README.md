# Project 3D models

KiCad's library has no model for these parts, so this folder has simplified
ones. All other parts use KiCad's own library through `${KICAD10_3DMODEL_DIR}`,
which is not copied here.

`make-models.py` draws every file here from datasheet dimensions. No
manufacturer, LCSC or EasyEDA CAD file was used, because none was confirmed as
redistributable. The models are original work under CERN-OHL-P-2.0, like the
rest of the project.

| File | Ref | Size (mm) | Source of dimensions |
|---|---|---|---|
| `USB_C_HRO_TYPE-C-31-M-12.step` | J1 | 8.94 x 7.30 x 3.26 | HRO drawing (LCSC C165948); depth from the footprint, drawing says 7.35 |
| `JST_VH_B4PS-VH.step` | J2 | 15.78 wide, 8.5 high | JST VH catalogue p. 3 (C157996); post height and latch thickness scaled from the drawing |
| `SW_Alps_SKRTLAE010.step` | SW1 | 4.5 x 3.4 x 3.3 | Alps SKRT drawing (C110293) |
| `SW_XKB_TS-1187A-B-A-B.step` | SW2, SW3 | 5.1 x 5.1 x 1.5 | XKB drawing (C318884) |
| `Vishay_VEML7700-TT.step` | U8 | 6.8 x 3.0 x 2.35 | Vishay 84286 rev 1.8 p. 10 (C1850416); position on the pads is estimated, as in the footprint |
| `Buzzer_SMD8530-16.step` | BZ1 | 8.5 x 8.5 x 3.0 | XHXDZ drawing (C49246948); the size of the sound port is assumed |
| `panel-160x80.step` | none | 160 x 80 x 14.5 | Panel size from `layout-notes.md`; used only in `renders/iso-panel.png` |

Limits:

- Bodies are boxes. Solder tabs, shell legs and guide pegs are left out, except
  the J2 posts. Do not use them to check clearance under the board.
- J2 is shown unmated. A mated plug is 10.5 mm high (`layout-notes.md`).
- J4 uses KiCad's generic 2x8 socket. The real socket is not chosen yet.
- J2 uses a stock KiCad footprint, so its model path is set only in
  `calclock.kicad_pcb`. "Update Footprints from Library" can reset it; the
  render script then fails and names the part.

To add or change a model, edit `make-models.py`, run
`uv run 3dmodels/make-models.py`, and point the footprint at
`${KIPRJMOD}/3dmodels/<file>`, in both `CalClock.pretty` and the board.
