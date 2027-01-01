// SPDX-License-Identifier: CERN-OHL-P-2.0
// Stage 3a: two-layer grid router with negotiated congestion (PathFinder).
// Usage (normally via run.py): node route.js items.json tracks.json [options.json]
// Never call process.exit() here: now and then it waits forever for a compiler thread of Node (nodejs/node#67596).
// Set process.exitCode and let the script run to its end.
const fs = require("fs");
const [, , inp, out, optFile] = process.argv;
// auto/README.md explains each option. `nets`, `first`, `a` and `b` are regular expressions.
const PLAIN = {
  track: { w: 0.2, c: 0.2 },
  classes: [],
  gaps: [],
  via_factor: [],
  back_factor: [],
  first: [],
  soft: [],
  back_cost: 1,
  noise: [],
  over: 0,
  slide: 0,
  own_via: 0.58,
  rounds: 60,
  repair: 0,
  near: { pairs: [], times: 0 },
  longest: 0,
  apart: 0,
  through: [],
};
// Without a file: the four-layer board that critical.py was drawn for. Keep the widths and clearances
// in step with the net classes in calclock.kicad_pro and with calclock.kicad_dru, which DRC enforces.
const FOUR_LAYER = {
  track: { w: 0.25, c: 0.2 },
  classes: [
    { nets: "^HUB_CLK", w: 0.25, c: 0.3 },
    { nets: "^\\+3V3$", w: 0.4, c: 0.2 },
  ],
  gaps: [{ nets: "^(HUB_CLK.*|\\+5V|\\+5V_PANEL|VBUS_RAW)$", gap: 0.4 }],
  first: ["^HUB_CLK", "^\\+3V3$"],
  own_via: 0, // two vias of one net may stand close, as when this board was routed
  soft: [{ layer: 0, box: [80, 0, 96.5, 61], cost: 2.5 }], // under the ESP32 module, sheet coordinates
};
const given = optFile ? JSON.parse(fs.readFileSync(optFile)) : FOUR_LAYER;
const unknown = Object.keys(given).filter((k) => !(k in PLAIN));
if (unknown.length) {
  console.log("Unknown option: " + unknown.join(", "));
  process.exitCode = 2;
  return;
}
const O = { ...PLAIN, ...given };
const TWIN = 0.35; // the two vias of a `twin` class stand this far from the middle, in a free circle
const HALF = O.track.w / 2; // half width of another net's track, when only this net's width is known
const { outline: OL, holes: HOLES = [], items } = JSON.parse(fs.readFileSync(inp));
// Grid pitch in mm. Halving it takes about 4x the time.
const G = 0.1;
const X0 = Math.min(...OL.map((p) => p[0])),
  Y0 = Math.min(...OL.map((p) => p[1]));
const NX = Math.round((Math.max(...OL.map((p) => p[0])) - X0) / G) + 1,
  NY = Math.round((Math.max(...OL.map((p) => p[1])) - Y0) / G) + 1,
  N = NX * NY;
const inside = (p, x, y) => {
  let r = false;
  for (let i = 0, j = p.length - 1; i < p.length; j = i++) {
    const [a, c] = p[i],
      [d, e] = p[j];
    if (c > y != e > y && x < ((d - a) * (y - c)) / (e - c) + a) r = !r;
  }
  return r;
};
const edist = (p, x, y) => {
  let m = 1e9;
  for (let i = 0, j = p.length - 1; i < p.length; j = i++) {
    const [a, c] = p[j],
      [d, e] = p[i];
    const L = (d - a) ** 2 + (e - c) ** 2;
    let t = L ? ((x - a) * (d - a) + (y - c) * (e - c)) / L : 0;
    t = Math.max(0, Math.min(1, t));
    m = Math.min(m, Math.hypot(x - a - t * (d - a), y - c - t * (e - c)));
  }
  return m;
};
function stamp(p, r, fn) {
  let x0 = 1e9,
    x1 = -1e9,
    y0 = 1e9,
    y1 = -1e9;
  for (const [x, y] of p) {
    x0 = Math.min(x0, x);
    x1 = Math.max(x1, x);
    y0 = Math.min(y0, y);
    y1 = Math.max(y1, y);
  }
  const i0 = Math.max(0, Math.floor((x0 - r - X0) / G)),
    i1 = Math.min(NX - 1, Math.ceil((x1 + r - X0) / G)),
    j0 = Math.max(0, Math.floor((y0 - r - Y0) / G)),
    j1 = Math.min(NY - 1, Math.ceil((y1 + r - Y0) / G));
  for (let j = j0; j <= j1; j++)
    for (let i = i0; i <= i1; i++) {
      const x = X0 + i * G,
        y = Y0 + j * G;
      const d = inside(p, x, y) ? -edist(p, x, y) : edist(p, x, y);
      if (d < r - 1e-6) fn(j * NX + i, d);
    }
}
const cache = new Map();
// Largest distance cached; must exceed any clearance used below.
const padClearance = items.reduce((r, it) => Math.max(r, it.clearance || 0), 0);
const RM = Math.max(
  Math.max(0.9, 0.4 + padClearance) + (O.classes.some((c) => c.twin) ? TWIN : 0),
  Math.max(0.6, O.track.w, ...O.classes.map((c) => c.w)) / 2 +
    Math.max(O.track.c, 0.27, padClearance, ...O.classes.map((c) => c.c), ...O.gaps.map((g) => g.gap)) +
    0.1,
);
function cst(it, r, fn) {
  let c = cache.get(it);
  if (!c) {
    const K = [],
      D = [];
    stamp(it.poly, RM, (k, d) => {
      K.push(k);
      D.push(d);
    });
    c = { K: Int32Array.from(K), D: Float32Array.from(D) };
    cache.set(it, c);
  }
  const { K, D } = c;
  for (let i = 0; i < K.length; i++) if (D[i] < r - 1e-5) fn(K[i]);
}
const hs = (it, r, fn) => {
  const x = it.hole[0],
    y = it.hole[1],
    R = Math.ceil(r / G) + 1,
    ci = Math.round((x - X0) / G),
    cj = Math.round((y - Y0) / G);
  for (let j = cj - R; j <= cj + R; j++)
    for (let i = ci - R; i <= ci + R; i++)
      if (i >= 0 && j >= 0 && i < NX && j < NY && Math.hypot(X0 + i * G - x, Y0 + j * G - y) < r) fn(j * NX + i);
};
// Track width (w), clearance (c), track-to-track gap and via price by net. The first match counts, of gaps the largest.
const known = new Map();
const cls = (n) => {
  if (!known.has(n)) {
    const hit = (list) => list.filter((r) => new RegExp(r.nets).test(n));
    known.set(n, {
      ...(hit(O.classes)[0] ?? O.track),
      gap: Math.max(0, ...hit(O.gaps).map((r) => r.gap)),
      more: hit(O.classes)[0]?.twin ? TWIN : 0, // the room that its vias need beyond a single via
      via: hit(O.via_factor)[0]?.factor ?? 1,
      back: hit(O.back_factor)[0]?.factor ?? 1,
    });
  }
  return known.get(n);
};
const wideGap = (n, it) => (!it.pad && !it.hole && !it.zone && it.net ? Math.max(cls(n).gap, cls(it.net).gap) : 0);
const edgeD = new Float64Array(N),
  edgeV = (more) => Uint8Array.from(edgeD, (d) => d < 0.85 + more);
