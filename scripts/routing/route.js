// SPDX-License-Identifier: CERN-OHL-P-2.0
// Stage 3a: two-layer grid router with negotiated congestion (PathFinder).
// Usage (normally via run.py): node route.js items.json tracks.json
const fs = require("fs");
const [, , inp, out] = process.argv;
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
const RM = 0.9; // largest distance cached; must exceed any clearance used below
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
// Track width (w) and clearance (c) by net. Keep in step with the net classes in
// calclock.kicad_pro, which DRC enforces.
const cls = (n) =>
  n.startsWith("HUB_CLK") ? { w: 0.25, c: 0.3 } : n == "+3V3" ? { w: 0.4, c: 0.2 } : { w: 0.25, c: 0.2 };
const icl = (n) => (/^HUB_CLK/.test(n) ? 0.3 : 0.2);
// Track-to-track clearance of HUB_CLK and 5V nets, from calclock.kicad_dru.
const WIDE = 0.4;
const isWide = (n) => /^(HUB_CLK.*|\+5V|\+5V_PANEL|VBUS_RAW)$/.test(n);
const wideGap = (n, it) => (!it.pad && !it.hole && !it.zone && it.net && (isWide(n) || isWide(it.net)) ? WIDE : 0);
const edgeB = new Uint8Array(N),
  edgeV = new Uint8Array(N);
