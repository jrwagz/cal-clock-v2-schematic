# Models behind the case requirements

Why the [requirements for the clock case](enclosure-requirements.md) are what they are. To design the case you need only the first part, the options for the height. Nothing here is a requirement. **Everything is calculated** (Dec 30 and 31, 2026) and nothing is measured. J1, U8 and the other names are in its [table of positions](enclosure-requirements.md#positions-on-the-board).

## Options for the height

For ENC-Q-1, still open. Counted on a simple printed case. The cable needs 8.3 mm below the plug of J2 (inner bend of twice the wire), or 10.0 with an inner bend of three times. The play of the board (ENC-MAKE-4) comes on top. All three count with the cable on the side with the parts: a bundle of 2 x 2 wires, 3.1 to 6.5 mm above the board, bent beside the plug of J2 to its right.

| Outside height | Cable | What it costs |
|---|---|---|
| 96 mm, flat bottom | **Does not fit.** Even bent as sharply as its own thickness it needs 5.1 | - |
| 101 mm | Fits with 0.8 mm to spare, 0.1 when the board sits lowest (0.3 with the tight seat). Each mm more of height adds 1. Not with the wide bend | Breaks the limit of 96. 15 g more plastic. Black border below the picture 13 instead of 8 mm |
| 96 mm with a pocket for the cable between the feet | **Pocket 4.5 mm deep outside, floor 2 mm:** fits with 1.3 mm to spare, 0.6 when the board sits lowest. With 3.5 mm and a floor of 3 it does not fit (7.6 mm of room). The wide bend needs 5.5 mm and a floor of 1.5 (thinner than ENC-SIZE-6 allows): 0.4 to spare | Ends 1.5 mm above the shelf, with feet of 6 mm, so the clock is no higher on the shelf. On a wall pocket and feet show from below; neither touches the wall |

The light shaft is the same at both heights.

## Temperatures

From a model of an assumed case. It is within 3 % on average of a published test of a vented plastic box (-13 to +31 %), but 28 to 46 % too cool for short boxes like ours.

In °C at room 25 / 35 °C, for a closed case and for the slots of ENC-HEAT-1. Panel current: **0.5 A is the most in a PETG case.** 1.5 A (bright) and 2.1 A (the limit of the board) are only for comparison.

| °C | Limit | 0.5 A closed | 1.5 A closed | 1.5 A slots | 2.1 A closed | 2.1 A slots |
|---|---|---|---|---|---|---|
| J1, USB-C | 80, its maker | 45 / 54 | 70 / 78 | 56 / 66 | 86 / 94 | 67 / 76 |
| Panel's back | 70, our choice | 49 / 58 | 80 / 87 | 72 / 80 | 96 / 103 | 85 / 93 |
| Air behind the board | 80 at U3, 64 at F1 | 42 / 51 | 60 / 69 | 38 / 48 | 70 / 79 | 41 / 51 |
| Outside of the case, hottest face | ENC-SAFE-4 | 33 / 43 | 45 / 54 | 42 / 51 | 51 / 60 | 47 / 57 |

- **Hottest plastic:** where it holds the panel, close to the temperature of the panel's back.
- **No slot area brings the panel's back under its limit** at 1.5 or 2.1 A.
- **Flat on a wall, slots in the edges,** room 25 °C: the back wall gets 39 / 54 / 63 °C at 0.5 / 1.5 / 2.1 A, and 10 more in a room of 35 °C. At 2.1 A the panel's back gets 92 °C, and 99 in a room of 35 °C.
  Building materials are usually kept [under 90 °C](https://iaeimagazine.org/2001/2001july/installation-clearance-requirements-for-recessed-luminaries/).
- **Flat on a wall without slots, or with blocked ones,** the back reaches about 100 °C outside, in a room of 25 °C at 2.1 A. This breaks ENC-SAFE-4.

J1 at 2.1 A, room 25 °C, with the slots of ENC-HEAT-1:

| Case | J1 | Case | J1 |
|---|---|---|---|
| Free all round | 67 | Hanging, 8 mm gap | 69 |
| Feet 6 / 4 / 2 mm | 68 / 70 / 76 | Hanging flat, slots in the edges | 76, and 85 in a room of 35 °C |
| Slots in the back wall, low and high | 68 | Hanging flat, slots blocked or none | 119 |
| Slots at one end, or no feet | 86 | Slots five times worse than the formula | 74, and 83 in a room of 35 °C |

**Air between panel and board (ENC-Q-8):** the [heater box](prototype-test-plan.md#m5-the-empty-box-with-two-heaters) of test M5 has a ring like the panel's frame, which closes the gap at the top and bottom: about 72 / 60 °C with open slots. If the real gap lets air through, 65 / 54 °C.

**How much current would be allowed with ASA.** The panel's back stays under 70 °C up to about:

- **On a shelf, slots:** 1.4 A in a room of 25 °C (range 1.0 to 1.9), 1.1 A at 35 °C. **Closed case:** 1.2 and 0.9 A.
- **Flat on a wall, slots, 35 °C:** 0.9 A; J1 allows 1.8 A (0.8 at the hot end of the model). J1 is 8 °C warmer there than on a shelf. With the [proposed firmware rule](heat-tool.md#a-rule-for-the-firmware) it is about 0.6 A, and J1 stays at 55 °C.

**Air at F1 and J6 (ENC-Q-9):** at 0.5 A 33 °C with slots in a room of 25 °C, up to 51 closed in a room of 35. At 2.1 A up to 79.

**Touch limits (ENC-SAFE-4):** the common limits for plastic are 77 °C up to 10 s, 60 °C up to 1 min and 48 °C for longer.

## PETG

Why ENC-HEAT-7 asks for a cap **and** the heat rule. Temperatures are calculated, for the seat of the panel, as warm as the panel's back (assumed). PETG gives way at 68 °C in a short test under load.

| Seat in °C, room 25 / 35 °C | Shelf | Flat on a wall | Wall, slots blocked, 35 °C |
|---|---|---|---|
| Heat rule alone | 62 / 62 | 60 / 61 | 57 |
| 0.5 A alone | 47 / 56 | 49 / 58 | **66** |
| Both | 47 / 56 | 49 / 58 | 57 |
| Neither, 2.1 A | 85 / 93 | 92 / 99 | 120 |

- **Little reserve:** the hot end of the model is about 7 °C higher, so about 65 °C on a wall in a room of 35 °C.
- **Creep over years is a judgement:** the data sheets have no numbers. Keyholes (0.35 MPa) are fine. A post pressed on the panel loses its pressure, so foam has to keep it. Case screws are the weak place, about 7 MPa under an M3 head: hence wide washers, tightened again.
- **If M4 shows more than 58 °C:** print only the parts that touch the panel in ASA, which gives way at 93 °C. Or allow less current.

**What a person sees at 0.5 A.** By our estimate this is 15 to 22 % of the panel in full white, about 310 to 450 of its 2,048 pixels (full white 2.3 to 3.3 A, assumed; the current of the black picture is left out).
Large digits with a line of date fit, at full brightness or close to it, and in one colour about three times as many pixels (assumed). A white background or a bright photo over the whole panel does not fit: it is dimmed to about a fifth of full light.

## Air slots

Slot losses are from [Baker 1987](https://www.aivc.org/sites/default/files/airbase_2851.pdf). Against the slots of ENC-HEAT-3, a slot of 1.5 mm costs 3 °C, and a 90 degree bend in both rows 4 °C. A row of 130 mm gives only about 7.4 cm² at the top.

## Light at the sensor

![Section through the light shaft](light-shaft.svg)

A ray model with an assumed room (4 x 4 m, four kinds of lamp) and assumed paint (85 % reflected).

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
- The shaft touches no part in the CAD trial, not even 0.5 mm off to a side, at both heights of ENC-Q-1. Its wall ends 5.8 mm beside the antenna, and it is plastic only.
- **A gap under the shade** (ENC-LIGHT-4) lets in little, because U8 is higher than the gap: 0.1 % of the light inside the case at 0.3 mm, 0.8 % at 2 mm.
- **Glow of the slots** (ENC-LIGHT-3, rough): with a white inside and no seal about 1/6 of the front, with a black one 1/400.

## Radio

A 3D field model of module, board, panel, case and cables. Uncertainty: about 1.5 dB in total, 2 dB for front and back, 4 dB in one direction.

- **Metal (ENC-RADIO-1):** a steel M3 screw 3 mm beside the antenna costs about 3 dB more, at 10 mm 0.4 dB (one screw position calculated).
- **Conductive paint (ENC-RADIO-5)** on all of the case except the front costs about 5 dB in total and 10 dB to the back. A foil only on the top cost nothing in the model: do not rely on it.
- **Flat on a wall (ENC-RADIO-6),** in total against the bare board: plasterboard -0.8 dB, brick -2.5, plasterboard with a steel stud behind the antenna -1.2 (without a wall -0.6).

## Sparks, screws and plug

- **Reach (ENC-RADIO-4):** the antenna has no protection, and a spark of 15 kV runs 9 to 13 mm along plastic ([Zhou](https://scholarsmine.mst.edu/ele_comeng_facwork/2523)).
- **Why polyamide screws (ENC-MAKE-3):** a metal one ends 2 mm from the front of the panel, and a spark of 8 kV jumps that.
- **Strong enough:** one M3 breaks at 370 N or more ([maker's table](https://www.nbk1560.com/en/products/technical/23_plasticscrew_tokusei/), second-hand); five times the estimated weight of the clock is 21 N.
- **What has a clamp (ENC-SAFE-3):** USB, USER and BOOT, but at BOOT it is not enough for a wire in the hand. RESET has only a capacitor.
- **USB plug (ENC-OPEN-1):** 12.85 x 7.0 mm assumed, from second-hand sources ([1](https://yksi.ai/learn/usb-c-dimensions/), [2](https://github.com/crimpdeq/crimpdeq-case/pull/7)).
- **Shrinking (ENC-MAKE-4):** not known for our PETG. Each 0.1 % is 0.16 mm on 160 mm, and the tight seat has 0.3 on each side.