for (let j = 0; j < NY; j++)
  for (let i = 0; i < NX; i++) {
    const x = X0 + i * G,
      y = Y0 + j * G,
      k = j * NX + i;
    let d = inside(OL, x, y) ? edist(OL, x, y) : -1;
    for (const h of HOLES) d = inside(h, x, y) ? -1 : Math.min(d, edist(h, x, y)); // windows in the board
    edgeD[k] = d;
  }
const nets = {};
for (const it of items)
  if (it.net && it.net != "GND") {
    (nets[it.net] ??= []).push(it);
  }
const todo = Object.keys(nets).filter((n) => new Set(nets[n].map((i) => i.cl)).size > 1);
const extra = []; // frozen routed copper {net,layers,poly,hole}
// Cells where this net can never go: fixed copper, keepouts, holes, board edge.
function masks(n) {
  const { w, c, more } = cls(n);
  const edgeB = Uint8Array.from(edgeD, (d) => d < Math.max(0.65, 0.5 + w / 2));
  const T = [edgeB, edgeB.slice()],
    V = edgeV(more);
  for (const it of items.concat(extra)) {
    if (it.net === n && !it.keep) {
      if (it.hole) hs(it, it.hole[3] + 0.15 + 0.26 + more, (k) => (V[k] = 1));
      if (it.pad && !it.hole) cst(it, 0.45 + more, (k) => (V[k] = 1));
      continue;
    }
    const own = it.zone ? 0.27 : it.npth ? 0.25 : it.net ? cls(it.net).c : 0.2;
    const cc = it.keep ? 0.02 : Math.max(c, own, it.clearance || 0, wideGap(n, it)) + 0.006;
    for (const l of it.layers) cst(it, w / 2 + cc, (k) => (T[l][k] = 1));
    cst(it, 0.3 + more + cc, (k) => (V[k] = 1));
    if (it.hole) hs(it, it.hole[3] + 0.15 + 0.27 + more, (k) => (V[k] = 1));
  }
  return { T, V };
}
const occT = [new Uint16Array(N), new Uint16Array(N)],
  occV = new Uint16Array(N),
  hist = [new Float32Array(N), new Float32Array(N)],
  histV = new Float32Array(N);
const disc = (r) => {
  const o = [],
    R = Math.ceil(r / G);
  for (let j = -R; j <= R; j++) for (let i = -R; i <= R; i++) if (Math.hypot(i, j) * G < r - 1e-6) o.push([i, j]);
  return o;
};
// Cost multiplier per cell: raise it where tracks are legal but unwanted.
const soft = (l, k) => {
  const x = X0 + (k % NX) * G,
    y = Y0 + ((k / NX) | 0) * G;
  const s = O.soft.filter((r) => r.layer == l && x > r.box[0] && x < r.box[2] && y > r.box[1] && y < r.box[3]);
  return s.length ? Math.max(...s.map((r) => r.cost)) : l ? O.back_cost : 1;
};
const S0 = [new Float32Array(N), new Float32Array(N)];
for (let k = 0; k < N; k++) {
  S0[0][k] = soft(0, k);
  S0[1][k] = soft(1, k);
}
// Prices beside other nets' tracks (`noise`), and above or below them (`over`). Each side of a rule counts, per layer
// and cell, how many of its tracks are near. A net of side a pays where side b is near, and the other way round.
// With `grow`, a track counts for more the closer it is: FULL if it touches, a quarter of that at half the gap. Two neighbours add up.
const FULL = 256;
const weight = (r, d) => (r.grow ? Math.round(FULL * Math.min(1, Math.max(0, 1 - d / r.gap)) ** 2) : 1);
const field = () => [new Uint16Array(N), new Uint16Array(N)];
const rules = [...O.noise, ...(O.over ? [{ a: ".*", b: ".*", gap: 0.1, cost: O.over, across: true }] : [])].map((r) => {
  const a = field();
  return { ...r, a: new RegExp(r.a), b: new RegExp(r.b), near: { a, b: r.a === r.b ? a : field() }, cells: new Map(), paths: new WeakMap() };
});
const fixedTracks = {};
for (const it of items)
  if (!it.pad && !it.zone && !it.keep && !it.hole && it.layers.length == 1) (fixedTracks[it.net] ??= []).push(it);