for (let j = 0; j < NY; j++)
  for (let i = 0; i < NX; i++) {
    const x = X0 + i * G,
      y = Y0 + j * G,
      k = j * NX + i;
    let d = inside(OL, x, y) ? edist(OL, x, y) : -1;
    for (const h of HOLES) d = inside(h, x, y) ? -1 : Math.min(d, edist(h, x, y)); // windows in the board
    if (d < 0.65) edgeB[k] = 1;
    if (d < 0.85) edgeV[k] = 1;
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
  const { w, c } = cls(n);
  const T = [Uint8Array.from(edgeB), Uint8Array.from(edgeB)],
    V = Uint8Array.from(edgeV);
  for (const it of items.concat(extra)) {
    if (it.net === n && !it.keep) {
      if (it.hole) hs(it, it.hole[3] + 0.15 + 0.26, (k) => (V[k] = 1));
      if (it.pad && !it.hole) cst(it, 0.45, (k) => (V[k] = 1));
      continue;
    }
    const own = it.zone ? 0.27 : it.npth ? 0.25 : icl(it.net);
    const cc = it.keep ? 0.02 : Math.max(c, own, wideGap(n, it)) + 0.006;
    for (const l of it.layers) cst(it, w / 2 + cc, (k) => (T[l][k] = 1));
    cst(it, 0.3 + cc, (k) => (V[k] = 1));
    if (it.hole) hs(it, it.hole[3] + 0.15 + 0.27, (k) => (V[k] = 1));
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
// Cost multiplier per cell: raise it where tracks are legal but unwanted. Here,
// F.Cu under the ESP32 module (sheet coordinates).
const soft = (l, k) => {
  const x = X0 + (k % NX) * G,
    y = Y0 + ((k / NX) | 0) * G;
  let s = 1;
  if (l == 0 && x > 80 && x < 96.5 && y < 61) s = 2.5;
  return s;
};
const S0 = [new Float32Array(N), new Float32Array(N)];
for (let k = 0; k < N; k++) {
  S0[0][k] = soft(0, k);
  S0[1][k] = soft(1, k);
}
const g = new Float32Array(2 * N),
  from = new Int32Array(2 * N),
  st = new Uint32Array(2 * N),
  cl = new Uint32Array(2 * N);
let gen = 0;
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
// A*: grow one tree per net until every cluster is joined. pf prices overlaps.
function route(n, m, pf) {
  const groups = {};
  for (const it of nets[n]) (groups[it.cl] ??= []).push(it);
  let gs = Object.values(groups).map(cells);
  gs.sort((a, b) => b.size - a.size);
  const tree = new Set(gs.shift());
  const path = [];
  while (gs.length) {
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
        if (cl[cc] == gen || m.T[l][kk]) continue;
        const ng = g[c] + (d & 1 ? 1.414 : 1) * (S0[l][kk] + hist[l][kk]) * (1 + pf * occT[l][kk]) + turn * 1.5;
        if (st[cc] != gen || ng < g[cc] - 1e-4) {
          st[cc] = gen;
          g[cc] = ng;
          from[cc] = c;
          H.push(ng + h(kk), cc);
        }
      }
      if (!m.V[k] && !m.T[1 - l][k]) {
        const cc = (1 - l) * N + k;
        if (cl[cc] != gen) {
          const ng = g[c] + VC * (1 + histV[k]) * (1 + pf * occV[k]);
          if (st[cc] != gen || ng < g[cc] - 1e-4) {
            st[cc] = gen;
            g[cc] = ng;
            from[cc] = c;
            H.push(ng + h(k), cc);
          }
        }
      }
    }
    if (end < 0) return { path, fail: gs.length };
    const p = [];
    for (let c = end; c >= 0; c = from[c]) {
      p.push(c);
      tree.add(c);
    }
    path.push(p);
    const gi = tgt.get(end);
    gs[gi].forEach((c) => tree.add(c));
    gs.splice(gi, 1);
  }
  return { path, fail: 0 };
}
// Add (sgn 1) or remove (-1) the area this net's copper denies to other nets.
function occ(n, path, sgn) {
  const w = cls(n).w,
    c = isWide(n) ? WIDE : cls(n).c;
  const seen = [new Set(), new Set()],
    sv = new Set();
  const dT = disc(w / 2 + c + 0.125),
    dV = disc(w / 2 + c + 0.3),
    vT = disc(0.3 + c + 0.125),
    vV = disc(0.3 + c + 0.3);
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
  for (const l of [0, 1]) for (const k of seen[l]) occT[l][k] += sgn;
  for (const k of sv) occV[k] += sgn;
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
  const { w } = cls(n);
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
          segs.push({ net: n, via: xy(p[i] % N) });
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
// Clock, then +3V3, are routed first and then fixed. The rest negotiate: overlaps
// are allowed at first and get more expensive each pass until none are left.
const t0 = Date.now();
const first = todo.filter((n) => n.startsWith("HUB_CLK")).concat(todo.filter((n) => n == "+3V3"));
let bad = 0;
for (const n of first) {
  const r = route(n, masks(n), 0);
  bad += r.fail;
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
let pf = 0.3;
let left = 1;
for (let it = 0; it < 60; it++) {
  let fail = [];
  for (const n of rest) {
    if (it && P[n] && !conflicts(n, P[n], false) && it > 3) continue;
    if (P[n]) occ(n, P[n], -1);
    const r = route(n, M[n], pf);
    if (r.fail) fail.push(n + ":" + r.fail);
    P[n] = r.path;
    occ(n, r.path, 1);
  }
  let tot = 0;
  const cn = [];
  for (const n of rest) {
    const c = conflicts(n, P[n], true);
    tot += c;
    if (c) cn.push(n);
  }
  console.log(
    it,
    "conflict cells",
    tot,
    cn.slice(0, 8).join(","),
    fail.length ? "FAIL " + fail : "",
    ((Date.now() - t0) / 1000).toFixed(0) + "s",
  );
  left = tot + fail.length;
  if (!left) break;
  if (Date.now() - t0 > 50000) {
    console.log("TIME CAP");
    break;
  }
  pf = Math.min(pf * 1.4, 60);
}
for (const n of rest) emit(n, P[n]);
fs.writeFileSync(out, JSON.stringify(segs));
console.log("segs", segs.length, "vias", segs.filter((s) => s.via).length);
if (bad || left) {
  console.log("ROUTING INCOMPLETE");
  process.exit(1);
}
