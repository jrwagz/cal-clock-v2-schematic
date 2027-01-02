# Requirements for the clock case

A calendar clock that stands on a shelf and also hangs flat on a wall. Inside, from front to back: a black diffuser, a 64 x 32 LED panel (P2.5, 160 x 80 mm), and our board, plugged onto the panel's back. A short cable powers the panel from the board. USB-C feeds everything: 5 V, up to 3 A.

**State: draft, and nothing is measured yet,** neither a panel nor a board. Panel positions come from a photo and can be 1 mm off. **Do not print a final case before the panel is measured.**

## The case on one page

- **What holds what:** the case holds the panel. The board hangs on the panel, and the case never pushes on it ([section 2](#2-mounting-assembly-and-service)).
- **Assembly:** board onto panel, then both into the case from behind. The back closes with polyamide screws and comes off for service. The front frame comes off too, to change the diffuser or a nut.
- **Air:** slots in the bottom **and** the top edge, behind the panel ([section 5](#5-heat-and-material)).
- **Plastic:** ASA, matte black inside, no light through the walls. Only the light shaft is white inside ([section 6](#6-light)).
- **Shelf and wall:** feet with rubber ([ENC-HEAT-5](#5-heat-and-material)), two keyholes in a flat back ([section 9](#9-use)).
- **Still [open](#open):** the height (as it is, the power cable fits only with a pocket below: ENC-Q-1), the lip in front of the diffuser (ENC-Q-10), and the play of the panel (ENC-Q-14).

![Front to back stack, and the board seen from behind](enclosure.svg)

**Coordinates:** seen from behind, in mm. Zero is the top left corner of the panel, x to the right, y down. z is the height above the board, towards the back wall. **Left in this document is the right side seen from the front.**

### Main dimensions

The outside is decided by the owner, the rest is assumed. A test compares these values with the [constraints](placement-constraints.yaml) (key).

| Value | mm | Key |
|---|---|---|
| Case outside, width x height x depth | 176, 96, 43 | `inside-case.outer_size_mm` |
| Inside of the case walls: left, top, right, bottom | -5, -5, 165, 85 | `inside-case.inner_box` |
| Side wall | 3 | `inside-case.wall_mm` |
| Diffuser | 170, 90 | `inside-case.diffuser_mm` |
| Depth 1: front layer (diffuser or front wall) | 3 | `part-height.front_wall_mm` |
| Depth 2: diffuser to panel | 8 | `part-height.diffuser_space_mm` |
| Depth 3: panel with its frame | 14.5 | `part-height.panel_mm` |
| Depth 4: panel frame to board | 0.5 | `part-height.board_to_frame_mm` |
| Depth 5: board | 1.6 | `part-height.board_mm` |
| Depth 6: highest part, with its plug | 11.4 | `part-height.max_height_mm` |
| Depth 7: free space behind it | 1 | `part-height.clearance_mm` |
| Depth 8: back wall | 3 | `part-height.back_wall_mm` |

### Openings

x and y are the place of the part on the board, z its height.

| Part | x | y | z | Opening | Wall | Place and free size | Rule |
|---|---:|---:|---:|---|---|---|---|
| J1 | -0.6 | 62.74 | 3.26 | USB-C | Left | Centre at y of J1, z 1.6. At least 15 x 8.4 mm, long side along y | ENC-OPEN-1 |
| SW1 | -2.0 | 19.0 | 3.3 | USER button | Left | Plunger or tongue with a soft tip, at y of SW1, z 1.7 | ENC-OPEN-2 |
| SW2 | 73.3 | 12.2 | 1.5 | BOOT button | Back | Hole of 2.6 mm at x, y of SW2, with a guide tube | ENC-OPEN-3, -5 |
| SW3 | 5.6 | 8.9 | 1.5 | RESET button | Back | The same at SW3 | ENC-OPEN-4, -5 |
| U8 | 71.95 | 7.6 | 2.35 | Light sensor | Top | [White shaft](#light-shaft) with a clear cover. The sensor's light spot is at (71.95, 6.1) | ENC-OPEN-6, ENC-LIGHT-5 |
| BZ1 | 50.3 | 65.0 | 3 | Buzzer | Bottom | At least 60 mm² between x 50 and 62; air slots can do this | ENC-OPEN-9 |
| | | | | Air, in | Bottom | 10 cm², not where the power cable bends | ENC-HEAT-1, -3, ENC-CABLE-2 |
| | | | | Air, out | Top | At least 9 cm². **No slot from x 30 to the light shaft** | ENC-HEAT-1, -3, ENC-RADIO-4 |
| | | | | Two keyholes | Back | Centres of the pockets (12, 22) and (148, 22) | ENC-USE-4 |

### Never

| Never | Because | Rule |
|---|---|---|
| Push on the board with a wall, rib or post | It hangs on the panel only | ENC-MOUNT-1 |
| Lead the power cable between board and panel | It does not fit | ENC-CABLE-1 |
| Use metal in the case: screws, inserts, magnets. If there is no other way, stop and ask | Radio, sparks | ENC-RADIO-1, ENC-MAKE-3, ENC-SAFE-5 |
| Use foil, or metallic or carbon-filled paint or filament | Radio, heat | ENC-RADIO-5, ENC-HEAT-8 |
| Put slots at one end only, or only in the back | The clock gets too hot | ENC-HEAT-1, -2 |
| Put a slot in the top edge near the antenna | A spark can reach it | ENC-RADIO-4 |
| Put an insect net on the slots (a should) | It stops the air | ENC-USE-6 |
| Use PLA, or PETG where it touches the panel | They get soft | ENC-HEAT-7 |
| Let anything stand out of the back | The clock hangs flat | ENC-MOUNT-11 |
| Give the light sensor a window in the back | On a wall it would see nothing | ENC-OPEN-6 |
| Glue the front frame, or the visible area of the diffuser | The frame comes off; the sheet is held at its rim | ENC-MOUNT-5 |
| Put a wire into a service hole of the closed clock | It leads a spark into the chip | ENC-OPEN-3 |
| Hang the clock on adhesive strips | The back gets too warm for them | ENC-USE-8 |
| Start from somebody else's model | Licence | ENC-MAKE-5 |

## How to read the rest

- **Firm:** **must**, should, or open (the number can still change).
- **Sure:** measured, datasheet, calculated, photo (+/-1 mm), assumed, or owner (decided by the project owner). "Calculated" is [a model](enclosure-models.md) that no measurement has confirmed. Then the source; names like `inside-case` are [placement constraints](placement-constraints.yaml).
- **M1 to M14** are tests in the [test plan](prototype-test-plan.md), **ESS** numbers are in the [checklist](review-checklist.yaml). The **CAD trial** is our own model of a case, not printed.
- Every ID is used once and never again.
- **Board:** the newest on `main` ([VERSION](../VERSION)); last read in full against v0.1.0-alpha.13 on Dec 30, 2026.
- **Locked:** when the order files of the first five boards go out, the board and this document stop changing. After that a change needs a new case version and a line in the [change log](#change-log).

## Positions on the board

x and y are the origins of the footprints; a test compares them with the board file. **From KiCad:** subtract 40 from x and from y. **From the 3D model,** `renders/calclock.step`: same corner, but y points up and z starts at the underside of the board, so change the sign of y and subtract 1.6 from z.

| Part | x | y | z | What it is |
|---|---:|---:|---:|---|
| H1 | 16.6 | 6.7 | 0 | M3 screw |
| H2 | 16.6 | 73.3 | 0 | M3 screw |
| H3 | 67.1 | 73.3 | 0 | M3 screw |
| H4 | 92.4 | 6.7 | 0 | M3 screw |
| H5 | 6.7 | 55.5 | 0 | Hole for a stud of the panel, no screw |
| U9 | 62.0 | 6.07 | 0.7 | Motion sensor, must feel a tap on the case (ENC-MOUNT-12) |
| D2 | 31.95 | 52.2 | 1.6 | RGB LED, shines back |
| D3 | 5.85 | 73.4 | 1.1 | Red LED, always on |
| D4 | 61.2 | 73.3 | 1.1 | Red LED, always on, dimmer |
| U3 | 49.0 | 9.3 | 3.1 | Radio module, x 40 to 58, y -3.5 to 22. Its antenna: y -3.5 to 2.5 |
| J2 | 28.35 | 60.4 | 10.5 | Power to the panel, 8.5 high without its plug. With it: x 26.4 to 42.2, y 67.6 to 80.9 (drawing, from JST's plug). The plug of the cable C49384153 is 16.44 wide by its own drawing: x 26.07 to 42.51 |
| C2 | 22.2 | 53.2 | 7.7 | Capacitor. Only J2 is higher, also without its plug |
| J5 | 83.6 | 10.3 | 6.3 | STEMMA QT socket, height with its plug |
| J6 | 62.13 | 22.7 | 0 | Header, not fitted: 2 x 8 holes, x 62.1 to 79.9 |

The parts with an opening are in [Openings](#openings). Also of them:

- **J1:** its face is at x -4.3.
- **SW1:** pressed towards +x, its tip at x -4.09.
- **BZ1:** the sound port is in its lower side, at (50.3, 69.25), about 1.6 above the board (assumed), and looks down.

More shapes, compared by the same test (`board` is the board file):

| Value | mm | Key |
|---|---|---|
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

### Light shaft

All sizes are inside, seen from behind.

| Value | mm | Key |
|---|---|---|
| Centre: x, y | 72, 0.45 | `sensor-window.today` |
| Width, height (x 65.0 to 79.0, y -8 to 8.9) | 14, 16.9 | `sensor-window.size_mm` |
| From z, to z | 3.2, 13.9 | `sensor-window.z_mm` |
| Opening in the top edge: x, z | 14, 10.7 | `sensor-window.opening_mm` |
| Clear cover of this opening, thickness | 1.5 | `sensor-window.cover_mm` |
| Opaque shade round U8: left, top, right, bottom | 67.7, 3.6, 76.2, 8.9 | `sensor-window.shade_box` |

## 1. Size and stack

| ID | Requirement | Firm | Sure; source | Check on the printed case |
|---|---|---|---|---|
| ENC-SIZE-1 | Outside at most the size in [Main dimensions](#main-dimensions). The holder for the USB cable does not count: it may stand out 40 mm (ENC-CABLE-4). Height in dispute: ENC-Q-1 | **must** | owner, holder Jan 1, 2027; `inside-case` | Calipers |
| ENC-SIZE-2 | Board and radio module fit inside the walls | **must** | owner; `inside-case` | Board on panel slides in without force |
| ENC-SIZE-3 | 12.4 mm free from the board to the inner face of the back wall | **must** | assumed; `part-height` | Depth gauge; J2 with its plug does not touch the back |
| ENC-SIZE-4 | The eight depths of [Main dimensions](#main-dimensions) add up to the outside depth. Today's parts need 42.1 mm. The front layer is too thin for sheet and lip: ENC-Q-10 | **must** | assumed; `part-height`, [layout notes](../layout-notes.md#outline) | Sum of the measured layers |
| ENC-SIZE-5 | About 5 mm more room below J2 than the 4.1 mm of today: about 9 mm from its plug to the bottom wall. Calculated need: 9.0 (ENC-Q-1) | open | owner, Dec 25, 2026; `j2-plug-room` | Cable bends down and back without pulling the crimps |
| ENC-SIZE-6 | Walls as in [Main dimensions](#main-dimensions). Thinner only at the slots (2.5 mm), at the front rim round the diffuser (2.7) and at the floor of a cable pocket (2; ENC-Q-1). Large flat walls are ribbed, or stiff enough not to press on parts or buttons | should | assumed, thinner places owner, Dec 31, 2026; ESS-72, ESS-73 | Press the middle of the back by hand: no contact |

## 2. Mounting, assembly and service

| ID | Requirement | Firm | Sure; source | Check on the printed case |
|---|---|---|---|---|
| ENC-MOUNT-1 | The case holds the **panel**. The board hangs on the panel by its connector J4 and four M3 screws, H1 to H4. The case never pushes on it | **must** | photo; `screw-holes` | Shake test: nothing moves; no wall or rib touches the board |
| ENC-MOUNT-2 | Heads of these screws at most 5.7 mm wide, no metal washer | **must** | datasheet; [Panel fit](../panel-verification.md#panel-fit) | Calipers |
| ENC-MOUNT-3 | H1 to H4 use four of the panel's M3 inserts. The case uses others (ENC-Q-3), or clamps the panel at its frame | **must** | photo; [Panel fit](../panel-verification.md#panel-fit) | No case screw meets a board screw |
| ENC-MOUNT-4 | The panel's plastic stud at H5 stays free: about 3 mm high, 2.5 to 3.4 thick. There may be a second one on the opposite side | **must** | photo; `stud-hole` | Panel lies flat in its seat |
| ENC-MOUNT-5 | The diffuser covers the whole panel and is held at its rim, without glue on the visible area. **The front frame that holds it comes off again,** so that a scratched diffuser can be replaced. How the frame is held is free: no metal (ENC-SAFE-5), no light through the gap | **must** | assumed, frame owner, Dec 31, 2026; [product page](https://www.adafruit.com/product/4594) | No light at the rim or the frame; no rattle; take the frame off and change the diffuser |
| ENC-MOUNT-6 | Board onto the panel first (J4, screws, power cable), then both into the case from behind. J1 is 0.7 mm from the side wall, SW1 0.9. The tight seat (ENC-MAKE-4) leaves 0.2: make it as soon as the panel is measured. With the loose seat J1 can rub along the wall on its way in, so the case needs a groove inside the wall, 0.5 deep and 11 wide, centred on J1, from the back rim to the opening. At 96 mm height the cable of J2 is in the way: ENC-Q-1 | **must** | calculated; [Positions](#positions-on-the-board) | Assemble and take apart three times |
| ENC-MOUNT-7 | The back opens with screws, without breaking or prying anything. Service needs it open for all test pads | **must** | owner for the pads, screws assumed; [Bring-up](../panel-verification.md#bring-up) | Open and close ten times |
| ENC-MOUNT-8 | Snap fits, plungers and flexible parts stay below the strain that the plastic takes again and again | **must** | assumed; ESS-77 | 100 presses, 20 openings |
| ENC-MOUNT-9 | Before printing, put the board's STEP model and the panel into the CAD model: nothing overlaps. In a flat case of 96 mm the cable of J2 does: ENC-Q-1 | **must** | assumed; ESS-75, ESS-76 | In CAD |
| ENC-MOUNT-10 | Four spacers, not metal, between panel frame and board, one at each screw H1 to H4; nothing else holds this gap. 0.5 mm thick until the panel is measured (ENC-Q-7). In no parts list yet | **must** | calculated; [Panel fit](../panel-verification.md#panel-fit) | Feeler gauge at all four screws; J4 fully seated |
| ENC-MOUNT-11 | Nothing stands out of the back. The case screws are countersunk (in the CAD trial their heads stood out 1.7 mm) | **must** | calculated; ENC-USE-1 | A straight ruler across the back |
| ENC-MOUNT-12 | A tap on the case reaches the motion sensor U9: hard posts of the back press on the panel, foam is only in front of it, and nothing rattles | should | assumed; [Placement](../layout-notes.md#placement) | [M14](prototype-test-plan.md#m14-the-motion-sensor): at least 18 of 20 taps on the top, the sides and the back, standing and hanging |

## 3. Openings

Places and sizes are in the table [Openings](#openings).

| ID | Requirement | Firm | Sure; source | Check on the printed case |
|---|---|---|---|---|
| ENC-OPEN-1 | USB-C: the socket's face is 3.7 mm behind the outside of the wall, so the **body of the plug** goes through the whole wall. The opening takes a plug of up to 13.0 x 7.8 with clearance and play (ENC-MAKE-4). For a larger plug: plug + 2.0 along y, plug + 0.6 across. It stops every coin (ENC-SAFE-1), and a spark meets the socket's grounded metal first | **must** | calculated, position from the board; [assumed plug](enclosure-models.md#sparks-screws-and-plug); [Case fit](../panel-verification.md#case-fit) | The bundled cable clicks in fully, and so does one thicker cable |
| ENC-OPEN-2 | USER button: plunger or flexible tongue **with a soft tip**, free play at rest. Switch travel 0.2 mm. No fixed stop, because the panel can move (ENC-Q-14): the soft tip gives way at a hard push. Its back side slopes at 45 degrees, because with the loose seat the board pushes it 0.35 mm outwards on the way in | **must** | datasheet; [Placement](../layout-notes.md#placement) | Click felt with the panel pushed to either side; not pressed at rest; the button still works after ten hard pushes |
| ENC-OPEN-3 | BOOT: hole for a round wooden toothpick (2.0 to 2.2 mm), its point cut off. **No wire on the closed clock.** Touch the metal of the USB socket first | **must** | calculated; [Service holes](../layout-notes.md#consequence-of-the-orientation) | The blunt toothpick clicks the button at the first try |
| ENC-OPEN-4 | RESET: the same | **must** | datasheet; as ENC-OPEN-3 | as ENC-OPEN-3 |
| ENC-OPEN-5 | Behind each of these holes a guide tube, inside as wide as the hole, outside 4.6 mm. It ends 1.0 mm above the button (1.5 is enough with the tight seat), whose top is 10.9 mm from the inner face of the back | **must** | calculated; as ENC-OPEN-3 | Tube touches no part and no cable |
| ENC-OPEN-6 | The light sensor U8 looks out of the **top edge**, not the back. Only 1.0 mm is left between its shaft (ENC-LIGHT-5) and the tube of BOOT: make this wall one piece with the tube | **must** | owner, Dec 30, 2026, numbers calculated; `sensor-window` | Look down the opening: white inside, and nothing in the way |
| ENC-OPEN-7 | Air slots: section 5. None in front of the panel's light space | **must** | calculated; ENC-HEAT-1 | Dark room, white picture: no light from the slots |
| ENC-OPEN-9 | The sound of BZ1 leaves through the **bottom edge**. The first two air slots beside the cable give 75 mm², if the first one starts at x 55 at the latest: count from the cable, not from the end of the row. No rib, foam, cable or LED cap between them and the sound port | **must** | assumed; [Placement](../layout-notes.md#placement) | [M13](prototype-test-plan.md#m13-the-buzzer): at 1 m the closed clock is at most 6 dB (assumed) quieter than the open board, on a shelf and on a wall |
| ENC-OPEN-8 | **No** opening for J5, J6 and the test pads: they are reached with the back off | **must** | owner for ESD, rest assumed; [Bring-up](../panel-verification.md#bring-up) | Close the case: only USB, USER and the two service holes can be reached |

## 4. Cables

| ID | Requirement | Firm | Sure; source | Check on the printed case |
|---|---|---|---|---|
| ENC-CABLE-1 | The power cable (200 mm, 4 wires of 1.7 mm) leaves J2 downwards, turns up **over the side with the parts**, between board and back wall, and ends at the panel's connector in the board's window. Lead it beside the plug of J2, not over it: only 1.9 mm are free there. Give the bend and the spare length a place. A flat case of 96 mm has no room for the bend: ENC-Q-1 | **must** | drawing; [Case fit](../panel-verification.md#case-fit) | No pull on the crimps with the back closed |
| ENC-CABLE-2 | A clip or a rib keeps it clear of the bottom slots, the light shaft, both guide tubes and the antenna. No slots where it bends, x 26 to 52; with a pocket x 25 to 53.5, its walls included. At 96 mm: ENC-Q-1 | **must** | calculated; ENC-HEAT-4 | Look with the back off, then shake and look again |
| ENC-CABLE-3 | Supply and return wires stay side by side: less radio noise | should | calculated; model of the cable loop | Look |
| ENC-CABLE-4 | A pull or push on the USB cable, standing or hanging, goes into the case, not only into the solder joints of J1. The opening does not guide the plug. **A holder at the USB side may do this:** it may stand out 40 mm from the side wall, beside the plug, and has a place for a cable tie behind the plug, in line with the straight cable. It leaves the USER button free and does not stand out of the back. Free room with it: ENC-USE-5 | **must** | owner, Dec 31, 2026, holder Jan 1, 2027; ESS-80 | Empty case, front frame off, back on, plug tied in. Pull the cable with 10 N (luggage scale) in every direction: the tip of the plug moves at most 0.1 mm (calipers). [What this proves](enclosure-models.md#sparks-screws-and-plug) |
| ENC-CABLE-5 | No sharp edge touches a wire | **must** | assumed | Finger along every edge near a cable; after the shake test no mark on a wire |
| ENC-CABLE-6 | The STEMMA QT cable of a prototype leaves J5 to the right or down, taped. About 5 mm are left for its bend | **must** | datasheet; [Placement](../layout-notes.md#placement) | Not against the light shaft, whose wall is 1.6 mm from the plug, and not in front of BOOT |
| ENC-CABLE-7 | A clip on the case, or the holder of ENC-CABLE-4, takes the pull of the USB cable. Reason: 10 N out of the board's plane bends the board beside C1, before the fuse, to about twice our limit; at most about 1 N may reach the socket (calculated). **The cable goes back in a loop and is tied to the left foot:** a pull lifts the clock off its screws at about 18 N, from the holder straight down at 5 (weight estimated). A tooth in a keyhole holds only its own screw. To take the clock off, lift it straight up with both hands, over the click of each tooth | **must** | calculated; ENC-USE-4 | Hang it, pull the cable down with 10 N: it stays on both screws. Take it off and hang it up 20 times, then pull again |

## 5. Heat and material

The panel makes most of the heat, about 9 of 11 W at the highest current. All temperatures are [calculated](enclosure-models.md#temperatures).

| ID | Requirement | Firm | Sure; source | Check on the printed case |
|---|---|---|---|---|
| ENC-HEAT-1 | Slots with the free area in [Openings](#openings), at the bottom **and** at the top, in the edge walls behind the panel. **Slots in the back do not count:** the clock hangs flat. Under 5 cm² is too little, over 10 gains 2 °C | **must** | calculated, +/-15 °C; [model](enclosure-models.md#temperatures) | M5: heaters in the empty box |
| ENC-HEAT-2 | Never slots at one end only, and never only in the back | **must** | calculated; [model](enclosure-models.md#temperatures) | Cover one row: the board plate gets clearly warmer |
| ENC-HEAT-3 | Slots 2.5 mm wide, 15 mm long at the bottom (z -3.6 to 11.4) and 15.5 at the top (z -4.1 to 11.4), ribs 2 mm, wall about 2.5 mm there. Row about **159 mm** long, feet at most 7 mm wide: 24 slots at the top give 9.2 cm², the bottom at least 10.8, so that slots printed a little too narrow still give the 10 cm². Each part of the row starts beside its obstacle, cable or shaft; only the part left of the antenna starts at the end, x 0.5: 7 slots, the last one ends at x 30 | should | calculated, bottom owner, Jan 1, 2027; [other slots](enclosure-models.md#air-slots) | Count and measure: no slot printed under 2.45 mm wide |
| ENC-HEAT-4 | Between the two rows of slots the way of the air, behind and beside the board, is nowhere narrower than 10 cm². Inside the edge walls only: for the slots ENC-HEAT-1 counts, 9 at the top, 10 at the bottom | **must** | calculated | In CAD: the free area at every height (17 cm² in the CAD trial) |
| ENC-HEAT-5 | Feet at least 4 mm high, better 6 | **must** | calculated; [model](enclosure-models.md#temperatures) | Calipers on the shelf |
| ENC-HEAT-6 | Flat on a wall is allowed, with the slots of ENC-HEAT-1: **in a room of 35 °C the firmware's limit of 2.1 A is too much there** ([how much is allowed](enclosure-models.md#temperatures)). The [proposed firmware rule](heat-tool.md#a-rule-for-the-firmware) covers this | **must** | calculated; [model](enclosure-models.md#temperatures) | M4 once more with the clock flat on a board: back wall, J1, panel |
| ENC-HEAT-7 | **Plastic: ASA** or one that is as firm when warm. PETG only where nothing touches the panel. No PLA. They soften under load at 93, 68 and 55 °C; creep starts lower | **must** | datasheet for [ASA](https://storage.googleapis.com/prusa3d-content-prod-14e8-wordpress-prusament-prod/2024/05/bc8551ef-tds_prusament-asa_2024_en.pdf) and [PETG](https://storage.googleapis.com/prusa3d-content-prod-14e8-wordpress-prusament-prod/2023/10/9f8d2165-tds_prusament-petg_n_en.pdf); ESS-71 | Name on the spool; no change of shape after M4 |
| ENC-HEAT-8 | No foil and no metal paint inside. Foil on the back wall would make the air behind the board 8 °C hotter | **must** | calculated | Look |

## 6. Light

| ID | Requirement | Firm | Sure; source | Check on the printed case |
|---|---|---|---|---|
| ENC-LIGHT-1 | Distance from the panel's LEDs to the diffuser as in [Main dimensions](#main-dimensions), parallel within 0.5 mm. The final distance is chosen by eye. A lip in front of the sheet leaves less: ENC-Q-10 | open | assumed; [Case fit](../panel-verification.md#case-fit) | Look at a lit panel at 5, 7 and 10 mm |
| ENC-LIGHT-2 | A black seal (rib or foam) all round between panel and case keeps the panel's light out of the space behind and the slots. It overlaps the panel's rim by 1 mm at most: the first LEDs are 1.25 mm from the edge (from the pitch). With the play of the seat 0 to 1 mm are left: ENC-Q-14 | **must** | calculated | Dark room, white picture: nothing at the slots |
| ENC-LIGHT-3 | Matte black inside, except in the light shaft. | **must** | [calculated](enclosure-models.md#light-at-the-sensor), rough | as ENC-LIGHT-2 |
| ENC-LIGHT-4 | An opaque [shade](#light-shaft) round U8, from the board to the shaft: the sensor sees only the room, not the panel, D2, D3 or D4. Stiff from z 2 up to the shaft, soft black foam from z 0 to 2 | **must** | owner, [numbers](enclosure-models.md#light-at-the-sensor) calculated; [Consequence of the orientation](../layout-notes.md#consequence-of-the-orientation) | Dark room, opening covered, panel from black to 1.5 A: the reading changes by 1 lx at most |
| ENC-LIGHT-5 | **[White shaft](#light-shaft)** from the shade to the top edge, closed at the back. Black plastic, painted matte white inside. Walls 1.2 mm, 1.5 at the back. The back slopes from (y 8.9, z 3.5) to (y 0, z 13.9) and throws the light down. Fixed clear cover, flush with the top. Shaft and shade are one piece with the back; on the body they would stop the board on its way in. The top wall has a notch for them, open to the back, 0.3 mm wider on each side | **must** | owner, Dec 30, 2026, [numbers](enclosure-models.md#light-at-the-sensor) calculated, room and paint assumed; `sensor-window` | First case, flat on a white and on a dark wall, lux meter at the front: U8 reads **at least 5 %** of it ([how](prototype-test-models.md#m12-wi-fi-signal)) |
| ENC-LIGHT-6 | On every board that has D3 and D4, both get a loose opaque cap. They are always on and would shine through the bottom slots onto a wall | **must** | calculated; [Placement](../layout-notes.md#placement) | Dark room, panel black, on a shelf and on a wall: no red light outside |
| ENC-LIGHT-7 | D2 shines at the back wall, where nobody sees it: no function may depend on it. Whether it gets a window is ENC-Q-5 | open | owner; [Circuit](design-decisions.md#circuit) | None while ENC-Q-5 is open |
| ENC-LIGHT-8 | The walls let no light through: test the plastic at the thickness you print | **must** | assumed | Dark room, white picture |

### Light at the sensors (ENC-Q-4 and ENC-Q-6)

![Section through the light shaft](light-shaft.svg)

How much light the shaft brings: [calculated tables](enclosure-models.md#light-at-the-sensor).

## 7. Radio

The closed clock should send about as well as the bare board: 0.6 dB less in total, 3 dB less to the front ([model](enclosure-models.md#radio)).

| ID | Requirement | Firm | Sure; source | Check on the printed case |
|---|---|---|---|---|
| ENC-RADIO-1 | No screw, insert, magnet or other metal of the case within 15 mm of the antenna ([U3](#positions-on-the-board)). Screws in the wall count too: at the keyholes they are over 30 mm away | **must** | datasheet for the 15 mm, [cost](enclosure-models.md#radio) calculated; `antenna-clear` | Look; then ENC-RADIO-3 |
| ENC-RADIO-2 | 1.5 mm from the antenna to the plastic of the top wall, as today, is enough. 3 mm gains only 0.3 dB | should | calculated; `antenna-clear` | Calipers |
| ENC-RADIO-3 | The signal of the closed clock with the panel lit is compared with the bare board at the same place | **must** | expected values calculated; [M12](prototype-test-plan.md#m12-wi-fi-signal-bare-board-against-closed-clock) | M12: look for a cause if the closed clock is more than 4 dB weaker on average, or more than 8 dB to the front |
| ENC-RADIO-4 | **No slot in the top edge near the antenna** (range in [Openings](#openings)): a spark can reach it. The joint of the shaft's notch is only 10 mm away, so two ribs of 1.2 mm make it 14: on the top wall at x 61.6 to 62.8, down to y -0.6; on the back at x 60.1 to 61.3, y -4.7 to 1.6; both from z -2.1 to the back wall. The first stands on a rib of the seat (x 60 to 66), so that it prints without support | **must** | calculated, [reach](enclosure-models.md#sparks-screws-and-plug) from a study; ENC-SAFE-3 | In CAD, board in the middle of its play: at least 13 mm of way from every opening to the antenna (the play takes up to 0.9). Then the discharge test |
| ENC-RADIO-5 | No metallic or carbon-filled paint, filament or foil anywhere on the case | **must** | [calculated](enclosure-models.md#radio); ENC-HEAT-8 | Data sheet of paint and filament; then ENC-RADIO-3 |
| ENC-RADIO-6 | No rule for the wall behind the clock is needed: at most 2.5 dB lost in total | should | [calculated](enclosure-models.md#radio), +/-1.5 dB | [M12](prototype-test-plan.md#m12-wi-fi-signal-bare-board-against-closed-clock) once more, flat on the wall |

## 8. Electricity and safety

| ID | Requirement | Firm | Sure; source | Check on the printed case |
|---|---|---|---|---|
| ENC-SAFE-1 | Closed case: no finger and no coin reaches the board, the light sensor or the panel's back. The cover of the light shaft is fixed, because a finger fits into the opening. Slots as long as in ENC-HEAT-3 stop every coin (1 euro cent is 16.3 mm wide, a US dime 17.9); in the USB opening it can meet the grounded shell or the bare board edge, but only without plug and power | **must** | calculated; ENC-HEAT-3 | Try a finger and the smallest coin at every opening |
| ENC-SAFE-2 | No shock is possible (5 V or less); a short is the danger. What fits into a service hole meets only its button, a wire too: 0.8 mm thick, it ends at most 1.7 mm off the middle, and the nearest pad is 2.9 away | **must** | calculated; ENC-OPEN-5 | Tilt a wire in the tube, clock unplugged: it cannot reach another part |
| ENC-SAFE-3 | Static discharge: no metal of the case touches the board. J5, J6 and the bare pads have no protection, so they are covered in use; polyimide tape on test pad TP2 (+3V3), 11 mm from the slot at the buzzer. The firmware has to [survive a spark](heat-tool.md#a-rule-for-the-firmware-after-a-spark) | **must** | [calculated](enclosure-models.md#sparks-screws-and-plug); ESS-15, [Prototype tests](../panel-verification.md#prototype-tests) | Discharge test on the case: the places and their order are in Prototype tests |
| ENC-SAFE-4 | Outside at most 60 °C, and 77 °C at a spot that is only touched for a moment, like the back of a clock on a wall when it is taken off | **must** | [UL on IEC 62368-1](https://japan.ul.com/wp-content/uploads/sites/27/2014/06/1_techbrief_touchtemp.pdf), 60 is our choice; [model](enclosure-models.md#temperatures) | Thermocouple on the outside during M4 |
| ENC-SAFE-5 | If any part of the case is metal, stop and ask: the board has no place to earth it | **must** | datasheet; ESS-79 | Parts list of the case: no metal |
| ENC-SAFE-6 | No sharp edges and no loose small parts outside | **must** | assumed | By hand |

## 9. Use

| ID | Requirement | Firm | Sure; source | Check on the printed case |
|---|---|---|---|---|
| ENC-USE-1 | Stands on a shelf **and** hangs flat on a wall, with the same case | **must** | owner, Dec 30, 2026 | Both, for a day each |
| ENC-USE-2 | Does not tip when tilted by 10 degrees in any direction, with the USB cable fitted | should | calculated: tips at 18 to 19 degrees (weights estimated, without the pull of the cable) | Tilt it on a board |
| ENC-USE-3 | Pressing USER or plugging in USB does not push it along the shelf: rubber under the feet | should | assumed | By hand |
| ENC-USE-4 | **Two keyholes** in the back, **both alike**. Wall screws: head 7.5 to 8.0 mm wide, flat below, at most 3.5 thick; shank 3.8 to 4.2. A smaller head can slip out. Every allowed head overlaps the plastic by at least 1 mm on both sides, also pushed aside. **So the printed neck is over 4.2 and at most 4.65 wide;** the clearance of ENC-MAKE-4 does not count for it. The hole for the head is at y 26, the screw rests at y 18. Each pocket has its own floor, not below z 7, so that no screw reaches the board. A paper template comes with it: it sets the clock level, the keyholes leave almost no room for that. Each keyhole carries 2 kg (the panel is 176 g with its cables; board and case are not weighed) | **must** | owner, Jan 1, 2027, for keyholes and screws; places and overlap calculated on the CAD trial, strength not calculated, 2 kg is our choice; [panel page](https://www.adafruit.com/product/5036), ENC-RADIO-1 | Measure both necks. Hang 2 kg on each for a day at 40 °C |
| ENC-USE-5 | USB cable and USER button stay reachable standing and hanging: 65 mm free beside the USB opening, 75 with the holder of ENC-CABLE-4, or a right-angle plug without this holder. BOOT and RESET can be reached only off the wall | **must** | assumed, 65 mm calculated, 75 is the holder and 35 for the bend of the cable | Try both |
| ENC-USE-6 | Dust is accepted. An insect net on the slots is not: it takes most of their effect (J1 67 to 80 °C) | should | calculated; ENC-HEAT-1 | |
| ENC-USE-7 | 100 mm free above the clock, for the light sensor and the air | should | assumed; ENC-LIGHT-5, ENC-HEAT-1 | It stands in the instructions |
| ENC-USE-8 | Hangs on screws, not on adhesive strips: [3M](https://www.3m.com/3M/en_US/p/d/b5005640015/) names 41 °C as the limit, and the back gets hotter | **must** | datasheet, back calculated; ENC-HEAT-6 | It stands in the instructions |

## 10. Production

| ID | Requirement | Firm | Sure; source | Check on the printed case |
|---|---|---|---|---|
| ENC-MAKE-1 | 3D printed in a small series, without support in the slots and holes: gaps of 2.5 mm are bridged, slopes at most 45 degrees, also at the front wall of a cable pocket. Longer bridges, to test first: USB opening (15), floors of the light shaft (14) and of the keyhole pockets (12), a tongue for USER (6) | should | assumed | Print one end with slots first |
| ENC-MAKE-2 | The main forces run along the layers: screws, snaps, hanger, cable pull. The slots want the body printed front down, and then short case screws pull its layers apart. Way out: screws of about 35 mm into nuts at the front end | **must** | assumed; ESS-80 | Break test on a spare part |
| ENC-MAKE-3 | **Case screws and their nuts are polyamide**, M3, not metal and not into bare plastic. Tighten by hand. [Why, and how strong](enclosure-models.md#sparks-screws-and-plug). A worn nut can be replaced: the front frame over it comes off (ENC-MOUNT-5) | **must** | calculated, frame owner, Dec 31, 2026; ENC-RADIO-1 | Open and close ten times; hang test of ENC-USE-4 |
| ENC-MAKE-4 | Printed parts that slide or plug: at least 0.3 mm clearance each side. **Seat of the panel:** loose for the first print, 0.5 mm each side; tight once the panel is measured, at most 0.3 (ENC-Q-14). The board can move 0.2 mm more than the panel, so 0.7 or 0.5. Measure a long print in the plastic of the case before the body: 160 mm, or the back (136 between the keyholes, 96 high). It can [shrink](enclosure-models.md#sparks-screws-and-plug) by more than this play. **Open until somebody prints the case in ASA:** our gauges for the seat are PLA or PETG, so they show the shape, not how much ASA shrinks | should | assumed; [Panel fit](../panel-verification.md#panel-fit) | Test print of the seat |
| ENC-MAKE-5 | **Own design.** [MakerWorld 1593477](https://makerworld.com/models/1593477) is only something to look at: by our notes its licence does not allow changed versions or printed copies to be passed on. The same question comes before any other model is used | **must** | owner, licence not read again; [Open items](design-decisions.md#open-items-layoutmechanical--none-block-the-electrical-schematic) | The CAD file is our own and starts from an empty model |
| ENC-MAKE-6 | Diffuser: bought sheet, black acrylic, 305 x 305 x 2.6 mm, cut by us. A printed one is only an experiment | **must** | owner; [Product](design-decisions.md#product), [sheet](https://www.adafruit.com/product/4594) | Receipt of the sheet; calipers: size of [Main dimensions](#main-dimensions), thickness of the sheet |

## 11. Prototype and production

| ID | Requirement | Firm | Sure; source | Check on the printed case |
|---|---|---|---|---|
| ENC-PROTO-1 | One case fits the prototype and the production board. Outline, holes, J1, J2, SW1 to SW3, U3, U8, U9 and BZ1 stay where they are | should | owner for the pin map, places assumed; [Prototype only](../BOM.md#prototype-only) | Fit both boards |
| ENC-PROTO-2 | Only on prototypes: the current sensor, D3 and D4 with their caps (ENC-LIGHT-6). The caps are loose parts, not walls of the case | should | owner; as ENC-PROTO-1 | |
| ENC-PROTO-3 | U8 stays in production (owner, Dec 30, 2026). J5 is not decided: without it, its room can go | open | owner; as ENC-PROTO-1 | Look at the parts list before the production case |
| ENC-PROTO-4 | J6 is not fitted. No room is kept for a header there | open | owner; [J6](../README.md#expansion-header-j6) | Look at the parts list before the production case |
| ENC-PROTO-5 | The prototype case has slots that can be closed with tape, and room for thin thermocouple wires | should | calculated; [M4 and M5](prototype-test-plan.md#m4-temperatures-at-three-loads) | |

## Open

Contradictions and gaps. The requirement stands as written until the line is closed.

| ID | What is not known or does not fit together | Who or what settles it | Changes |
|---|---|---|---|
| ENC-Q-1 | **Height.** 96 mm is a hard limit, and about 5 mm more below J2 was accepted (both Dec 25, 2026). With 5 mm above the panel for the antenna, both together need about 101 mm. [Three options](enclosure-models.md#options-for-the-height). **Stays open until the panel and the cable are measured** (owner, Dec 30, 2026). To decide then as well: do the feet, and a pocket between them, count in the 96 mm? Recommendation: no, only the box counts, and the pocket never reaches lower than the feet | Panel and cable, then the owner | ENC-SIZE-1, -2, -5, ENC-MOUNT-6, -9, ENC-CABLE-1, -2, the diffuser |
| ENC-Q-2 | **Current.** The firmware may let the panel take 2.1 A. By the [model](enclosure-models.md#temperatures) its back gets too hot long before that. The owner knows it; **2.1 A stays until it is measured**. The panel maker's own limit is not known | M4, M5; panel maker | Section 5 |
| ENC-Q-3 | **Panel.** Not measured: outline, depth, frame, inserts left for the case, second stud, weight, distance of the first LEDs from the edge. The [product page](https://www.adafruit.com/product/5036) now says 14.7 mm deep; then 42.3 of the 43 mm are used. Also unknown: where the frame ends (on the left only strips of 2.5 mm at the top and 2 at the bottom are free to clamp it); the height of its own 5 V plug (16.2 mm above its board assumed); thickness and stiffness of the cable | Measuring a real panel, planned before Jan 8, 2027 | ENC-SIZE-4, sections 2 and 4, ENC-LIGHT-2 |
| ENC-Q-4 | **Wall.** Shelf and wall, sensor at the top edge (owner, Dec 30, 2026) | Closed | ENC-USE-1, ENC-HEAT-6, ENC-OPEN-6, ENC-LIGHT-5 |
| ENC-Q-5 | **D2.** The RGB LED faces the back wall, and its place is open. Does it need a window or a light guide? | Owner, after the prototype | ENC-LIGHT-7 |
| ENC-Q-6 | **Light sensor.** U8 stays, with a white shaft (owner, Dec 30, 2026). Left: the test of ENC-LIGHT-5 | Closed | ENC-OPEN-6, ENC-LIGHT-4, -5 |
| ENC-Q-7 | **Room behind the panel.** The frame looks 11.5 mm deep, J4 gives about 11. A taller J4 moves the board back; only 0.9 mm are left. The spacers get the thickness that J4 and the frame really leave | Panel measurement, choice of J4 | ENC-SIZE-3, -4, ENC-MOUNT-10, every z |
| ENC-Q-8 | **Air between panel and board.** By the photo the panel's frame closes this gap at the top and bottom; the [temperatures](enclosure-models.md#temperatures) count on that | Look at the panel; M5 | Section 5 |
| ENC-Q-9 | **55 °C air** is assumed for F1, J6 and the material in other documents. The [model](enclosure-models.md#temperatures) gives other values | M4 | ENC-HEAT-7, limits of J6 |
| ENC-Q-10 | **Front.** The front layer has 3 mm, but the sheet is 2.6 and a lip in front of it needs about 1.2: together 3.8. Ways out: a case 0.8 deeper (over the limit), or 7.2 mm for the light (recommended). To decide after a look at a lit panel with 5, 7 and 10 mm. The diffuser is as large as the inside of the walls: with 0.3 mm of clearance the wall round it is 2.7 mm | A look at a lit panel, then the owner | ENC-SIZE-4, ENC-MOUNT-5, ENC-LIGHT-1 |
| ENC-Q-11 | **Antenna.** Espressif asks for 15 mm of free space; the top wall is 1.5 mm away, the panel 13. **Answered by calculation:** this is enough, more height gains 0.7 dB at most. To be confirmed | [M12](prototype-test-plan.md#m12-wi-fi-signal-bare-board-against-closed-clock) | ENC-RADIO-2 |
| ENC-Q-12 | **USB plug.** Supply and cable are not chosen, so the size of the plug is not known. With the tight seat the opening takes 13.4 x 7.8 (calculated). A larger plug needs a larger opening | M1, then calipers | ENC-OPEN-1 |
| ENC-Q-13 | No fire rating of the plastic and no market for approval tests is decided. A partial short of a few ohm makes up to about 9 W in one spot, and neither the supply nor F1 ends it (calculated). **To decide before a clock is given away:** a flame-retardant back wall, wires held away from the board, a tested supply that switches off when overloaded. Until then a clock runs only while somebody is at home | Owner, before production | ENC-HEAT-7, ENC-SAFE-3 |
| ENC-Q-14 | **Play of the panel in its seat.** The loose seat is more than the USER button and the seal can take. The button gets a soft tip, the USB cable its own clip; the seal needs the tight seat of ENC-MAKE-4 | Panel measurement, then the first print | ENC-OPEN-1, -2, -5, ENC-LIGHT-2, ENC-MAKE-4 |
| ENC-Q-15 | **Front frame.** It comes off again (owner, Dec 31, 2026) | Closed | ENC-MAKE-3, ENC-MOUNT-5 |
| ENC-Q-16 | **Small contradictions.** All four settled (owner, Dec 31, 2026) | Closed | ENC-LIGHT-1, ENC-SIZE-6, ENC-OPEN-2, ENC-CABLE-4 |

## Change log

Older steps: [log up to Jan 1, 2027](https://github.com/jrwagz/cal-clock-v2-schematic/blob/14eaa006012598b53ee99dbd728a65e94b9f3994/docs/enclosure-requirements.md#change-log), which links to the old values. All for board v0.1.0-alpha.13.

| Date | What changed |
|---|---|
| Jan 1, 2027 | **Clearer, no limit changed:** positions from KiCad and STEP, ENC-HEAT-4, ENC-SAFE-1, ENC-LIGHT-5, neck of ENC-USE-4. New tests: ENC-HEAT-3, ENC-CABLE-4, -7. Cable tied to the foot (ENC-CABLE-7; was a tooth) |
| Jan 1, 2027 | **Owner:** both keyholes alike, and the size of the wall screws (ENC-USE-4; was: one 3 mm wider, heads up to 8 mm). Bottom slots 15 mm long (ENC-HEAT-3; was 14). A holder for the USB cable may stand out 40 mm (ENC-CABLE-4). What follows: ENC-SIZE-1, ENC-OPEN-9, ENC-CABLE-7, ENC-USE-5, ENC-MAKE-1 |
| Dec 31, 2026 | **Owner:** the front frame comes off again (ENC-Q-15 closed: ENC-MOUNT-5, ENC-MAKE-3). ENC-Q-16 closed: ENC-LIGHT-1 tries 7 mm (was 8), ENC-SIZE-6 names the thinner walls, ENC-CABLE-4 is a must (was should). ENC-MAKE-4: how much ASA shrinks stays open |

Dropped IDs stay in this list with their date, so that nobody uses them again: none yet.