const drilled = {}; // the plated pads, for rules with `pads`
for (const it of items) if (it.pad && it.hole && it.net) (drilled[it.net] ??= []).push(it);
// The cells near a fixed piece of copper, for rule r.
function around(r, it) {
  if (!r.cells.has(it)) {
    const K = [];
    stamp(it.poly, r.gap + HALF, (k, d) => K.push([k, weight(r, d - HALF)]));
    r.cells.set(it, K);
  }
  return r.cells.get(it);
}
// The same for a path of net n, on both layers: l * N + cell.
const seenAt = new Uint32Array(2 * N),
  most = new Uint16Array(2 * N);
let seenGen = 0;
function beside(r, n, path) {
  if (!r.paths.has(path)) {
    const K = [],
      half = cls(n).w / 2 + HALF,
      ds = disc(r.gap + half).map(([i, j]) => [i, j, weight(r, Math.hypot(i, j) * G - half)]);
    seenGen++;
    for (const c of path.flat()) {
      const l = c >= N ? N : 0,
        x = (c - l) % NX,
        y = ((c - l) / NX) | 0;
      for (const [i, j, w] of ds) {
        const k = l + (y + j) * NX + x + i;
        if (x + i < 0 || y + j < 0 || x + i >= NX || y + j >= NY) continue;
        if (seenAt[k] != seenGen) (seenAt[k] = seenGen), (most[k] = w), K.push(k);
        else if (w > most[k]) most[k] = w;
      }
    }
    r.paths.set(path, [Int32Array.from(K), Uint16Array.from(K, (k) => most[k])]);
  }
  return r.paths.get(path);
}
// Count (sgn 1) or forget (-1) a net's tracks: those on the board already, or a new path.
function near(n, path, sgn) {
  for (const r of rules)
    for (const f of new Set([r.a.test(n) && r.near.a, r.b.test(n) && r.near.b])) {
      if (!f) continue;
      if (!path) {
        for (const it of fixedTracks[n] ?? []) for (const [k, w] of around(r, it)) f[it.layers[0]][k] += sgn * w;
        for (const it of (r.pads && drilled[n]) || []) for (const l of it.layers) for (const [k, w] of around(r, it)) f[l][k] += sgn * w;
      } else {
        const [K, W] = beside(r, n, path);
        for (let i = 0; i < K.length; i++) f[K[i] >= N ? 1 : 0][K[i] % N] += sgn * W[i];
      }
    }
}
// What net n pays on layer l: [cost, counts of one side, counts of the other side, does it grow].
const prices = (n, l) =>
  rules
    .filter((r) => (r.a.test(n) || r.b.test(n)) && (r.layer ?? l) == l)
    .map((r) => {
      const m = r.across ? 1 - l : l;
      return [r.cost, r.a.test(n) && r.near.b[m], r.b.test(n) && r.near.a[m], r.grow];
    });
// For `slide`, the cells of a net's own pads: 0 inside, where its neighbours do not matter, and 1 where a track would leave a slit
// beside the pad that is too narrow for a fab (0.1 mm).
const pads = new Map(),
  NONE = new Map();
function ownPads(n) {
  if (!O.slide) return NONE;
  if (!pads.has(n)) {
    const at = new Map(),
      half = cls(n).w / 2;
    for (const it of nets[n])
      if (it.pad)
        for (const l of it.layers)
          stamp(it.poly, half + 0.1, (k, d) => {
            if (d < -0.06) at.set(l * N + k, 0);
            else if (d > half && !at.has(l * N + k)) at.set(l * N + k, 1);
          });
    pads.set(n, at);
  }
  return pads.get(n);
}
// What a step to cell k costs beyond its layer.
function surcharge(pay, own, l, k) {
  const at = own.get(l * N + k);
  if (at === 0) return 0;
  let sum = at ? O.slide : 0;
  for (const [cost, a, b, grow] of pay) {
    const count = Math.max(a ? a[k] : 0, b ? b[k] : 0);
    if (count) sum += grow ? (cost * count) / FULL : cost;
  }
  return sum;
}
const g = new Float32Array(2 * N),
  from = new Int32Array(2 * N),
  st = new Uint32Array(2 * N),
  cl = new Uint32Array(2 * N),
  dive = new Int32Array(2 * N), // where the way to this cell of the back left the front, for `longest`
  rose = new Int32Array(2 * N); // where the way to this cell last came back to the front, or -1, for `apart`
const step = new Float64Array(2 * N), // price of a step to this cell, for the net of this stepGen
  stepAt = new Uint32Array(2 * N);
let gen = 0,
  stepGen = 0;
