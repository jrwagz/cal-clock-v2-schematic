# Requirements for the clock case

- **The clock:** a desk and nightstand calendar clock that stands on a shelf and also hangs flat on a wall. A 64 x 32 LED panel (P2.5, 160 x 80 mm) shows time and calendar through a black diffuser.
- **What goes in:** diffuser, LED panel, our board plugged onto the panel's back, one short power cable between them. USB-C from outside feeds everything: 5 V, up to 3 A.
- **Front** is the diffuser. All parts of the board face the **back wall**. USB-C and the USER button are on the left seen from behind, which is the **right side seen from the front**.
- **Coordinates:** seen from behind, zero at the top left corner of the panel, x to the right, y down, in mm. "z" is the height above the board, towards the back wall.
- **3D model:** `renders/calclock.step` has the board with its parts. Its origin is the same corner, at the underside of the board.

**State: draft.** It follows the newest board on `main` (see [VERSION](../VERSION)); last read in full against v0.1.0-alpha.13 on Dec 30, 2026.
**Locked** will mean: when the order files of the first five boards go out, the board stops changing, and so does this document. After that a change needs a new case version and a line in the [change log](#change-log).

![Front to back stack, and the board seen from behind](enclosure.svg)

**No panel and no board has been measured yet.** Panel positions come from a photo and can be 1 mm off. Do not print a final case before the panel is measured.

How to read the tables:

- **Firm:** **must**, should, or open (the number can still change; see [Open](#open)).
- **Sure:** measured, datasheet, calculated, photo (+/-1 mm), assumed, or owner (decided by the project owner). "Calculated, Dec 30" means a model of Dec 30, 2026 that no measurement has confirmed.
- Every ID is used once and never again. [Placement constraints](placement-constraints.yaml) are named by their id, like `inside-case`.

## Positions on the board

A test compares x and y with the board file, so this table is always right for the board on this branch. They are the origins of the footprints. For J1, J2, J6 and U8 the last column says what counts for the case.

| Part | x | y | z | What it is, and what counts for the case |
|---|---:|---:|---:|---|
| H1 | 16.6 | 6.7 | 0 | M3 screw |
| H2 | 16.6 | 73.3 | 0 | M3 screw |
| H3 | 67.1 | 73.3 | 0 | M3 screw |
| H4 | 92.4 | 6.7 | 0 | M3 screw |
| H5 | 6.7 | 55.5 | 0 | Hole for a stud of the panel, no screw |
| J1 | -0.6 | 62.74 | 3.26 | USB-C. Centre of the opening: y 62.74, z 1.6. Its face is at x -4.3 |
| SW1 | -2.0 | 19.0 | 3.3 | USER button, pressed towards +x. Tip at x -4.09, z 1.7 |
| SW2 | 73.3 | 12.2 | 1.5 | BOOT button, pressed from behind |
| SW3 | 5.6 | 8.9 | 1.5 | RESET button, pressed from behind |
| U8 | 71.95 | 7.6 | 2.35 | I2C light sensor. It faces the back; its light comes from the top edge, through the shaft (ENC-LIGHT-5). Its light spot is at (71.95, 6.1) |
| BZ1 | 50.3 | 65.0 | 3 | Buzzer. Its sound port is in its lower side, at (50.3, 69.25), about 1.6 above the board (assumed), and looks down (ENC-OPEN-9) |
| U9 | 62.0 | 6.07 | 0.7 | Motion sensor. It must feel a tap on the case (ENC-MOUNT-12) |
| D2 | 31.95 | 52.2 | 1.6 | RGB LED, shines back |
| D3 | 5.85 | 73.4 | 1.1 | Red LED, always on |
| D4 | 61.2 | 73.3 | 1.1 | Red LED, always on, dimmer |
| U3 | 49.0 | 9.3 | 3.1 | Radio module, x 40 to 58, y -3.5 to 22. Antenna: y -3.5 to 2.5 |
| J2 | 28.35 | 60.4 | 10.5 | Power to the panel, 8.5 high without its plug. With it: x 26.4 to 42.2, y 67.6 to 80.9 |
| C2 | 22.2 | 53.2 | 7.7 | Capacitor. Only J2 is higher, also without its plug |
| J5 | 83.6 | 10.3 | 6.3 | STEMMA QT socket, height with its plug |
| J6 | 62.13 | 22.7 | 0 | Header, not fitted: 2 x 8 holes, x 62.1 to 79.9 |

## Values shared with the constraints

The same test compares these with [placement-constraints.yaml](placement-constraints.yaml) (key: id and value) or with the board file (`board`).

| Value | mm | Key |
|---|---|---|
| Case outside, width x height x depth | 176, 96, 43 | `inside-case.outer_size_mm` |
| Inside of the case walls: left, top, right, bottom | -5, -5, 165, 85 | `inside-case.inner_box` |
| Side wall | 3 | `inside-case.wall_mm` |
| Diffuser | 170, 90 | `inside-case.diffuser_mm` |
| Front layer (diffuser or front wall) | 3 | `part-height.front_wall_mm` |
| Diffuser to panel | 8 | `part-height.diffuser_space_mm` |
| Panel with its frame, depth | 14.5 | `part-height.panel_mm` |
| Panel frame to board | 0.5 | `part-height.board_to_frame_mm` |
| Board thickness | 1.6 | `part-height.board_mm` |
| Highest part, with its plug | 11.4 | `part-height.max_height_mm` |
| Free space behind it | 1 | `part-height.clearance_mm` |
| Back wall | 3 | `part-height.back_wall_mm` |
| Height of J2 with its plug | 10.5 | `part-height.tallest_today_mm.J2 with plug` |
| Height of C2 | 7.7 | `part-height.tallest_today_mm.C2` |
| Board edges: left, top, right, bottom | -4, 2.5, 96, 78 | `board.outline` |
| Window in the board for the panel's 5 V connector | 65.9, 28.5, 90.5, 53.5 | `board.window` |
| Screw holes, diameter | 3.4 | `screw-holes.hole_mm` |
| Stud hole, diameter | 5.2 | `stud-hole.hole_mm` |
| USB-C face past the left board edge | 0.3 | `j1-left-edge.past_edge_mm` |
| USER button tip past the left board edge | 0.09 | `sw1-left-edge.past_edge_mm` |
| Antenna past the top board edge | 6.0 | `u3-top-edge.past_edge_mm` |
| Opening of the panel's frame: left, top, right, bottom | 9.4, 14, 150.6, 66 | `tails-in-opening.opening_box` |
| Light shaft, inside, seen from behind: centre | 72, 0.45 | `sensor-window.today` |
| Light shaft, inside, seen from behind: width, height (x 65.0 to 79.0, y -8 to 8.9) | 14, 16.9 | `sensor-window.size_mm` |
| Light shaft, inside: from z, to z | 3.2, 13.9 | `sensor-window.z_mm` |
| Light shaft, opening in the top edge: x, z | 14, 10.7 | `sensor-window.opening_mm` |
| Clear cover of this opening, thickness | 1.5 | `sensor-window.cover_mm` |
| Opaque shade round U8, inside: left, top, right, bottom | 67.7, 3.6, 76.2, 8.9 | `sensor-window.shade_box` |

## 1. Size and stack

| ID | Requirement | Firm | Sure | Source | Check on the printed case |
|---|---|---|---|---|---|
| ENC-SIZE-1 | Outside at most 176 x 96 x 43 mm. The height is in dispute: ENC-Q-1 | **must** | owner | `inside-case` | Calipers |
| ENC-SIZE-2 | Board and radio module fit inside the walls: x -5 to 165, y -5 to 85 | **must** | owner | `inside-case` | Board on panel slides in without force |
| ENC-SIZE-3 | 12.4 mm free from the board to the inner face of the back wall: 11.4 for parts, 1 spare | **must** | assumed | `part-height` | Depth gauge; J2 with its plug does not touch the back |
| ENC-SIZE-4 | Layers from front to back: 3 + 8 + 14.5 + 0.5 + 1.6 + 11.4 + 1 + 3 = 43 mm. Today's parts need 42.1. The 3 mm at the front are not enough for sheet and lip: ENC-Q-10 | **must** | assumed | `part-height`; [layout notes](../layout-notes.md#outline) | Sum of the measured layers |
| ENC-SIZE-5 | About 5 mm more room below J2 than the 4.1 mm that the case has today, so about 9 mm from its plug (y 80.9) to the bottom wall. 9.0 are needed by calculation, 8.3 for the cable and 0.7 because the board can move: ENC-Q-1 | open | owner, Dec 25, 2026 | `j2-plug-room` | Cable bends down and back without pulling the crimps |
| ENC-SIZE-6 | Walls 3 mm, only the floor of a cable pocket 2 (ENC-Q-1); large flat walls ribbed or stiff enough that they do not press on parts or buttons | should | assumed | [Checklist](review-checklist.yaml) ESS-72, ESS-73 | Press the middle of the back by hand: no contact |

## 2. Mounting, assembly and service

| ID | Requirement | Firm | Sure | Source | Check on the printed case |
|---|---|---|---|---|---|
| ENC-MOUNT-1 | The case holds the **panel**. The board hangs on the panel by J4 and four M3 screws, H1 to H4, and the case never pushes on it | **must** | photo | `screw-holes` | Shake test: nothing moves; no wall or rib touches the board |
| ENC-MOUNT-2 | Heads of these screws at most 5.7 mm wide, no metal washer | **must** | datasheet | [Panel fit](../panel-verification.md#panel-fit) | Calipers |
| ENC-MOUNT-3 | H1 to H4 use four of the panel's M3 inserts. The case uses other inserts, or clamps the panel at its frame. Where the other inserts are is ENC-Q-3 | **must** | photo | [Panel fit](../panel-verification.md#panel-fit) | No case screw meets a board screw |
| ENC-MOUNT-4 | The panel's plastic stud at H5 stays free: about 3 mm high, 2.5 to 3.4 thick. A photo suggests a second one on the opposite side of the panel | **must** | photo | `stud-hole` | Panel lies flat in its seat |
| ENC-MOUNT-5 | The diffuser (170 x 90 mm, 2.6 mm acrylic) covers the whole panel and is held at its rim, without glue on the visible area | **must** | assumed | [Product page](https://www.adafruit.com/product/4594) | No light at the rim; no rattle |
| ENC-MOUNT-6 | The board goes onto the panel first (J4, screws, power cable), then both go into the case from behind. J1 and SW1 sit only 0.7 and 0.9 mm from the side wall, and with the first, loose seat the board can move 0.7. So nothing is left at J1, and it can rub along the wall on its way in. In its place it stands in the USB opening and touches nothing. The seat of 0.3 mm (ENC-MAKE-4) leaves 0.2: make it as soon as the panel is measured. A case with the loose seat needs a groove inside the wall, 0.5 deep and 11 wide, centred at y 62.74, from the back rim to the opening. At 96 mm height the cable of J2 is in the way: ENC-Q-1 | **must** | calculated | [Positions](#positions-on-the-board) | Assemble and take apart three times |
| ENC-MOUNT-7 | The back opens with screws, without breaking or prying anything. A service needs the open back for all test pads | **must** | owner for the pads; screws assumed | [Bring-up](../panel-verification.md#bring-up) | Open and close ten times |
| ENC-MOUNT-8 | Snap fits, plungers and flexible parts stay below the strain that the plastic takes again and again | **must** | assumed | [Checklist](review-checklist.yaml) ESS-77 | 100 presses, 20 openings |
| ENC-MOUNT-9 | Before printing, put the board's STEP model and the panel into the model of the case: nothing overlaps. In a flat case of 96 mm the cable of J2 does: ENC-Q-1 | **must** | assumed | [Checklist](review-checklist.yaml) ESS-75, ESS-76 | In CAD |
| ENC-MOUNT-10 | Four spacers of 0.5 mm, not metal, between the panel's frame and the board, one at each screw H1 to H4. Without them nothing holds this gap. They are in no parts list yet. The final thickness comes from the measured panel: ENC-Q-7 | **must** | calculated, Dec 30 | [Panel fit](../panel-verification.md#panel-fit) | Feeler gauge at all four screws; J4 fully seated |
| ENC-MOUNT-11 | Nothing stands out of the back: it lies flat on the wall. The case screws are countersunk (in the trial case their heads stood out 1.7 mm) | **must** | calculated, Dec 30 | ENC-USE-1 | A straight ruler across the back |
| ENC-MOUNT-12 | A tap on the case reaches the motion sensor U9: hard posts of the back press on the panel, foam is only in front of it, and board and panel do not rattle | should | assumed | [Placement](../layout-notes.md#placement) | [M14](prototype-test-plan.md#m14-the-motion-sensor): at least 18 of 20 taps on the top, the sides and the back, standing and hanging |

## 3. Openings

The USB-C opening and the USER button are in the left side wall seen from behind, the two service holes in the back, the light shaft in the top edge.

| ID | Requirement | Firm | Sure | Source | Check on the printed case |
|---|---|---|---|---|---|
| ENC-OPEN-1 | USB-C: centre y 62.74, z 1.6. The socket's face is 3.7 mm behind the outside of the wall, so the **body of the plug** must go through the whole wall. Free opening at least 15 x 8.4 mm, long side along y. It takes a plug of up to 13.0 x 7.8 with 0.3 mm of clearance on each side (ENC-MAKE-4). Along y the board can also move 0.7 to each side with the first seat (0.5 panel, 0.2 screw holes). For a larger plug: plug + 2.0 along y, plug + 0.6 across. It still stops every coin, and a spark meets the socket's grounded metal first, as before | **must** | calculated; plug envelope 12.85 x 7.0 from second-hand sources ([1](https://yksi.ai/learn/usb-c-dimensions/), [2](https://github.com/crimpdeq/crimpdeq-case/pull/7)); position from the board | [Case fit](../panel-verification.md#case-fit) | The bundled cable clicks in fully, and so does one thicker cable |
| ENC-OPEN-2 | USER button: a plunger or flexible tongue at y 19.0, z 1.7, **with a soft tip**. The switch's tip is 0.9 mm from the inner wall, travel 0.2 mm. Free play at rest. No fixed stop, because the panel can move in its seat (ENC-Q-14): the soft tip gives way at a hard push. Its back side has a slope of 45 degrees: with the loose seat the board pushes it 0.35 mm outwards on the way in | **must** | datasheet | [Placement](../layout-notes.md#placement) | Click felt with the panel pushed to either side; not pressed at rest; the button still works after ten hard pushes |
| ENC-OPEN-3 | BOOT: hole of 2.6 mm in the back at (73.3, 12.2) for a round wooden toothpick (2.0 to 2.2 mm), its point cut off. **No wire on the closed clock:** it leads a spark from the hand into the chip. Touch the metal of the USB socket first | **must** | calculated, Dec 31 | [Service holes](../layout-notes.md#consequence-of-the-orientation) | The blunt toothpick clicks the button at the first try |
| ENC-OPEN-4 | RESET: the same at (5.6, 8.9) | **must** | datasheet | as ENC-OPEN-3 | as ENC-OPEN-3 |
| ENC-OPEN-5 | Behind each of these holes a guide tube, 2.6 mm inside, 4.6 outside, that ends 1.0 mm above the button (1.5 is enough once the seat has at most 0.3 mm of play). The button's top is 10.9 mm from the inner face of the back | **must** | calculated | as ENC-OPEN-3 | Tube touches no part and no cable |
| ENC-OPEN-6 | The light sensor U8 looks out of the **top edge** of the case, through a shaft (ENC-LIGHT-5): opening 14 x 10.7 mm, x 65.0 to 79.0, z 3.2 to 13.9. No window in the back. Only 1.0 mm is left between the shaft and the tube of BOOT: make this wall one piece with the tube | **must** | owner, Dec 30, 2026; numbers calculated | `sensor-window` | Look down the opening: white inside, and nothing in the way |
| ENC-OPEN-7 | Slots for air: section 5. No slot in front of the panel's light space | **must** | calculated, Dec 30 | ENC-HEAT-1 | Dark room, white picture: no light from the slots |
| ENC-OPEN-9 | The sound of the buzzer BZ1 leaves through the **bottom edge**: at least 60 mm² open in the bottom wall between x 50 and 62. The first two slots of ENC-HEAT-3 beside the cable give 70, if the first one starts at x 55 at the latest: count the slots from the cable, not from the end of the row. No rib, foam or cable between the port at (50.3, 69.25) and them, and the cap of D4 (ENC-LIGHT-6) does not close the way | **must** | assumed | [Placement](../layout-notes.md#placement) | [M13](prototype-test-plan.md#m13-the-buzzer): at 1 m the closed clock is at most 6 dB (assumed) quieter than the open board, on a shelf and on a wall |
| ENC-OPEN-8 | J5, J6 and the test pads need **no** opening. They are reached with the back off. With the case closed only USB, USER, BOOT and RESET can be reached | **must** | owner for ESD; rest assumed | [Bring-up](../panel-verification.md#bring-up) | Close the case: only USB, USER and the two holes can be reached |

## 4. Cables

| ID | Requirement | Firm | Sure | Source | Check on the printed case |
|---|---|---|---|---|---|
| ENC-CABLE-1 | The power cable (200 mm, 4 wires) leaves J2 downwards, turns up **over the side with the parts**, between the board and the back wall, and ends at the panel's connector in the board's window. It does not fit between board and panel: 0.5 mm there, a wire is 1.7. Lead it beside the plug of J2, not over it: only 1.9 mm are free there. Give the bend and the spare length a place. The bend needs 8.3 mm below the plug (wires of 1.7 mm, inner bend of twice that), which a flat case of 96 mm does not have: ENC-Q-1 | **must** | drawing | [Case fit](../panel-verification.md#case-fit) | No pull on the crimps with the back closed |
| ENC-CABLE-2 | It stays clear of the bottom slots, the light shaft, both guide tubes and the antenna. A clip or a rib holds it. No slots where it bends, x 26 to 52; with a pocket x 25 to 53.5, its walls included. At 96 mm: ENC-Q-1 | **must** | calculated, Dec 30 | ENC-HEAT-4 | Look with the back off, then shake and look again |
| ENC-CABLE-3 | Supply and return wires stay side by side: less radio noise | should | calculated, Dec 30 | Model of the cable loop | Look |
| ENC-CABLE-4 | A pull or a push on the USB cable goes into the case, not only into the solder joints of J1: a clip on the case holds the cable (ENC-CABLE-7), standing and hanging. The opening does not guide the plug | should | assumed | [Checklist](review-checklist.yaml) ESS-80 | Pull 10 N in every direction: J1 does not move against the wall |
| ENC-CABLE-5 | No sharp edge touches a wire | **must** | assumed | | Finger along every edge near a cable; after the shake test no mark on a wire |
| ENC-CABLE-6 | The STEMMA QT cable of a prototype leaves J5 to the right or down, taped. About 5 mm are left for its bend | **must** | datasheet | [Placement](../layout-notes.md#placement) | Not against the light shaft, whose wall is 1.6 mm from the plug, and not in front of BOOT |
| ENC-CABLE-7 | A clip on the case takes the pull of the USB cable. On a wall, a tooth in the keyholes stops the clock from being lifted. A pull of 6 N down on a straight plug lifts it off the far screw (weight of 0.43 kg estimated) | **must** | calculated, Dec 30 | ENC-USE-4 | Hang it, pull the cable down with 10 N: it stays on both screws |

## 5. Heat and material

**Nothing here is measured.** All temperatures come from a model of an assumed case, Dec 30, 2026. It is within 3 % on average of a published test of a vented plastic box (-13 to +31 %), but 28 to 46 % too cool for short boxes like ours.
The panel makes most of the heat, not the board: about 9 of 11 W at the highest current.

| ID | Requirement | Firm | Sure | Source | Check on the printed case |
|---|---|---|---|---|---|
| ENC-HEAT-1 | Slots with 10 cm² free area at the bottom **and** at least 9 cm² at the top, in the bottom and top edge walls, behind the panel. **Slots in the back do not count:** the clock hangs flat. Under 5 cm² is too little, over 10 gains 2 °C. No slot from x 30 to the light shaft (ENC-RADIO-4): 9.2 cm² are left | **must** | calculated, Dec 30 and 31; +/-15 °C | Table below | M5: heaters in the empty box |
| ENC-HEAT-2 | Never slots at one end only, and never only in the back | **must** | calculated, Dec 30 | Table below | Cover one row: the board plate gets clearly warmer |
| ENC-HEAT-3 | Slots 2.5 mm wide, 14 mm long at the bottom and 15.5 at the top (z -4.1 to 11.4), ribs 2 mm, wall about 2.5 mm there. The row must be about **159 mm** long, and the feet at most 7 mm wide: 9.2 cm² at the top in 24 slots, at least 10.1 at the bottom. Start each part of the row beside its obstacle, cable or shaft. Only the part left of the antenna starts at the end of the row, x 0.5: 7 slots, the last one ends at x 30. 130 mm give only about 7.4 at the top. A 1.5 mm slot costs 3 °C, a 90 degree bend in both rows 4 °C | should | calculated, Dec 30 | Slot losses of [Baker 1987](https://www.aivc.org/sites/default/files/airbase_2851.pdf) | Count and measure; free area |
| ENC-HEAT-4 | Between the two rows of slots the way of the air is nowhere narrower than 10 cm²: behind and beside the board. For the slots themselves ENC-HEAT-1 counts | **must** | calculated, Dec 30 | | In CAD: the free area at every height (17 cm² in the trial case) |
| ENC-HEAT-5 | Feet at least 4 mm high, better 6 | **must** | calculated, Dec 30 | Table below | Calipers on the shelf |
| ENC-HEAT-6 | Flat on a wall is allowed, with the slots of ENC-HEAT-1: J1 is then 8 °C warmer than on a shelf. **In a room of 35 °C the cap of 2.1 A is too much there:** J1 gets 85 °C, its limit is 80. J1 allows 1.8 A (0.8 at the hot end of the model), the panel's back 0.9 A (ENC-Q-2). The [proposed firmware rule](heat-tool.md#a-rule-for-the-firmware) covers this: it allows about 0.6 A, and J1 stays at 55. The wall gets warm: temperatures below | **must** | calculated, Dec 30 | Tables below | M4 once more with the clock flat on a board: back wall, J1, panel |
| ENC-HEAT-7 | **Plastic: ASA** or one that is as firm when warm. PETG only where nothing touches the panel. No PLA. They soften under load at 93, 68 and 55 °C; creep starts lower | **must** | datasheet for [ASA](https://storage.googleapis.com/prusa3d-content-prod-14e8-wordpress-prusament-prod/2024/05/bc8551ef-tds_prusament-asa_2024_en.pdf) and [PETG](https://storage.googleapis.com/prusa3d-content-prod-14e8-wordpress-prusament-prod/2023/10/9f8d2165-tds_prusament-petg_n_en.pdf) | [Checklist](review-checklist.yaml) ESS-71 | Name on the spool; no change of shape after M4 |
| ENC-HEAT-8 | No foil and no metal paint inside. Foil on the back wall would make the air behind the board 8 °C hotter | **must** | calculated, Dec 30 | | Look |

Limits that count, and what the model gives at room 25 / 35 °C (closed case, and the slots of ENC-HEAT-1). Panel current: 0.5 A is an evening, 1.5 A bright, 2.1 A the cap in the firmware.

| °C | Limit | 0.5 A closed | 1.5 A closed | 1.5 A slots | 2.1 A closed | 2.1 A slots |
|---|---|---|---|---|---|---|
| J1, USB-C | 80, its maker | 45 / 54 | 70 / 78 | 56 / 66 | 86 / 94 | 67 / 76 |
| Panel's back | 70, our choice | 49 / 58 | 80 / 87 | 72 / 80 | 96 / 103 | 85 / 93 |
| Air behind the board | 80 at U3, 64 at F1 | 42 / 51 | 60 / 69 | 38 / 48 | 70 / 79 | 41 / 51 |
| Outside of the case, hottest face | ENC-SAFE-4 | 33 / 43 | 45 / 54 | 42 / 51 | 51 / 60 | 47 / 57 |

- **Hottest plastic:** where it holds the panel, close to the temperature of the panel's back.
- **No slot area brings the panel's back under 70 °C** at 1.5 or 2.1 A. See ENC-Q-2.
- **Flat on a wall, slots in the edges,** room 25 °C: the back wall gets 39 / 54 / 63 °C at 0.5 / 1.5 / 2.1 A, and 10 more in a room of 35 °C. At 2.1 A the panel's back gets 92 °C, and 99 in a room of 35 °C.
  Building materials are usually kept [under 90 °C](https://iaeimagazine.org/2001/2001july/installation-clearance-requirements-for-recessed-luminaries/).
- **Flat on a wall without slots, or with blocked ones,** the back of the case reaches about 100 °C outside, in a room of 25 °C at 2.1 A. This breaks ENC-SAFE-4.
- J1 at 2.1 A, room 25 °C, with the slots of ENC-HEAT-1:

| Case | J1 | Case | J1 |
|---|---|---|---|
| Free all round | 67 | Hanging, 8 mm gap | 69 |
| Feet 6 / 4 / 2 mm | 68 / 70 / 76 | Hanging flat, slots in the edges | 76, and 85 in a room of 35 °C |
| Slots in the back wall, low and high | 68 | Hanging flat, slots blocked or none | 119 |
| Slots at one end, or no feet | 86 | Slots five times worse than the formula | 74, and 83 in a room of 35 °C |

## 6. Light

| ID | Requirement | Firm | Sure | Source | Check on the printed case |
|---|---|---|---|---|---|
| ENC-LIGHT-1 | 8 mm from the panel's LEDs to the diffuser, parallel within 0.5 mm. The final distance is chosen by eye. A lip in front of the sheet leaves 7.2: ENC-Q-10 | open | assumed | [Case fit](../panel-verification.md#case-fit) | Look at a lit panel at 5, 8 and 10 mm |
| ENC-LIGHT-2 | A black seal (rib or foam) all round between panel and case. It keeps the panel's light out of the space behind, and out of the slots. It can overlap the panel's rim by 1 mm at most, because the first LEDs are 1.25 mm from the edge (from the pitch). With the play of the seat 0 to 1 mm are left: ENC-Q-14 | **must** | calculated, Dec 30 | | Dark room, white picture: nothing at the slots |
| ENC-LIGHT-3 | Matte black inside, except in the light shaft (ENC-LIGHT-5). With a white inside and no seal, the slots would glow at about 1/6 of the front, with a black one 1/400 | **must** | calculated, Dec 30, rough | | as ENC-LIGHT-2 |
| ENC-LIGHT-4 | An opaque shade round U8, from the board to the shaft, so that the sensor sees only the room, not the panel, D2, D3 or D4. Inside x 67.7 to 76.2, y 3.6 to 8.9: the board can move 0.7 mm to each side. Stiff from z 2 up to the shaft at z 3.2, soft black foam from z 0 to 2. A gap under it lets little light in, because U8 is 2.35 mm high: 0.1 % of the light inside the case at 0.3 mm, 0.8 % at 2 mm | **must** | owner; numbers calculated, Dec 30 | [Consequence of the orientation](../layout-notes.md#consequence-of-the-orientation) | Dark room, opening covered, panel from black to 1.5 A: the reading changes by 1 lx at most |
| ENC-LIGHT-5 | **White shaft** from the shade to the top edge, closed at the back. Inside x 65.0 to 79.0, y -8 to 8.9, z 3.2 to 13.9; walls 1.2 mm, 1.5 at the back. The back slopes from (y 8.9, z 3.5) to (y 0, z 13.9) and throws the light down. Black plastic, painted matte white inside. A fixed clear cover of 1.5 mm, flush with the top. Shaft and shade are one piece with the back; on the body they would stop the board on its way in. The top wall has a notch for them, open to the back, 0.3 mm wider on each side. It gives U8 7 to 24 % of the light at the front flat on a wall, 9 to 87 % on a shelf: [picture and table](#light-at-the-sensors-enc-q-4-and-enc-q-6) | **must** | owner, Dec 30, 2026; numbers calculated, room and paint assumed | `sensor-window` | First case, flat on a white and on a dark wall, lux meter at the front: U8 reads **at least 5 %** of it ([how](prototype-test-plan.md#m12-wi-fi-signal-bare-board-against-closed-clock)) |
| ENC-LIGHT-6 | D3 and D4 are always on, close to the bottom slots. On every board that has them, both get a loose opaque cap. On a wall they would shine through the slots onto it | **must** | calculated, Dec 30 | [Placement](../layout-notes.md#placement) | Dark room, panel black, on a shelf and on a wall: no red light outside |
| ENC-LIGHT-7 | D2 shines at the back wall. It is not visible from the front, and nobody sees it when the clock hangs flat: no function may depend on it. Whether it gets a window is ENC-Q-5 | open | owner | [Circuit](design-decisions.md#circuit) | None while ENC-Q-5 is open |
| ENC-LIGHT-8 | The walls let no light through: test the plastic at the thickness you print | **must** | assumed | | Dark room, white picture |

## 7. Radio

The dB values here are calculated (Dec 30, 2026, a 3D field model of module, board, panel, case and cables), not measured. Uncertainty: about 1.5 dB in total, 2 dB for
front and back, 4 dB in one direction. In total the closed clock should send about as well as the bare board: 0.6 dB less, with 3 dB less to the front.

| ID | Requirement | Firm | Sure | Source | Check on the printed case |
|---|---|---|---|---|---|
| ENC-RADIO-1 | No screw, insert, magnet or other metal of the case within 15 mm of the antenna: x 40 to 58, y -3.5 to 2.5. A steel M3 screw 3 mm beside it costs about 3 dB more, at 10 mm 0.4 dB (one screw position calculated). Screws in the wall count too: at the keyholes of ENC-USE-4 they are over 30 mm away | **must** | datasheet for the 15 mm; calculated, Dec 30, for the cost | `antenna-clear` | Look; then ENC-RADIO-3 |
| ENC-RADIO-2 | 1.5 mm from the antenna to the plastic of the top wall, as today, is enough. 3 mm gains only 0.3 dB | should | calculated, Dec 30 | `antenna-clear` | Calipers |
| ENC-RADIO-3 | The signal strength of the closed clock with the panel lit is compared with the bare board at the same place | **must** | calculated, Dec 30, for the expected values | [M12](prototype-test-plan.md#m12-wi-fi-signal-bare-board-against-closed-clock) | M12: look for a cause if the closed clock is more than 4 dB weaker on average, or more than 8 dB to the front |
| ENC-RADIO-4 | **No slot in the top edge between x 30 and the light shaft.** The antenna has no protection, and a spark of 15 kV runs 9 to 13 mm along plastic. The joint of the shaft's notch is only 10 mm away, so two ribs of 1.2 mm make it 14: on the top wall at x 61.6 to 62.8, down to y -0.6; on the back at x 60.1 to 61.3, y -4.7 to 1.6; both from z -2.1 to the back wall. The one on the top wall stands on a rib of the seat (x 60 to 66), so that it prints without support | **must** | calculated, Dec 31; reach from [Zhou](https://scholarsmine.mst.edu/ele_comeng_facwork/2523) | ENC-SAFE-3 | In CAD, board in the middle of its play: at least 13 mm of way from every opening to the antenna (the play takes up to 0.9). Then the discharge test |
| ENC-RADIO-5 | No metallic or carbon-filled paint, filament or foil anywhere on the case. Conductive paint on all of it except the front costs about 5 dB in total and 10 dB to the back. A foil only on the top cost nothing in the model: do not rely on it | **must** | calculated, Dec 30 | ENC-HEAT-8 | Data sheet of paint and filament; then ENC-RADIO-3 |
| ENC-RADIO-6 | No rule for the wall is needed. Flat on it, in total against the bare board: plasterboard -0.8 dB, brick -2.5, plasterboard with a steel stud behind the antenna -1.2 (without a wall -0.6) | should | calculated, Dec 30; +/-1.5 dB | | [M12](prototype-test-plan.md#m12-wi-fi-signal-bare-board-against-closed-clock) once more, flat on the wall |

## 8. Electricity and safety

| ID | Requirement | Firm | Sure | Source | Check on the printed case |
|---|---|---|---|---|---|
| ENC-SAFE-1 | Closed case: no finger and no coin reaches the board, the light sensor or the panel's back. The cover of the light shaft is fixed, because a finger fits into the opening. Slots of at most 15.5 mm length stop every coin (1 euro cent is 16.3 mm wide, a US dime 17.9) | **must** | calculated | ENC-HEAT-3 | Try a finger and the smallest coin at every opening |
| ENC-SAFE-2 | All voltages inside are 5 V or less, so there is no shock. A short is the danger: the supply gives 3 A. What fits into a service hole must meet only its button, a wire too: 0.8 mm thick, it ends at most 1.7 mm off the middle, and the nearest pad is 2.9 away | **must** | calculated, Dec 31 | ENC-OPEN-5 | Tilt a wire in the tube, clock unplugged: it cannot reach another part |
| ENC-SAFE-3 | Static discharge: no metal of the case touches the board. J5, J6 and the bare pads are covered in use, because they have no protection. TP2 (+3V3) is 11 mm from the slot at the buzzer: polyimide tape on it. USB, USER and BOOT have a clamp; RESET has only a capacitor. The clamp at BOOT is not enough for a wire in the hand (ENC-OPEN-3). The firmware has to [survive a spark](heat-tool.md#a-rule-for-the-firmware-after-a-spark). The light sensor is behind the fixed cover of its shaft | **must** | calculated, Dec 30 and 31 | [Checklist](review-checklist.yaml) ESS-15; [Prototype tests](../panel-verification.md#prototype-tests) | Discharge test on the case: the places and their order are in Prototype tests |
| ENC-SAFE-4 | Outside at most 60 °C, and 77 °C at a spot that is only touched for a moment. The back of a clock on a wall is such a spot: it is touched when the clock is taken off. The common limits for plastic are 77 °C up to 10 s, 60 °C up to 1 min and 48 °C for longer | **must** | [UL on IEC 62368-1](https://japan.ul.com/wp-content/uploads/sites/27/2014/06/1_techbrief_touchtemp.pdf); 60 is our choice | Table in section 5 | Thermocouple on the outside during M4 |
| ENC-SAFE-5 | If any part of the case is metal, stop and ask: the board has no place to earth it | **must** | datasheet | [Checklist](review-checklist.yaml) ESS-79 | Parts list of the case: no metal |
| ENC-SAFE-6 | No sharp edges and no loose small parts outside | **must** | assumed | | By hand |

## 9. Use

| ID | Requirement | Firm | Sure | Source | Check on the printed case |
|---|---|---|---|---|---|
| ENC-USE-1 | Stands on a shelf **and** hangs flat on a wall, with the same case | **must** | owner, Dec 30, 2026 | | Both, for a day each |
| ENC-USE-2 | Does not tip when tilted by 10 degrees in any direction, with the USB cable fitted | should | calculated, Dec 30: tips at 18 to 19 degrees (weights estimated, without the pull of the cable) | | Tilt it on a board |
| ENC-USE-3 | Pressing USER or plugging in USB does not push it along the shelf: rubber under the feet | should | assumed | | By hand |
| ENC-USE-4 | **Two keyholes** in the back, for screw heads up to 8 mm. Centres of their pockets: (12, 22) and (148, 22); the hole for the head is at y 26, the screw rests at y 18. Each pocket has its own floor, not below z 7, so that no screw reaches the board. One is 3 mm wider sideways, to set the clock level. A paper template comes with it. Each keyhole carries 2 kg. The clock is light: the panel is 176 g with its cables, board and case are not weighed | **must** | places calculated, Dec 30, on the trial case; strength not calculated; [panel page](https://www.adafruit.com/product/5036); 2 kg is our choice | ENC-RADIO-1 | Hang 2 kg on each for a day at 40 °C |
| ENC-USE-5 | USB cable and USER button stay reachable standing and hanging. This needs 65 mm free beside the USB opening, or a right-angle plug. BOOT and RESET can be reached only off the wall | **must** | assumed; 65 mm calculated, Dec 30 | | Try both |
| ENC-USE-6 | Dust is accepted. An insect net on the slots is not: it takes most of their effect (J1 67 to 80 °C) | should | calculated, Dec 30 | ENC-HEAT-1 | |
| ENC-USE-7 | 100 mm free above the clock, for the light sensor and the air | should | assumed | ENC-LIGHT-5, ENC-HEAT-1 | It stands in the instructions |
| ENC-USE-8 | Hangs on screws, not on adhesive strips: [3M](https://www.3m.com/3M/en_US/p/d/b5005640015/) names 41 °C as the limit, and the back gets hotter | **must** | datasheet; back calculated, Dec 30 | ENC-HEAT-6 | It stands in the instructions |

## 10. Production

| ID | Requirement | Firm | Sure | Source | Check on the printed case |
|---|---|---|---|---|---|
| ENC-MAKE-1 | 3D printed in a small series, without support in the slots and holes: gaps of 2.5 mm are bridged, slopes at most 45 degrees. Longer bridges, to test first: the USB opening (15), the floors of the light shaft (14) and of the keyhole pockets (12 and 15), a tongue for USER (6). The front wall of a cable pocket gets a slope of 45 degrees | should | assumed | | Print one end with slots first |
| ENC-MAKE-2 | Print so that the main forces run along the layers: screws, snaps, hanger, cable pull. The slots want the body printed front down, and then short case screws pull its layers apart. Way out: polyamide screws of about 35 mm into nuts at the front end (ENC-MAKE-3) | **must** | assumed | [Checklist](review-checklist.yaml) ESS-80 | Break test on a spare part |
| ENC-MAKE-3 | **Case screws and their nuts are polyamide**, M3, not metal and not into bare plastic. A metal one ends 2 mm from the front of the panel, and a spark of 8 kV jumps that. Strong enough: one M3 breaks at 370 N or more ([maker's table](https://www.nbk1560.com/en/products/technical/23_plasticscrew_tokusei/), second-hand); five times the weight of the clock is 21 N (0.43 kg estimated). Tighten by hand. Whether a worn nut can be replaced is ENC-Q-15 | **must** | calculated, Dec 31 | ENC-RADIO-1 | Open and close ten times; hang test of ENC-USE-4 |
| ENC-MAKE-4 | Clearances for printed parts that slide or plug: at least 0.3 mm each side. Panel seat: 0.5 mm each side for the first print, at most 0.3 once the panel is measured (ENC-Q-14). The board can move 0.2 mm more than the panel. Measure a print of 160 mm in the plastic of the case first: it can shrink by more than this play (0.5 % would be 0.8 mm, assumed for ASA) | should | assumed | [Panel fit](../panel-verification.md#panel-fit) | Test print of the seat |
| ENC-MAKE-5 | **Own design.** [MakerWorld 1593477](https://makerworld.com/models/1593477) is only something to look at: by our notes its licence does not allow changed versions or printed copies to be passed on. The same question comes before any other model is used | **must** | owner; licence not read again | [Open items](design-decisions.md#open-items-layoutmechanical--none-block-the-electrical-schematic) | The CAD file is our own and starts from an empty model |
| ENC-MAKE-6 | Diffuser: bought sheet, black acrylic, 305 x 305 x 2.6 mm, cut by us. A printed diffuser is only an experiment | **must** | owner | [Product](design-decisions.md#product); [sheet](https://www.adafruit.com/product/4594) | Receipt of the sheet; calipers: 170 x 90 x 2.6 mm |

## 11. Prototype and production

| ID | Requirement | Firm | Sure | Source | Check on the printed case |
|---|---|---|---|---|---|
| ENC-PROTO-1 | One case fits the prototype and the production board. Outline, holes, J1, J2, SW1 to SW3, U3, U8, U9 and BZ1 stay where they are | should | owner for the pin map; places assumed | [Prototype only](../BOM.md#prototype-only) | Fit both boards |
| ENC-PROTO-2 | Only on prototypes: the current sensor, D3 and D4 with their caps. The caps are required (ENC-LIGHT-6), but they are loose parts, not walls of the case | should | owner | as ENC-PROTO-1 | |
| ENC-PROTO-3 | U8 stays in production (owner, Dec 30, 2026). J5 is not decided: without it, its room (6.3 mm and the bend) can go | open | owner | as ENC-PROTO-1 | Look at the parts list before the production case |
| ENC-PROTO-4 | J6 is not fitted. No room is kept for a header there | open | owner | [J6](../README.md#expansion-header-j6) | Look at the parts list before the production case |
| ENC-PROTO-5 | The prototype case has slots that can be closed with tape, and room for thin thermocouple wires | should | calculated, Dec 30 | [M4 and M5](prototype-test-plan.md#m4-temperatures-at-three-loads) | |

## Open

Contradictions and gaps. The requirement stands as written until the line is closed.

| ID | What is not known or does not fit together | Who or what settles it | Changes |
|---|---|---|---|
| ENC-Q-1 | **Height.** 96 mm is a hard limit, and about 5 mm more below J2 was accepted. Both were decided on Dec 25, 2026. With a panel of 80 mm, 3 mm walls and 5 mm above the panel for the antenna, both together need about 101 mm. The antenna itself does not need more than these 5 mm (ENC-Q-11). The light shaft is the same at both heights. On a wall the pocket for the cable and the feet show from below; neither touches the wall. See [the three options](#options-for-the-height-enc-q-1). **Stays open until the panel and the cable are measured** (owner, Dec 30, 2026). To decide then as well: do the feet, and a pocket between them, count in the 96 mm? Recommendation: no, only the box counts, and the pocket never reaches lower than the feet | Panel and cable, then the owner | ENC-SIZE-1, -2, -5, ENC-MOUNT-6, -9, ENC-CABLE-1, -2, the diffuser |
| ENC-Q-2 | **Current.** The firmware may let the panel take 2.1 A. By the model the panel's back stays under 70 °C only up to about 1.4 A with slots in a room of 25 °C (range 1.0 to 1.9), 1.1 A at 35 °C, and 1.2 and 0.9 A in a closed case. The owner knows it; **the cap stays 2.1 A until it is measured**. 70 °C is our choice: the panel maker's own limit is not known | M4, M5; panel maker | Section 5 |
| ENC-Q-3 | **Panel.** Not measured: outline, depth, frame, inserts that are left for the case, second stud, weight. Our 14.5 mm of depth names a [product page](https://www.adafruit.com/product/5036) that says 14.7 now; then 42.3 of the 43 mm are used. **Only the measured panel can tell** also: where the frame ends (beside the board only strips of 2.5 mm at the top and 2 at the bottom are left to clamp it on the left); the height of its own 5 V plug (16.2 mm above its board assumed); thickness and stiffness of the cable; the distance of the first LEDs from the edge | Measuring a real panel, planned before Jan 8, 2027 | ENC-SIZE-4, sections 2 and 4, ENC-LIGHT-2 |
| ENC-Q-4 | **Wall. Closed (owner, Dec 30, 2026):** the clock stands on a shelf and also hangs flat on a wall, and the light sensor looks out of the top edge | Closed | ENC-USE-1, ENC-HEAT-6, ENC-OPEN-6, ENC-LIGHT-5 |
| ENC-Q-5 | **D2.** The RGB LED faces the back wall, and its place is open. Does it need a window or a light guide? | Owner, after the prototype | ENC-LIGHT-7 |
| ENC-Q-6 | **Reading of the light sensor. Closed (owner, Dec 30, 2026):** the analog sensor goes, and U8 stays, on the prototypes and in production. A white shaft brings it the light. What is left is a test: [M12](prototype-test-plan.md#m12-wi-fi-signal-bare-board-against-closed-clock) | Closed | ENC-OPEN-6, ENC-LIGHT-4, -5 |
| ENC-Q-7 | **Room behind the panel.** The frame looks 11.5 mm deep, J4 gives about 11, and the stack counts 0.5 mm of gap. A taller J4 moves the board back; only 0.9 mm are left. The spacers of ENC-MOUNT-10 get the thickness that J4 and the frame really leave | Panel measurement, choice of J4 | ENC-SIZE-3, -4, ENC-MOUNT-10, every z |
| ENC-Q-8 | **Air between panel and board.** By the photo the panel's frame closes this gap at the top and bottom. The numbers here count on that. The [heater box](prototype-test-plan.md#m5-the-empty-box-with-two-heaters) (M5) has a ring like the frame for this reason: about 72 / 60 °C with open slots. If the real gap lets air through, 65 / 54 °C | Look at the panel; M5 | Section 5 |
| ENC-Q-9 | **55 °C air** is assumed for F1, J6 and the material in other documents. The model gives 42 to 79 °C closed, and 33 to 51 °C with slots | M4 | ENC-HEAT-7, limits of J6 |
| ENC-Q-10 | **Front.** The stack has 3 mm for "diffuser or front wall", but the sheet is 2.6 mm, and a lip that holds it from the front needs about 1.2: together 3.8. Ways out: take 0.8 from the space for the light (7.2 instead of 8, judged by eye), or a case 0.8 deeper (over the limit of 43). Recommendation: 7.2 mm. To decide when a lit panel has been looked at with 5, 7 and 10 mm. The diffuser (170 x 90) is as large as the inside of the walls: with 0.3 mm of clearance the wall round it is 2.7 mm | A look at a lit panel, then the owner | ENC-SIZE-4, ENC-MOUNT-5, ENC-LIGHT-1 |
| ENC-Q-11 | **Antenna.** Espressif asks for 15 mm of free space, the case leaves 1.5 mm to the top wall and the panel is 13 mm away. **Answered by calculation, Dec 30, 2026:** this is enough, and more height gains 0.7 dB at most. To be confirmed on the prototype | [M12](prototype-test-plan.md#m12-wi-fi-signal-bare-board-against-closed-clock) | ENC-RADIO-2 |
| ENC-Q-12 | **USB plug.** The supply and its cable are not chosen, so the size of its plug is not known. The opening of 15 x 8.4 takes a plug of up to 13.0 x 7.8 with the first seat, 13.4 x 7.8 with the seat of 0.3 mm, each with 0.3 mm of clearance (calculated). The assumed plug is 12.85 x 7.0. A larger plug needs a larger opening: ENC-OPEN-1 | M1, then calipers | ENC-OPEN-1 |
| ENC-Q-13 | No fire rating of the plastic and no market for approval tests is decided | Owner, before production | ENC-HEAT-7, ENC-SAFE-3 |
| ENC-Q-14 | **Play of the panel in its seat.** 0.5 mm each side is more than some parts can take: the USER button travels 0.2 mm, and the seal has 1 mm of rim. The button gets a soft tip and the USB cable its own clip. The seal needs the tighter seat of ENC-MAKE-4 | Panel measurement, then the first print | ENC-OPEN-1, -2, -5, ENC-LIGHT-2, ENC-MAKE-4 |
| ENC-Q-15 | **Front frame.** In the trial case it is glued to the body and closes over the nuts of the case screws, so a worn nut or a scratched diffuser cannot be replaced. May it come off again? Recommendation: yes | Owner | ENC-MAKE-3, ENC-MOUNT-5 |

### Options for the height (ENC-Q-1)

Calculated, Dec 30, 2026, on a simple printed case. J2's plug has 4.1 mm below it at 96 mm; the cable needs 8.3 (wires of 1.7 mm, inner bend of twice that). With an inner bend of three times it needs 10.0. The board, and the plug with it, can move 0.7 mm down with the first seat, 0.5 with the seat of 0.3 mm.

| Outside height | Cable | What it costs |
|---|---|---|
| 96 mm, flat bottom | **Does not fit.** Even bent as sharply as its own thickness it needs 5.1 | - |
| 101 mm | Fits with 0.8 mm to spare, 0.1 when the board sits lowest (0.3 with the tighter seat). Each mm more of height adds 1. Not with the wider bend | Breaks the limit of 96. 15 g more plastic. Black border below the picture 13 instead of 8 mm |
| 96 mm with a pocket for the cable between the feet | **Pocket 4.5 mm deep outside, floor 2 mm:** fits with 1.3 mm to spare, 0.6 when the board sits lowest. With 3.5 mm and a floor of 3 it does not fit (7.6 mm of room). The wider bend needs 5.5 mm and a floor of 1.5: 0.4 to spare | Ends 1.5 mm above the shelf, with feet of 6 mm, so the clock is no higher on the shelf. It shows when the clock hangs |

All three count with the cable on the side with the parts: a bundle of 2 x 2 wires, 3.1 to 6.5 mm above the board, bent beside the plug of J2 to its right, with 12.4 mm to the back wall. So the pocket fits as the table says.

### Light at the sensors (ENC-Q-4 and ENC-Q-6)

![Section through the light shaft](light-shaft.svg)

Calculated, Dec 30, 2026, not measured: a ray model with an assumed room (4 x 4 m, four kinds of lamp) and assumed paint (85 % reflected).

| U8 reads, in % of the light at the front: lowest / middle / highest | Flat on a wall | On a shelf |
|---|---|---|
| Shaft, good matte white | 7 / 14 / 24 | 9 / 23 / 87 |
| Shaft, poor paint (70 % reflected) | 4 / 9 / 16 | 5 / 15 / 55 |
| An opening in the back only | 0 | 4 / 24 / 50 |

Flat, good paint: 18 to 24 % on a white wall, 12 to 17 % on a grey one, 7 to 11 % on a dark one.

| Light at the front, lx | 0.1 | 1 | 10 | 100 |
|---|---|---|---|---|
| U8, counts at gain 2 and 400 ms, flat on a wall | 2 | 17 (8 to 29) | 170 | 1,700 |
| the same, on a shelf | 3 | 27 | 270 | 2,700 |

- U8's own offset is 1 to 2 counts. So it can tell 1, 10 and 100 lx apart in both places.
- **The place changes the reading** by about a factor of 2 each way: the wall, the lamp, a shelf above. The firmware needs a brightness setting for each place.
- The clock's own white picture at 1.5 A (250 cd/m² assumed) reads like 0.8 lx at the front on a wall, and 1.7 in a bookcase.
- The shaft touches no part in the trial case, not even 0.5 mm off to a side, at 96 and at 101 mm. Its wall ends 5.8 mm beside the antenna, and it is plastic only.

## Change log

| Date | Board | What changed |
|---|---|---|
| Dec 31, 2026 | v0.1.0-alpha.13 | The trial case was built again with the changes of today: it closes at 101 mm and at 96 mm with the pocket (calculated). ENC-RADIO-4, ENC-HEAT-1 and -3: no slot from x 30 to the light shaft (was x 31, which left 12.8 mm to the antenna, not 13), and the rib on the top wall stands on a rib of the seat. ENC-OPEN-2: slope on the plunger. ENC-MAKE-4: measure a long print first. New: ENC-Q-15 (front frame) |
| Dec 31, 2026 | v0.1.0-alpha.13 | Every number was calculated a second time. ENC-OPEN-1 and ENC-Q-12: USB opening 15 x 8.4 (was 14.5 x 8.2), for a plug of up to 13.0 x 7.8 with clearance; 13.1 was where plug and wall touch. ENC-Q-1: pocket 4.5 mm deep with a floor of 2 (was 3.5, no floor given), spare room with the play of the board; ENC-SIZE-5 and -6 fit to it. ENC-HEAT-4: 10 cm² only between the slots, so it agrees with ENC-HEAT-1. ENC-HEAT-6: on a wall at 35 °C, 2.1 A is too much for J1. Heights: D3 and D4 1.1 (were 1), J2 without its plug 8.5 |
| Dec 31, 2026 | v0.1.0-alpha.13 | Static discharge at every opening was calculated. ENC-RADIO-4 is a must now: no slot from x 31 to the light shaft (was x 40 to 58), and two ribs beside the shaft. ENC-HEAT-3: slots at the top 15.5 mm long (were 14), 9.2 cm² (was 9.4). ENC-OPEN-3 to -5: holes 2.6 mm and tubes 2.6 / 4.6 (were 2.0 and 2.0 / 4) for a toothpick, no wire; 1.0 mm between tube and shaft (was 1.3). ENC-MAKE-3 is a must now: case screws of polyamide. ENC-SAFE-3: tape on TP2. Changed to fit: ENC-HEAT-1, ENC-OPEN-6, ENC-SAFE-1, -2, -5, ENC-MAKE-2 |
| Dec 31, 2026 | v0.1.0-alpha.13 | The board can move 0.7 mm with the first seat (calculated). ENC-OPEN-1 and ENC-Q-12: the USB opening takes a plug of up to 13.1 x 7.6 (was 13.5 x 7.6, only the play of the panel). ENC-MOUNT-6: nothing is left between J1 and the side wall on the way in; tighter seat, or a groove. The opening stays 14.5 x 8.2 |
| Dec 30, 2026 | v0.1.0-alpha.13 | **Owner:** the screw holes are 3.4 mm (were 3.2) and the stud hole H5 is 5.2 (was 5.0). The board can move 0.2 mm more than the panel (was 0.1), 0.7 in all with the first seat. Changed: ENC-OPEN-5 (the tube ends 1.0 mm above the button, was 1.5), ENC-LIGHT-4 and ENC-MAKE-4 (only the text) |
| Dec 30, 2026 | v0.1.0-alpha.13 | ENC-LIGHT-4: the shade round U8 is 0.3 mm wider on each side, x 67.7 to 76.2 (was 68.0 to 75.9). It left 0.55 mm beside U8, less than the board can move |
| Dec 30, 2026 | v0.1.0-alpha.13 | The trial case was built again round this board, at both heights. New: ENC-MOUNT-12 (a tap reaches U9). Changed: ENC-OPEN-2 (soft tip, no fixed stop), ENC-CABLE-2 (the bend reaches x 52, was 50), ENC-HEAT-3 (row 159 mm, was 157), ENC-MAKE-4 (seat 0.3 mm after measuring), ENC-CABLE-4 (a clip holds the USB cable). Eleven checks are new or exact now. No level changed |
| Dec 30, 2026 | v0.1.0-alpha.13 | The buzzer BZ1 (3 mm high) and the motion sensor U9 (0.7 mm) are on the board. New: ENC-OPEN-9, the way out for the sound. No other number changes |
| Dec 30, 2026 | v0.1.0-alpha.13 | **Owner:** the clock also hangs flat on a wall (ENC-Q-4 closed), and the light sensor looks out of the top edge through a white shaft, not out of the back. The analog sensor U6 goes and U8 stays: the better sensor, and no risk at the start of the chip (ENC-Q-6 closed; its tables are gone). New: ENC-MOUNT-11, ENC-CABLE-7, ENC-RADIO-6, ENC-USE-7 and -8. Now a must: ENC-LIGHT-5 and -6, ENC-HEAT-6, ENC-USE-1 and -4. Slots at the top 9 cm² (was 10) |
| Dec 30, 2026 | v0.1.0-alpha.13 | ENC-Q-6: the owner decided the resistors of U6 (47 kohm, R20 empty; one board tries 470 and 10 kohm). The funnel stays open |
| Dec 30, 2026 | v0.1.0-alpha.13 | ENC-CABLE-1: the power cable runs over the side with the parts. "Behind the board" could be read as between board and panel, where it does not fit. The pocket of ENC-Q-1 was calculated that way already: no number changes |
| Dec 30, 2026 | v0.1.0-alpha.13 | A trial case and the light window were calculated. New: ENC-MOUNT-10 (spacers), ENC-Q-14 (play of the panel), options for ENC-Q-1, -4 and -6. Changed numbers: USB opening 14.5 x 8.2 (was 13.5 x 7.6), row of slots 157 mm (was 130), tipping at 18 to 19 degrees (was 23). Requirements that cannot be met together now point to their open line |
| Dec 30, 2026 | v0.1.0-alpha.13 | Radio: calculated costs of metal and paint. New ENC-RADIO-5 (paint, filament, foil, before in ENC-RADIO-1). ENC-RADIO-2 and ENC-Q-11: 1.5 mm above the antenna is enough. ENC-Q-8: M5 has the ring now |
| Dec 30, 2026 | v0.1.0-alpha.13 | First version |

Dropped IDs stay in this list with their date, so that nobody uses them again: none yet.