class Heap {
  constructor() {
    this.k = [];
    this.v = [];
  }
  push(k, v) {
    const K = this.k,
      V = this.v;
    let i = K.length;
    K.push(k);
    V.push(v);
    while (i) {
      const p = (i - 1) >> 1;
      if (K[p] <= k) break;
      K[i] = K[p];
      V[i] = V[p];
      i = p;
    }
    K[i] = k;
    V[i] = v;
  }
  pop() {
    const K = this.k,
      V = this.v,
      r = V[0],
      k = K.pop(),
      v = V.pop(),
      n = K.length;
    if (n) {
      let i = 0;
      for (;;) {
        let c = 2 * i + 1;
        if (c >= n) break;
        if (c + 1 < n && K[c + 1] < K[c]) c++;
        if (K[c] >= k) break;
        K[i] = K[c];
        V[i] = V[c];
        i = c;
      }
      K[i] = k;
      V[i] = v;
    }
    return r;
  }
}
const D = [
  [1, 0],
  [1, 1],
  [0, 1],
  [-1, 1],
  [-1, 0],
  [-1, -1],
  [0, -1],
  [1, -1],
];
// Cost of one via, in grid steps. Raise it for fewer vias and longer tracks.
const VC = 25;
function cells(its) {
  const s = new Set();
  for (const it of its)
    for (const l of it.layers) {
      if (it.zone) continue;
      let any = false;
      stamp(it.poly, -0.06, (k) => {
        s.add(l * N + k);
        any = true;
      });
      if (!any) stamp(it.poly, 0, (k) => s.add(l * N + k));
    }
  return s;
}
// The pads that a discharge meets one after the other, for a rule of `through`: [the button's, the clamp's, the chip's], each a lot
// of pads that copper joins. Null if one is missing or if copper joins two of them already.
function stops(n, [button, clamp, chip]) {
  const groups = {};
  for (const it of nets[n]) (groups[it.cl] ??= []).push(it);
  const [a, b, c] = [button + ".", clamp, chip].map((name) => Object.values(groups).filter((g) => g.some((it) => it.pad && (name.endsWith(".") ? it.name.startsWith(name) : it.name == name))));
  return b.length == 1 && c.length == 1 && new Set([...a, ...b, ...c]).size == a.length + 2 ? [a, b[0], c[0]] : null;
}
// Where copper of net n comes too near to these cells: for a track on each layer, and for a via. Adds to `wall`.
function keepOff(n, its, wall = [0, 1, 2].map(() => new Uint8Array(N))) {
  const all = new Set(its),
    half = cls(n).w / 2,
    gap = cls(n).c + G / 2; // as to another net: the check of the clamps joins copper that is 0.1 mm apart
  for (const c of all) {
    const r = all.has((c + N) % (2 * N)) ? 0.3 : half; // on both layers: a via
    for (const [l, ds] of [[c >= N ? 1 : 0, disc(r + half + gap)], [2, disc(r + 0.3 + gap)]])
      for (const [i, j] of ds) {
        const x = (c % NX) + i,
          y = (((c % N) / NX) | 0) + j;
        if (x >= 0 && y >= 0 && x < NX && y < NY) wall[l][y * NX + x] = 1;
      }
  }
  return wall;
}
// A*: grow one tree per net until every cluster is joined. pf prices overlaps. With `pair`, join only these two lots of pads.
// With `stop`, from stops(): the button's pads to the clamp first, then the chip from the clamp's pad alone, then the rest.
function route(n, m, pf, pair, stop) {
  const groups = {};
  for (const it of nets[n]) (groups[it.cl] ??= []).push(it);
  let gs = (pair ?? Object.values(groups)).map(cells);
  gs.sort((a, b) => b.size - a.size);
  const lots = [];
  let wall = null; // first the cells beside the chip's pad, then those beside the button's side: so the two meet only at the clamp's pad
  if (stop) {
    const [button, clamp, chip] = stop;
    gs = [clamp, ...button].map(cells);
    wall = keepOff(n, cells(chip));
    lots.push([cells(chip)], Object.values(groups).filter((g) => !stop.flat(2).includes(g[0])).map(cells));
  }
  const tree = new Set(gs.shift());
  const path = [];
  const dived = new Map(); // `dive` of the cells on the back that this net has already
  const far = (a, b) => O.longest && Math.hypot((a % NX) - (b % NX), ((a / NX) | 0) - ((b / NX) | 0)) * G > O.longest;
  const pay = [prices(n, 0), prices(n, 1)];
  const { via, back, more } = cls(n),
    own = ownPads(n);
  const apartMin = O.own_via + 2 * more;
  const noVia = new Uint8Array(N); // too near to another via of this net: `own_via`
  // `apart`: round each dive that this net has already, its `dive`. No other dive may come there: -2 where two of them are near.
  const room = O.apart && O.apart + 2 * more,
    taken = room && new Int32Array(N).fill(-1);
  const near2 = (a, b) => Math.hypot((a % NX) - (b % NX), ((a / NX) | 0) - ((b / NX) | 0)) * G < room - 1e-6;
  const joins = (from_, up, k) => {
    if (!room) return false;
    if (taken[k] != -1 && taken[k] != from_) return true;
    // Back along the way from the last rise: all of each dive, and from its start on to the rise of the dive before it.
    for (let c = up; c >= 0; c = rose[c]) for (c += N; c >= N; c = from[c]) if (near2(c - N, k)) return true;
    return false;
  };
  let tries = 0;
  stepGen++;
  while (gs.length || lots.length) {
    if (!gs.length) {
      gs = lots.shift();
      wall = null;
      if (lots.length) {
        const pad = cells(stop[1]);
        wall = keepOff(n, [...tree].filter((c) => !pad.has(c)));
        // Another pad that the button's side touches or nearly touches belongs to it
        for (const s of lots[0]) if ([...s].some((c) => wall[(c / N) | 0][c % N])) keepOff(n, s, wall);
      }
      continue;
    }
    gen++;
    const H = new Heap();
    const tgt = new Map();
    gs.forEach((s, i) => s.forEach((c) => tgt.set(c, i)));
    let x0 = 1e9,
      x1 = -1,
      y0 = 1e9,
      y1 = -1;
    for (const c of tgt.keys()) {
      const k = c % N,
        x = k % NX,
        y = (k / NX) | 0;
      x0 = Math.min(x0, x);
      x1 = Math.max(x1, x);
      y0 = Math.min(y0, y);
      y1 = Math.max(y1, y);
    }
    const h = (k) => {
      const x = k % NX,
        y = (k / NX) | 0;
      const dx = Math.max(0, x0 - x, x - x1),
        dy = Math.max(0, y0 - y, y - y1);
      return Math.max(dx, dy) + 0.414 * Math.min(dx, dy);
    };
    for (const c of tree) {
      g[c] = 0;
      from[c] = -1;
      dive[c] = dived.get(c) ?? c % N;
      rose[c] = -1;
      st[c] = gen;
      H.push(h(c % N), c);
    }
    let end = -1;
    while (H.k.length) {
      const c = H.pop();
      if (cl[c] == gen) continue;
      cl[c] = gen;
      if (tgt.has(c)) {
        end = c;
        break;
      }
      const l = c >= N ? 1 : 0,
        k = c - l * N,
        x = k % NX,
        y = (k / NX) | 0;
      let pd = -1;
      if (from[c] >= 0) {
        const f = from[c],
          fk = f % N;
        if (f >= N == c >= N) {
          const dx = x - (fk % NX),
            dy = y - ((fk / NX) | 0);
          pd = D.findIndex((d) => d[0] == dx && d[1] == dy);
        }
      }
      for (let d = 0; d < 8; d++) {
        let turn = 0;
        if (pd >= 0) {
          turn = Math.min((d - pd + 8) % 8, (pd - d + 8) % 8);
          if (turn > 2) continue;
        }
        const nx = x + D[d][0],
          ny = y + D[d][1];
        if (nx < 0 || ny < 0 || nx >= NX || ny >= NY) continue;
        const kk = ny * NX + nx,
          cc = l * N + kk;
        if (cl[cc] == gen || m.T[l][kk] || wall?.[l][kk] || (l && far(dive[c], kk))) continue;
        if (stepAt[cc] != stepGen) {
          stepAt[cc] = stepGen;
          step[cc] = S0[l][kk] * (l ? back : 1) + hist[l][kk] + surcharge(pay[l], own, l, kk);
        }
        const ng = g[c] + (d & 1 ? 1.414 : 1) * step[cc] * (1 + pf * occT[l][kk]) + turn * 1.5;
        if ((st[cc] != gen || ng < g[cc] - 1e-4) && !(l && joins(dive[c], rose[c], kk))) {
          st[cc] = gen;
          g[cc] = ng;
          from[cc] = c;
          dive[cc] = dive[c];
          rose[cc] = rose[c];
          H.push(ng + h(kk), cc);
        }
      }
      if (!m.V[k] && !m.T[1 - l][k] && !wall?.[2][k] && !noVia[k] && (l || !joins(k, rose[c], k))) {
        const cc = (1 - l) * N + k;
        if (cl[cc] != gen) {
          const ng = g[c] + VC * via * (1 + histV[k]) * (1 + pf * occV[k]);
          if (st[cc] != gen || ng < g[cc] - 1e-4) {
            st[cc] = gen;
            g[cc] = ng;
            from[cc] = c;
            dive[cc] = k;
            rose[cc] = l ? k : rose[c];
            H.push(ng + h(k), cc);
          }
        }
      }
    }
    if (end < 0) return { path, fail: gs.length + lots.flat().length };
    const p = [];
    for (let c = end; c >= 0; c = from[c]) p.push(c);
    const vias = p.filter((c, i) => i && c >= N != p[i - 1] >= N).map((c) => c % N);
    const apart = (a, b) => Math.hypot((a % NX) - (b % NX), ((a / NX) | 0) - ((b / NX) | 0)) * G;
    const close = vias.reverse().find((v, i) => vias.slice(0, i).some((u) => u != v && apart(u, v) < apartMin - 1e-6));
    if (close !== undefined) {
      if (++tries > 20) return { path, fail: gs.length + lots.flat().length };
      noVia[close] = 1;
      for (const [i, j] of disc((more * tries) / 5)) noVia[Math.min(N - 1, Math.max(0, close + j * NX + i))] = 1; // twins need more room: the next cell is no better
      continue; // search this branch again
    }
    for (const v of vias)
      for (const [i, j] of disc(apartMin)) {
        const x = (v % NX) + i,
          y = ((v / NX) | 0) + j;
        if ((i || j) && x >= 0 && y >= 0 && x < NX && y < NY) noVia[y * NX + x] = 1;
      }
    for (const c of p) tree.add(c), c >= N && dived.set(c, dive[c]);
    if (room)
      for (const c of p)
        if (c >= N)
          for (const [i, j] of disc(room)) {
            const x = (c % NX) + i,
              y = (((c - N) / NX) | 0) + j,
              k = y * NX + x;
            if (x >= 0 && y >= 0 && x < NX && y < NY) taken[k] = taken[k] == -1 || taken[k] == dive[c] ? dive[c] : -2;
          }
    path.push(p);
    const gi = tgt.get(end);
    gs[gi].forEach((c) => tree.add(c));
    gs.splice(gi, 1);
  }
  return { path, fail: 0 };
}
// Add (sgn 1) or remove (-1) the area this net's copper denies to other nets.
const denied = new WeakMap();
function occ(n, path, sgn) {
  if (!denied.has(path)) denied.set(path, denies(n, path));
  const [front, back, vias] = denied.get(path);
  for (const k of front) occT[0][k] += sgn;
  for (const k of back) occT[1][k] += sgn;
  for (const k of vias) occV[k] += sgn;
}
function denies(n, path) {
  const { w, more } = cls(n),
    c = Math.max(cls(n).c, cls(n).gap);
  const seen = [new Set(), new Set()],
    sv = new Set();
  const dT = disc(w / 2 + c + HALF),
    dV = disc(w / 2 + c + 0.3),
    vT = disc(0.3 + more + c + HALF),
    vV = disc(0.3 + more + c + 0.3);
  const put = (k, ds, S) => {
    const x = k % NX,
      y = (k / NX) | 0;
    for (const [i, j] of ds) {
      const X = x + i,
        Y = y + j;
      if (X >= 0 && Y >= 0 && X < NX && Y < NY) S.add(Y * NX + X);
    }
  };
  for (const p of path)
    for (let i = 0; i < p.length; i++) {
      const l = p[i] >= N ? 1 : 0,
        k = p[i] % N;
      put(k, dT, seen[l]);
      put(k, dV, sv);
      if (i && p[i - 1] >= N != p[i] >= N) {
        put(k, vT, seen[0]);
        put(k, vT, seen[1]);
        put(k, vV, sv);
      }
    }
  return [...seen, sv].map((c) => Int32Array.from(c));
}
function conflicts(n, path, mark) {
  let c = 0;
  for (const p of path)
    for (let i = 0; i < p.length; i++) {
      const l = p[i] >= N ? 1 : 0,
        k = p[i] % N;
      if (occT[l][k] > 1) {
        c++;
        if (mark) hist[l][k] += 0.6;
      }
      if (i && p[i - 1] >= N != p[i] >= N && occV[k] > 1) {
        c++;
        if (mark) histV[k] += 0.6;
      }
    }
  return c;
}
const segs = [];
function emit(n, path) {
  const { w, more } = cls(n);
  const xy = (k) => [+(X0 + (k % NX) * G).toFixed(3), +(Y0 + ((k / NX) | 0) * G).toFixed(3)];
  for (const p of path) {
    let s = 0;
    for (let i = 1; i <= p.length; i++) {
      const brk =
        i == p.length ||
        p[i] >= N != p[s] >= N ||
        (i - s > 1 && (p[i] % N) - (p[i - 1] % N) != (p[s + 1] % N) - (p[s] % N));
      if (brk) {
        if (i - 1 > s) segs.push({ net: n, w, l: p[s] >= N ? 1 : 0, a: xy(p[s] % N), b: xy(p[i - 1] % N) });
        if (i < p.length && p[i] >= N != p[i - 1] >= N) {
          const at = xy(p[i] % N);
          if (more) {
            // Two vias across the way on the back, joined on both layers: together they make the slot in the ground hardly longer.
            const [a, b] = p[i] >= N ? [p[i], p[i + 1] ?? p[i]] : [p[i - 2] ?? p[i - 1], p[i - 1]];
            const [bx, by] = [(b % NX) - (a % NX), (((b % N) / NX) | 0) - (((a % N) / NX) | 0)];
            const long = Math.hypot(bx, by) || 1;
            const [dx, dy] = b == a ? [more, 0] : [(-by / long) * more, (bx / long) * more];
            const [u, v] = [-1, 1].map((s) => [+(at[0] + s * dx).toFixed(3), +(at[1] + s * dy).toFixed(3)]);
            segs.push({ net: n, via: u }, { net: n, via: v }, ...[0, 1].map((l) => ({ net: n, w, l, a: u, b: v })));
          } else segs.push({ net: n, via: at });
          s = i;
        } else s = i - 1;
      }
    }
  }
}
const box = (a, b, w) => {
  const L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1,
    ux = (((b[0] - a[0]) / L) * w) / 2,
    uy = (((b[1] - a[1]) / L) * w) / 2;
  return [
    [a[0] - ux - uy, a[1] - uy + ux],
    [b[0] + ux - uy, b[1] + uy + ux],
    [b[0] + ux + uy, b[1] + uy - ux],
    [a[0] - ux + uy, a[1] - uy - ux],
  ];
};
// The nets of `first` are routed first and then fixed. The rest negotiate: overlaps
// are allowed at first and get more expensive each pass until none are left.
const t0 = Date.now();
for (const n in { ...fixedTracks, ...drilled }) near(n, null, 1);
const first = [...new Set(O.first.flatMap((r) => todo.filter((n) => new RegExp(r).test(n))))];
const failed = new Set(); // nets with a pad that no way reaches
const led = new Map(); // nets that go over their clamp, with what stops() says
function lay(n, m, pf) {
  near(n, null, -1); // a net does not pay for its own tracks
  const r = route(n, m, pf, null, led.get(n));
  near(n, null, 1);
  near(n, r.path, 1);
  r.fail ? failed.add(n) : failed.delete(n);
  return r;
}
for (const n of first) {
  const r = lay(n, masks(n), 0);
  const b = segs.length;
  emit(n, r.path);
  console.log(n, "fail", r.fail);
  for (const s of segs.slice(b))
    extra.push(
      s.via
        ? {
            net: n,
            layers: [0, 1],
            poly: [...Array(16)].map((_, i) => [
              s.via[0] + 0.3 * Math.cos((i * Math.PI) / 8),
              s.via[1] + 0.3 * Math.sin((i * Math.PI) / 8),
            ]),
            hole: [...s.via, 0.15, 0.15],
          }
        : { net: n, layers: [s.l], poly: box(s.a, s.b, s.w), hole: null },
    );
}
const rest = todo.filter((n) => !first.includes(n));
const M = {},
  P = {};
for (const n of rest) M[n] = masks(n);
console.log("masks", (Date.now() - t0) / 1000);
const again = (n) => {
  if (P[n]) occ(n, P[n], -1), near(n, P[n], -1);
  P[n] = lay(n, M[n], pf).path;
  occ(n, P[n], 1);
};
const priced = rest.filter((n) => rules.some((r) => r.a.test(n) || r.b.test(n)));
let pf = 0.3;
let left = 0; // cells where two nets overlap
// Rounds, not seconds: a busy computer must not change the result.
for (let it = 0; it < O.rounds; it++) {
  for (const n of rest) if (it < 4 || conflicts(n, P[n], false) || (left && priced.includes(n))) again(n);
  const cells = rest.map((n) => [n, conflicts(n, P[n], true)]).filter(([, c]) => c);
  left = cells.reduce((sum, [, c]) => sum + c, 0);
  const names = cells.slice(0, 8).map(([n]) => n);
  console.log(it, "conflict cells", left, names.join(","), "no way", [...failed].join(","), ((Date.now() - t0) / 1000).toFixed(0) + "s");
  if (!left) break;
  pf = Math.min(pf * 1.4, 60);
}
// Prices depend on where the others ended: three more rounds. Keep the last one without an overlap, unless it leaves
// more nets without a way.
let best = { ...P },
  open = new Set(failed); // the nets without a way in `best`
for (let it = 0; it < 3 && !left && priced.length; it++) {
  for (const n of priced) again(n);
  if (failed.size > open.size || rest.some((n) => conflicts(n, P[n], false))) continue;
  best = { ...P };
  open = new Set(failed);
}
// What the path of net n costs beside all others, without the prices for overlaps.
function price(n) {
  near(n, P[n], -1); // until the end of the sum: its own tracks are free
  near(n, null, -1);
  const pay = [prices(n, 0), prices(n, 1)];
  const { via, back } = cls(n),
    own = ownPads(n);
  let sum = 0;
  for (const p of P[n])
    for (let i = 1; i < p.length; i++) {
      const [a, b] = [p[i - 1], p[i]],
        l = b >= N ? 1 : 0,
        k = b % N;
      if (a >= N != b >= N) sum += VC * via;
      else {
        const straight = Math.abs(a - b) == 1 || Math.abs(a - b) == NX;
        sum += (straight ? 1 : 1.414) * (S0[l][k] * (l ? back : 1) + surcharge(pay[l], own, l, k));
      }
    }
  near(n, null, 1);
  near(n, P[n], 1);
  return sum;
}
// Back to the paths of an earlier result.
const put = (to) => {
  for (const n of rest) if (P[n] !== to[n]) occ(n, P[n], -1), near(n, P[n], -1), (P[n] = to[n]), occ(n, P[n], 1), near(n, P[n], 1);
};
const total = () => rest.reduce((sum, n) => sum + price(n), 0);
// Ask all nets: only the thinner of two sees that they are too close.
const clean = () => !failed.size && !rest.some((m) => conflicts(m, P[m], false));
// Repair: the first way without overlaps is often a poor one, because early nets took the room and nobody asks for it back.
// Each net on the back in turn may push the others aside, and they look for new ways. Keep that only if all together get cheaper.
if (O.repair && !left && !open.size) {
  put(best);
  let cost = total();
  const first = cost;
  for (let turn = 0, gain = true; turn < O.repair && gain; turn++) {
    gain = false;
    const onBack = (n) => P[n].flat().filter((c) => c >= N).length;
    for (const n of rest.filter(onBack).sort((a, b) => onBack(b) - onBack(a) || (a < b ? -1 : 1))) {
      for (const f of [hist[0], hist[1], histV]) f.fill(0);
      pf = 0.5;
      again(n);
      for (let it = 0; it < 14; it++) {
        const over = rest.filter((m) => conflicts(m, P[m], true));
        if (!over.length || (it > 4 && total() >= cost - 1)) break; // by now the rest only gets dearer
        // The net that asked goes last, so that the others move first
        for (const m of over.sort((a, b) => (a == n) - (b == n))) again(m);
        pf *= 1.7;
      }
      const now = clean() ? total() : Infinity;
      if (now < cost - 1) {
        console.log("repair", turn, n, cost.toFixed(0), "to", now.toFixed(0), ((Date.now() - t0) / 1000).toFixed(0) + "s");
        cost = now;
        best = { ...P };
        gain = true;
      } else {
        put(best);
        failed.clear();
      }
    }
    // Then each net alone: a way that was right when its neighbours stood elsewhere may be a detour now.
    for (const n of rest) {
      for (const f of [hist[0], hist[1], histV]) f.fill(0);
      pf = 1e4;
      again(n);
      const now = clean() ? total() : Infinity;
      if (now < cost - 1) {
        cost = now;
        best = { ...P };
        gain = true;
      } else {
        put(best);
        failed.clear();
      }
    }
    console.log("alone:", cost.toFixed(0), ((Date.now() - t0) / 1000).toFixed(0) + "s");
  }
  console.log("repair:", first.toFixed(0), "to", cost.toFixed(0), ((Date.now() - t0) / 1000).toFixed(0) + "s");
}
// A pad that has to be near another one, as a capacitor at its pin (`near`). The router makes a net short, not each way in it. So where
// such a way came out too long, add a track on the front between these two pads, and let the other nets move out of its way.
function way(n, path, [from_, to]) {
  const at = new Set([...cells(nets[n]), ...path.flat()]),
    ends = cells(to),
    far = new Map(),
    H = new Heap();
  for (const c of cells(from_)) far.set(c, 0), H.push(0, c);
  while (H.k.length) {
    const d = H.k[0],
      c = H.pop();
    if (d > far.get(c)) continue;
    if (ends.has(c)) return d * G;
    const go = (e, cost) => {
      if (at.has(e) && d + cost < (far.get(e) ?? Infinity)) far.set(e, d + cost), H.push(d + cost, e);
    };
    const l = c >= N ? N : 0;
    D.forEach(([i, j], k) => go(c + j * NX + i, k & 1 ? 1.414 : 1));
    go(l ? c - N : c + N, 16);
  }
  return Infinity;
}
if (O.near.times && !left && !open.size) {
  for (const [part, pin] of O.near.pairs) {
    put(best);
    const n = rest.find((n) => nets[n].some((it) => it.name == pin));
    const pair = n && [(it) => it.name?.startsWith(part + "."), (it) => it.name == pin].map((f) => nets[n].filter((it) => it.pad && f(it)));
    if (!pair || !pair[0].length) continue;
    const line = Math.min(...pair[0].flatMap((a) => pair[1].flatMap((b) => a.poly.map((p) => (inside(b.poly, ...p) ? 0 : edist(b.poly, ...p))).concat(b.poly.map((p) => edist(a.poly, ...p))))));
    const before = way(n, P[n], pair);
    if (before <= O.near.times * line) continue;
    const front = { ...M[n], T: [M[n].T[0], new Uint8Array(N).fill(1)] }; // no cell of the back is free, so no via either
    for (const f of [hist[0], hist[1], histV]) f.fill(0);
    // It takes no heed of tracks in between: they are the ones to move. It does pay beside this net's old tracks, else it would follow them.
    put({ ...best, [n]: [...best[n], ...route(n, front, 0, pair).path] });
    pf = 0.5;
    let over = [];
    for (let it = 0; it < 30; it++) {
      over = rest.filter((m) => conflicts(m, P[m], true));
      if (!over.length) break;
      for (const m of over) if (m != n) again(m);
      pf *= 1.4;
    }
    const after = way(n, P[n], pair);
    const good = !over.length && !failed.size && after < 0.9 * before; // less is not worth moving the others
    console.log(`near: ${part} to ${pin}, straight ${line.toFixed(1)}, ${before.toFixed(1)} to ${after.toFixed(1)}${good ? "" : `, not kept: ${[...over, ...failed].join(",")}`}`);
    if (good) best = { ...P };
    else failed.clear();
  }
}
// A clamp on a side branch is no help: the spark has passed it. Where that came out, the net finds a new way: from the button to the
// clamp's pad, and only from there to the chip (`through`). The other nets move out of its way.
if (O.through.length && !left && !open.size) {
  const stay = O.near.pairs.map(([, pin]) => rest.find((n) => nets[n].some((it) => it.name == pin))); // they keep their short ways to the capacitors
  for (const rule of O.through) {
    const n = rest.find((n) => nets[n].some((it) => it.name == rule[1])),
      stop = n && stops(n, rule);
    if (!stop) continue;
    put(best);
    // From the ways between the three: how far the clamp is from the way between the other two.
    const branch = () => Math.max(...stop[0].map((a) => (way(n, P[n], [a, stop[1]]) + way(n, P[n], [stop[1], stop[2]]) - way(n, P[n], [a, stop[2]])) / 2));
    const before = branch();
    if (before <= 0.5) continue; // the check of the clamps allows 1 mm
    led.set(n, stop);
    // From a way that pushes nobody aside to one that takes no heed of others. The cheapest for all nets together stays.
    let good = null,
      cost = Infinity;
    for (const start of [1e4, 50, 5, 0.5]) {
      put(best);
      for (const f of [hist[0], hist[1], histV]) f.fill(0);
      pf = start;
      again(n);
      for (let it = 0; it < 30 && !failed.size; it++) {
        const over = rest.filter((m) => conflicts(m, P[m], true));
        if (!over.length) break;
        for (const m of over.sort((a, b) => (a == n) - (b == n))) if (!stay.includes(m)) again(m); // this net last, so that the others move first
        pf *= 1.4;
      }
      const now = clean() ? total() : Infinity;
      if (now < cost) (cost = now), (good = { ...P });
      failed.clear();
    }
    console.log(`through: ${rule.join(" ")}, the clamp was ${before.toFixed(1)} mm beside the way${good ? "" : ", not kept: no way for all nets"}`);
    if (good) best = good;
    else led.delete(n);
  }
}
for (const n of rest) emit(n, best[n]);
fs.writeFileSync(out, JSON.stringify(segs));
console.log("segs", segs.length, "vias", segs.filter((s) => s.via).length);
if (left) for (const n of rest) if (conflicts(n, P[n], false)) open.add(n);
if (open.size) {
  console.log("ROUTING INCOMPLETE: " + [...open].join(", "));
  process.exitCode = 1;
}
