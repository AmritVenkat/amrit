// Touge on the phone: a rider's full-face helmet with the emblem on the brow, two headlight eyes
// behind the visor, a red scarf in the wind and one glove. The same drawing as the laptop's
// robot (desktop/src/robot/face.rs), so keep the numbers in step.
"use strict";
(() => {
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

// ---- palette and poses (same values as face.rs) --------------------------------------

const GOLD = "#F5B82E", RED = "#D7141A", WHITE = "#F1ECE2", LAMP = "#FFE7BE", INKC = [6, 7, 9];
const GLOW = {
  idle: LAMP, listening: "#FF7A6B", thinking: "#CFE0EA", working: "#FF5A48",
  needs_you: GOLD, happy: "#FFFFFF", worried: "#FF9A3D", asleep: "#6A6E74",
};
// the Touge emblem, in a 1000 x 880 box
const MOUNTAIN = new Path2D("M507 52L502 49L498 49L493 52L355 284L645 284ZM8 867L8 875L15 880L253 880L255 849L261 818L272 790L288 763L308 740L331 720L357 704L383 694L551 639L555 635L555 628L551 623L518 608L494 591L473 569L454 540L444 512L439 488L439 400L286 400ZM984 880L989 879L992 875L993 871L992 866L714 400L561 400L562 469L567 484L578 494L615 509L643 529L665 554L681 584L687 606L689 622L690 645L687 662L681 684L674 699L666 714L652 732L630 751L606 766L425 835L416 842L409 853L407 863L407 880Z");
const ROAD = new Path2D("M701 300L299 300L249 384L456 384L454 481L459 508L466 529L480 552L497 572L522 592L562 611L569 620L572 632L568 645L558 653L381 711L360 721L340 733L313 758L293 784L280 814L271 850L269 880L391 880L391 861L394 847L403 833L415 823L599 751L625 735L647 713L662 687L672 659L674 628L669 599L657 571L636 544L608 523L569 507L560 500L552 490L546 469L544 384L751 384Z");
const POSE = {
  idle: [1.00, 1.00, 0.0, 0.0, 0.0], listening: [1.15, 1.05, 0.0, -0.2, 0.0],
  thinking: [0.55, 1.10, -0.5, -0.6, 0.0], working: [0.60, 1.10, 0.0, 0.3, 0.0],
  needs_you: [1.05, 1.00, 0.0, 0.0, 0.0], happy: [1.00, 1.00, 0.0, 0.0, 0.0],
  worried: [0.85, 0.95, 0.0, 0.3, 14.0], asleep: [0.00, 1.00, 0.0, 0.4, 0.0],
};
const BUSY = new Set(["thinking", "working"]);
const ARM = {                       // the glove: wrist, hand
  idle: [103, 113, 101, 101], listening: [108, 92, 103, 80], thinking: [94, 118, 84, 108],
  working: [104, 110, 94, 104], needs_you: [104, 98, 106, 84], happy: [102, 96, 107, 82],
  worried: [98, 114, 90, 104], asleep: [96, 118, 88, 117],
};
const STRIKE_S = 1.1, SHIELD_S = 1.4;
const TAU = Math.PI * 2, rad = (d) => d * Math.PI / 180;
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const rnd = (a, b) => a + Math.random() * (b - a);
const pick = (xs) => xs[Math.floor(Math.random() * xs.length)];

function hex(h) {
  h = h.replace("#", "");
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
}
function rgba(c, a = 1) {
  const [r, g, b] = Array.isArray(c) ? c : hex(c);
  return `rgba(${r | 0},${g | 0},${b | 0},${clamp(a)})`;
}
const mix = (a, b, t) => a.map((x, i) => x + (b[i] - x) * t);
// ---- drawing helpers -----------------------------------------------------------------

function pen(c, col, w, cap = "round") {
  c.strokeStyle = col; c.lineWidth = w; c.lineCap = cap; c.lineJoin = "round";
}
function ell(c, x, y, rx, ry) { c.beginPath(); c.ellipse(x, y, Math.max(0, rx), Math.max(0, ry), 0, 0, TAU); }
function line(c, a, b) { c.beginPath(); c.moveTo(a[0], a[1]); c.lineTo(b[0], b[1]); c.stroke(); }
function poly(c, pts, close = false) {
  c.beginPath();
  pts.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
  if (close) c.closePath();
}

function box(c, x, y, w, h, r) { c.beginPath(); c.roundRect(x, y, w, h, Math.min(r, w / 2, h / 2)); }

function emblem(c, size, mountain, road) {           // `size` wide, centred on 0,0
  c.save(); c.scale(size / 1000, size / 1000); c.translate(-500, -465);
  c.fillStyle = mountain; c.fill(MOUNTAIN); c.fillStyle = road; c.fill(ROAD);
  c.restore();
}

// A red mountain road with a dashed centre line, winding from a towards b.
function drawRoad(c, a, b, grow, alpha, width, bend) {
  if (alpha <= 0 || grow <= 0) return;
  const dx = b[0] - a[0], dy = b[1] - a[1], n = Math.hypot(dx, dy) || 1, pts = [];
  for (let i = 0; i <= 48; i++) {
    const u = i / 48 * Math.min(1, grow), off = bend * Math.sin(u * TAU * 1.5) * (1 - (2 * u - 1) ** 4);
    pts.push([a[0] + dx * u - dy / n * off, a[1] + dy * u + dx / n * off]);
  }
  poly(c, pts); pen(c, rgba(INKC, 0.55 * alpha), width * 1.35); c.stroke();
  pen(c, rgba(RED, alpha), width); c.stroke();
  pen(c, rgba(WHITE, 0.9 * alpha), width * 0.12, "butt"); c.setLineDash([width, width * 0.8]); c.stroke(); c.setLineDash([]);
}

// ---- the face ------------------------------------------------------------------------

class Spring {
  constructor(v, k = 170, d = 26) { this.value = this.target = v; this.vel = 0; this.k = k; this.d = d; }
  step(dt) { const a = this.k * (this.target - this.value) - this.d * this.vel; this.vel += a * dt; this.value += this.vel * dt; }
  get settled() { return Math.abs(this.target - this.value) < 0.002 && Math.abs(this.vel) < 0.01; }
}

class Face {
  constructor() {
    Object.assign(this, {
      mood: "idle", badge: 0, timerText: "", privacy: false, offline: false, hover: false,
      t: 0, blink: 0, blinkAt: 2.5, blinkStart: -9, glanceAt: 9, glance: [0, 0], glanceUntil: 0,
      nudgeAt: 0, sparkAt: 3, sparkUntil: -9, strikeT: -9, shieldT: -9, flareT: -9,
    });
    const [e, w, lx, ly, tilt] = POSE.idle;
    this.sp = {
      eye: new Spring(e), eye_w: new Spring(w), look_x: new Spring(lx, 120, 22),
      look_y: new Spring(ly, 120, 22), tilt: new Spring(tilt), bob: new Spring(0, 260, 16),
      busy: new Spring(0, 90, 19), squash: new Spring(0, 300, 18), wing: new Spring(0, 220, 14),
      guard: new Spring(0, 200, 22), orb: new Spring(0, 140, 20), hraise: new Spring(0, 160, 15),
      hrest: new Spring(0, 120, 20),
      hx: new Spring(101, 140, 20), hy: new Spring(101, 140, 20),
      ex: new Spring(103, 140, 20), ey: new Spring(113, 140, 20), wave: new Spring(0, 120, 18),
    };
    this.glow = hex(GLOW.idle);
  }

  setMood(m) {
    if (m === this.mood) return;
    this.mood = m;
    if (m === "happy" && !reduced) {
      this.sp.bob.vel = -300; this.sp.squash.vel = 6; this.sp.wing.vel = 9;
    }
    if (m === "needs_you") this.nudgeAt = this.t + 0.2;
  }

  strike() {
    this.flareT = this.t;
    if (reduced) return;
    this.strikeT = this.t;
    this.sp.wing.vel = 12; this.sp.squash.vel = -5; this.sp.hraise.vel = 16;
  }

  shield() { this.shieldT = this.t; }

  step(dt) {
    dt = Math.min(dt, 0.05);
    this.t += dt;
    let [e, w, lx, ly, tilt] = POSE[this.mood];
    const sp = this.sp, t = this.t;
    if ((this.mood === "idle" || this.mood === "needs_you") && !reduced) {
      if (t >= this.glanceAt) {
        this.glance = [pick([-0.8, 0.8, -0.5, 0.6]), rnd(-0.3, 0.3)];
        this.glanceUntil = t + rnd(0.9, 1.6);
        this.glanceAt = t + rnd(9, 16);
      }
      if (t < this.glanceUntil) [lx, ly] = this.glance;
    }
    if (BUSY.has(this.mood) && !reduced) lx = 0.75 * Math.sin(t * 2.4);
    if (this.mood !== "asleep") {
      if (t >= this.blinkAt) { this.blinkAt = t + rnd(3, 7); this.blinkStart = t; }
      const bt = t - this.blinkStart;
      this.blink = bt < 0.07 ? bt / 0.07 : bt < 0.19 ? Math.max(0, 1 - (bt - 0.07) / 0.12) : 0;
    }
    if (["idle", "listening", "needs_you"].includes(this.mood) && !reduced && !this.offline && t >= this.sparkAt) {
      this.sparkUntil = t + 0.22;
      this.sparkAt = t + rnd(2.5, 5.5);
    }
    if (this.mood === "needs_you" && !reduced && t >= this.nudgeAt) { sp.bob.vel = -150; this.nudgeAt = t + 6; }

    const guarding = t - this.shieldT < SHIELD_S;
    sp.eye.target = e * (guarding && this.mood !== "asleep" ? 0.55 : 1);
    sp.eye_w.target = w * (guarding ? 1.15 : 1);
    sp.tilt.target = tilt;
    sp.look_x.target = lx; sp.look_y.target = ly;
    sp.busy.target = BUSY.has(this.mood) && !this.offline ? 1 : 0;
    sp.wing.target = this.mood === "happy" ? 0.8 : 0;
    sp.guard.target = guarding ? 1 : 0;
    sp.orb.target = this.hover && !reduced && !this.offline ? 1 : 0;
    sp.bob.target = sp.squash.target = sp.hraise.target = 0;
    sp.hrest.target = this.mood === "asleep" || this.offline ? 1 : 0;
    const arm = ARM[this.offline ? "asleep" : this.mood];
    [sp.ex.target, sp.ey.target, sp.hx.target, sp.hy.target] = arm;
    const waving = (this.mood === "happy" || (this.mood === "needs_you" && (((t - this.nudgeAt) % 6) + 6) % 6 > 4.4)) && !reduced;
    sp.wave.target = waving && !this.offline ? 1 : 0;
    const springs = Object.values(sp);
    for (const s of springs) s.step(dt);
    this.glow = mix(this.glow, hex(GLOW[this.offline ? "asleep" : this.mood]), Math.min(1, dt * 8));

    return (!springs.every((s) => s.settled) || this.blink > 0 || BUSY.has(this.mood)
      || this.mood === "listening" || t < this.glanceUntil + 0.5 || t < this.sparkUntil
      || t - this.strikeT < STRIKE_S || guarding || t - this.flareT < 0.6
      || sp.orb.value > 0.01 || sp.wave.value > 0.02);
  }

  paint(c, w, h) {
    const sp = this.sp, s = Math.min(w / 120, h / 128);
    c.save();
    c.translate((w - 120 * s) / 2, (h - 128 * s) / 2);
    c.scale(s, s);
    const breathe = reduced ? 0 : (this.mood === "asleep" ? 1 : 1.5)
      * Math.sin(this.t * TAU / (this.mood === "asleep" ? 6 : 4));
    const bob = sp.bob.value * 0.1;
    const cx = 60, cy = 64 + bob + breathe, since = this.t - this.strikeT;

    if (since >= 0 && since < 0.5) {                     // strike flash behind it
      const fa = 1 - since / 0.5, g = c.createRadialGradient(cx, cy - 10, 0, cx, cy - 10, 70);
      g.addColorStop(0, rgba(LAMP, 0.5 * fa)); g.addColorStop(0.5, rgba(RED, 0.2 * fa)); g.addColorStop(1, rgba(RED, 0));
      c.fillStyle = g; ell(c, cx, cy - 10, 70, 66); c.fill();
    }
    const g = c.createRadialGradient(cx, cy, 0, cx, cy, 56);
    g.addColorStop(0, rgba(this.glow, this.mood !== "asleep" ? 0.24 : 0.08)); g.addColorStop(1, rgba(this.glow, 0));
    c.fillStyle = g; ell(c, cx, cy, 56, 52); c.fill();

    const busy = clamp(sp.busy.value), orb = clamp(sp.orb.value), rest = clamp(sp.hrest.value);
    this.contours(c, cx, cy, busy);
    if (busy > 0.01) this.roadRing(c, cx, cy, busy, true);
    if (orb > 0.01) this.orb(c, cx, cy, orb, true);
    this.rider(c, bob + breathe, rest);
    if (busy > 0.01) {
      this.roadRing(c, cx, cy, busy, false);
      if (this.mood === "thinking" && !reduced) this.lights(c, cx, cy, busy);
    }
    if (orb > 0.01) this.orb(c, cx, cy, orb, false);
    if (since >= 0 && since < STRIKE_S) this.strikeRoad(c, since);
    if (this.t - this.shieldT < SHIELD_S) this.shieldSign(c, cx, cy, (this.t - this.shieldT) / SHIELD_S);
    if (this.privacy) { c.fillStyle = GOLD; ell(c, 16, 118, 2.6, 2.6); c.fill(); }   // local-only mode
    if (this.mood === "asleep") this.zzz(c, cx, cy);
    if (this.badge) this.badgeDot(c, this.badge);
    if (this.timerText) this.pill(c, this.timerText);
    c.restore();
  }

  contour(q, a) {                                    // how far contour line q lies from the centre
    const turn = reduced ? 0 : this.t * 0.12;
    return (30 + q * 6.5) * (1 + (0.03 + 0.012 * q) * Math.sin(a * 3 + turn + q * 0.4) + 0.014 * q * Math.sin(a * 2 - turn + 1.3));
  }

  contours(c, cx, cy, busy) {                        // the mountain behind it, as on a survey map
    const a = this.offline ? 0.10 : 0.20 + 0.08 * busy;
    for (let q = 1; q < 5; q++) {
      const pts = [];
      for (let i = 0; i < 36; i++) { const g = i * TAU / 36, r = this.contour(q, g); pts.push([cx + r * Math.cos(g), cy + r * Math.sin(g)]); }
      poly(c, pts, true);
      pen(c, rgba(WHITE, q === 2 ? a * 1.5 : a), q === 2 ? 1 : 0.7, "butt"); c.stroke();
    }
  }

  sway() {
    if (reduced) return 0;
    if (this.mood === "working") return 9 * Math.sin(this.t * 1.9);   // leaning into one corner after the next
    if (this.mood === "asleep" || this.offline) return 5 + 1.2 * Math.sin(this.t * 0.8);
    return 2 * Math.sin(this.t * 1.25) + 2.5 * this.sp.orb.value * Math.sin(this.t * 2.6);
  }

  freeHand() {
    const sp = this.sp;
    let e = [sp.ex.value, sp.ey.value], h = [sp.hx.value, sp.hy.value];
    const w = clamp(sp.wave.value);
    if (w > 0.01) {
      const ang = rad(-88 + 26 * Math.sin(this.t * 9));
      const wh = [e[0] + 14 * Math.cos(ang), e[1] + 14 * Math.sin(ang)];
      h = [h[0] + (wh[0] - h[0]) * w, h[1] + (wh[1] - h[1]) * w];
    }
    const r = clamp(sp.hraise.value);
    if (r > 0.01) {                                   // points up: here comes the road
      e = [e[0] + (102 - e[0]) * r, e[1] + (72 - e[1]) * r];
      h = [h[0] + (108 - h[0]) * r, h[1] + (58 - h[1]) * r];
    }
    return [e, h];
  }

  shade(col) { const d = this.offline ? 0.55 : 1; return rgba(hex(col).map((x) => x * d)); }
  rim(a) { return rgba(mix(hex(WHITE), this.glow, 0.45), a * (this.offline ? 0.55 : 1)); }

  rider(c, oy, rest) {
    const sq = this.sp.squash.value * 0.03;
    c.save();
    c.translate(60, 98 + oy + 3 * rest); c.rotate(rad(this.sway())); c.scale(1 + sq, 1 - sq); c.translate(0, -36);
    this.scarf(c, rest);
    this.helmet(c);
    c.restore();
    c.save(); c.translate(0, oy); this.glove(c); c.restore();
  }

  scarf(c, rest) {                                   // streams back when busy, hangs when asleep
    const sp = this.sp;
    const wind = (reduced ? 0.3 : 0.35 + 0.65 * clamp(sp.busy.value) + 0.4 * Math.max(0, sp.wing.value)) * (1 - 0.8 * rest);
    for (const [k, len, w, tone] of [[1, 34, 7.5, "#8F0C11"], [0, 40, 8.5, RED]]) {
      let dx = -(0.35 + 0.65 * wind), dy = 0.75 - 0.6 * wind + k * 0.16;
      const n = Math.hypot(dx, dy), up = [], low = [];
      dx /= n; dy /= n;
      for (let i = 0; i <= 8; i++) {
        const u = i / 8, wave = reduced ? 0 : Math.sin(u * 5 - this.t * (4 + 7 * wind) + k * 1.7) * 4.5 * u;
        const x = -12 + dx * len * u - dy * wave, y = 33 + dy * len * u + dx * wave, half = w * (0.42 + 0.2 * u);
        up.push([x + dy * half, y - dx * half]); low.unshift([x - dy * half, y + dx * half]);
      }
      poly(c, up.concat(low), true); pen(c, rgba(INKC), 2.4); c.stroke(); c.fillStyle = this.shade(tone); c.fill();
    }
    box(c, -23, 27, 46, 13, 6.5); pen(c, rgba(INKC), 2.6); c.stroke(); c.fillStyle = this.shade(RED); c.fill();
    c.beginPath(); c.moveTo(-17, 36); c.quadraticCurveTo(2, 39.5, 18, 34.5); pen(c, this.shade("#8F0C11"), 1.4); c.stroke();
  }

  helmet(c) {
    const lx = this.sp.look_x.value, ly = this.sp.look_y.value, ink = rgba(INKC);
    const shell = new Path2D("M0-37C23-37 37-22 37 0C37 14 34 24 24 31Q14 36 0 36Q-14 36-24 31C-34 24-37 14-37 0C-37-22-23-37 0-37Z");
    pen(c, this.rim(0.55), 5); c.stroke(shell);      // edge light, so black reads on black
    pen(c, ink, 3.2); c.stroke(shell);
    const g = c.createRadialGradient(-13 + lx * 3, -24, 0, -13 + lx * 3, -24, 72);
    g.addColorStop(0, this.shade("#5C626A")); g.addColorStop(0.3, this.shade("#2C3036")); g.addColorStop(1, this.shade("#0E1013"));
    c.fillStyle = g; c.fill(shell);
    c.save(); c.clip(shell);
    for (const s of [-1, 1]) {                       // racing-red jaw, white pinstripe over it
      poly(c, [[s * 40, 4], [s * 27, 17], [s * 11, 21], [s * 7, 38], [s * 40, 38]], true); c.fillStyle = this.shade(RED); c.fill();
      poly(c, [[s * 40, 1], [s * 27, 14.5], [s * 9, 18.8]]); pen(c, this.shade(WHITE), 1.3); c.stroke();
    }
    pen(c, ink, 1.9); for (const y of [25, 29]) line(c, [-4.5, y], [4.5, y]);   // chin vents
    c.restore();
    c.save(); c.translate(lx * 2.4, -26 + ly); emblem(c, 19, this.shade(WHITE), this.shade(RED)); c.restore();
    const visor = new Path2D("M-28-12Q0-18 28-12C33-6 33 4 28 10Q17 15 0 15Q-17 15-28 10C-33 4-33-6-28-12Z");
    pen(c, this.shade("#5A5F66"), 3); c.stroke(visor);
    const v = c.createLinearGradient(0, -16, 0, 15);
    v.addColorStop(0, "rgb(24,27,32)"); v.addColorStop(0.5, "rgb(7,8,10)"); v.addColorStop(1, "rgb(30,10,12)");
    c.fillStyle = v; c.fill(visor);
    c.save(); c.clip(visor);
    c.fillStyle = "rgba(255,255,255,.06)"; poly(c, [[-27, -20], [-15, -20], [-25, 18], [-37, 18]], true); c.fill();
    c.fillStyle = "rgba(255,255,255,.05)"; poly(c, [[-11, -20], [-8, -20], [-18, 18], [-21, 18]], true); c.fill();
    this.eyes(c, lx * 6, -1 + ly * 3);
    c.restore();
    for (const s of [-1, 1]) { ell(c, s * 33.5, -1, 2.6, 2.6); c.fillStyle = this.shade("#7D838B"); c.fill(); pen(c, ink, 0.9); c.stroke(); }
  }

  eyes(c, cx, cy) {                                  // two headlights
    const sp = this.sp, open = Math.max(0, sp.eye.value * (1 - this.blink)), ew = 8.6 * sp.eye_w.value;
    const col = this.offline ? [120, 124, 130] : this.t - this.flareT < 0.6 ? [255, 255, 255] : this.glow;
    const glint = this.t < this.sparkUntil;
    for (const side of [-1, 1]) {
      c.save();
      c.translate(cx + side * 11.5, cy);
      c.rotate(rad(side * (sp.tilt.value + 12 * sp.guard.value + 9 * sp.busy.value)));
      if (this.mood === "happy") {
        c.beginPath(); c.moveTo(-5.5, 3); c.quadraticCurveTo(0, -6.5, 5.5, 3);
        pen(c, rgba(col, 0.35), 6); c.stroke(); pen(c, rgba(col), 3); c.stroke();
      } else if (open < 0.12) {
        pen(c, rgba(col, 0.85), 2); line(c, [-5, 2], [5, 2]);
      } else {
        const h = 15 * open, halo = c.createRadialGradient(0, 0, 0, 0, 0, ew * 1.5), g = c.createLinearGradient(0, -h / 2, 0, h / 2);
        halo.addColorStop(0, rgba(col, 0.45)); halo.addColorStop(1, rgba(col, 0));
        ell(c, 0, 0, ew * 1.5, h * 0.95); c.fillStyle = halo; c.fill();
        g.addColorStop(0, "#fff"); g.addColorStop(1, rgba(col));
        box(c, -ew / 2, -h / 2, ew, h, 4); c.fillStyle = g; c.fill();
      }
      if (glint && side > 0) {
        const k = 1 - Math.abs((this.sparkUntil - this.t) / 0.22 * 2 - 1), gx = ew / 2 - 1;
        pen(c, `rgba(255,255,255,${k})`, 1);
        line(c, [gx - 4 * k, -5], [gx + 4 * k, -5]); line(c, [gx, -5 - 4 * k], [gx, -5 + 4 * k]);
      }
      c.restore();
    }
  }

  glove(c) {
    const [e, h] = this.freeHand(), ink = rgba(INKC), rim = this.rim(0.5), skin = this.shade("#343940");
    c.save(); c.translate(h[0], h[1]); c.rotate(Math.atan2(h[1] - e[1], h[0] - e[0]) + Math.PI / 2);   // fingers point up
    const point = this.sp.hraise.value > 0.35;
    const fingers = [-4.2, -1.4, 1.4, 4.2].map((x, i) => [[x, -1], [x * 1.25, -(point && i > 1 ? 3.5 : [8, 9.6, 9.2, 7.4][i])]]);
    fingers.push([[-4, 3], [-8.6, -0.6]]);
    const palm = () => box(c, -6.2, -3.5, 12.4, 11.5, 4.5);
    pen(c, rim, 6); for (const [a, b] of fingers) line(c, a, b); palm(); pen(c, rim, 3.4); c.stroke();
    pen(c, ink, 4.4); for (const [a, b] of fingers) line(c, a, b); palm(); pen(c, ink, 1.8); c.stroke();
    pen(c, skin, 2.9); for (const [a, b] of fingers) line(c, a, b); palm(); c.fillStyle = skin; c.fill();
    box(c, -4, -1.8, 8, 3.4, 1.6); c.fillStyle = this.shade(WHITE); c.fill();                          // knuckle guard
    box(c, -7, 7, 14, 6, 2.2); pen(c, ink, 1.8); c.stroke(); c.fillStyle = this.shade(RED); c.fill();
    c.restore();
  }

  roadRing(c, cx, cy, busy, back) {                  // busy: a road round it, far side then near side
    const rx = 54, ry = 15, ang = reduced ? 35 : (this.t * (this.mood === "working" ? 300 : 160)) % 360;
    c.save(); c.translate(cx, cy + 22); c.rotate(rad(-8));
    c.beginPath(); c.ellipse(0, 0, rx, ry, 0, back ? Math.PI : 0, back ? TAU : Math.PI);
    pen(c, `rgba(44,48,53,${0.95 * busy})`, 6.4, "butt"); c.stroke();
    pen(c, rgba(WHITE, 0.7 * busy), 0.9, "butt"); c.setLineDash([5, 4]); c.lineDashOffset = reduced ? 0 : this.t * 40; c.stroke(); c.setLineDash([]);
    const at = (d) => [rx * Math.cos(rad(d)), ry * Math.sin(rad(d))];
    for (let i = 0; i < 22; i++) {
      const p = at(ang - i * 6), q = at(ang - (i + 1) * 6);
      if ((p[1] + q[1] < 0) === back) { pen(c, rgba("#FF2A26", busy * (1 - i / 22)), 2.6); line(c, p, q); }
    }
    const hp = at(ang);
    if ((hp[1] < 0) === back) {
      c.fillStyle = rgba(LAMP, 0.35 * busy); ell(c, hp[0], hp[1], 6.5, 6.5); c.fill();
      c.fillStyle = `rgba(255,255,255,${busy})`; ell(c, hp[0], hp[1], 2.6, 2.6); c.fill();
    }
    c.restore();
  }

  lights(c, cx, cy, busy) {                          // thinking: headlights run along the contours
    for (let q = 1; q < 5; q++) {
      const dir = q % 2 ? 1 : -1, head = dir * this.t * (2 - q * 0.2) + q * 2.1;
      const at = (a) => { const r = this.contour(q, a); return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; };
      for (let i = 0; i < 7; i++) { const a = head - dir * i * 0.07; pen(c, rgba(RED, busy * (1 - i / 7)), 1.8); line(c, at(a), at(a - dir * 0.07)); }
      const p = at(head); c.fillStyle = rgba(LAMP, busy); ell(c, p[0], p[1], 1.9, 1.9); c.fill();
    }
  }

  orb(c, cx, cy, orb, back) {                        // pointed at: one headlight circles it
    for (let i = 6; i >= 0; i--) {
      const a = this.t * 5 - i * 0.14, x = 50 * Math.cos(a), y = 12 * Math.sin(a);
      if ((y < 0) !== back) continue;
      const px = cx + x, py = cy + 24 + y;
      if (i) { c.fillStyle = rgba("#FF2A26", (1 - i / 7) * orb); ell(c, px, py, 2.2 - i * 0.22, 2.2 - i * 0.22); c.fill(); continue; }
      c.fillStyle = rgba(LAMP, 0.3 * orb); ell(c, px, py, 7, 7); c.fill();
      c.fillStyle = `rgba(255,255,255,${orb})`; ell(c, px, py, 2.6, 2.6); c.fill();
    }
  }

  strikeRoad(c, since) {                             // a task finished: a road runs out and plants a sign
    const start = this.freeHand()[1], end = [112, 12], grow = Math.min(1, since / 0.22);
    const fade = since < 0.7 ? 1 : Math.max(0, 1 - (since - 0.7) / (STRIKE_S - 0.7));
    drawRoad(c, start, end, grow, fade, 5, 6);
    const k = clamp((since - 0.2) / 0.16) * 11;
    if (k <= 0 || fade <= 0) return;
    c.save(); c.translate(end[0], end[1]); c.globalAlpha = fade;
    poly(c, [[0, -k], [k, 0], [0, k], [-k, 0]], true); pen(c, rgba(INKC), k * 0.22); c.stroke(); c.fillStyle = GOLD; c.fill();
    emblem(c, k * 0.95, rgba(INKC), rgba(INKC));
    c.restore();
  }

  shieldSign(c, cx, cy, f) {                         // a warning sign opens round it: it asked first
    let r = 58, a = 0.6 * (1 - f);
    if (!reduced) { r = 46 + 16 * (1 - (1 - f) ** 3); a = (1 - f) ** 1.5; }
    const sign = (k) => poly(c, [[cx, cy - r * k], [cx + r * k, cy], [cx, cy + r * k], [cx - r * k, cy]], true);
    sign(1); c.fillStyle = rgba(GOLD, 0.1 * a); c.fill(); pen(c, rgba(GOLD, 0.95 * a), 3); c.stroke();
    sign(0.9); pen(c, rgba(GOLD, 0.5 * a), 1); c.stroke();
  }

  zzz(c, cx, cy) {
    for (let i = 0; i < 3; i++) {
      const ph = (this.t * (reduced ? 0 : 0.3) + i / 3) % 1;
      c.font = `600 ${((7 + 4 * ph) | 0) * 1.333}px "Segoe UI Variable Display", "Segoe UI"`;
      c.fillStyle = `rgba(176,172,163,${0.9 * (1 - ph)})`;
      c.fillText("z", cx + 32 + 10 * ph, cy - 32 - 22 * ph);
    }
  }

  badgeDot(c, n) {
    const txt = n < 100 ? String(n) : "99", wd = txt.length === 1 ? 18 : 24;
    c.beginPath(); c.roundRect(98 - wd / 2, 18, wd, 18, 9);
    c.fillStyle = GOLD; c.fill(); pen(c, "rgb(18,20,23)", 2); c.stroke();
    c.font = '600 10.7px "Segoe UI Variable Text", "Segoe UI"';
    c.fillStyle = "rgb(40,26,0)"; c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText(txt, 98, 27.5);
    c.textAlign = "start"; c.textBaseline = "alphabetic";
  }

  pill(c, text) {
    c.beginPath(); c.roundRect(2, 108, 42, 18, 9);
    c.fillStyle = "rgba(18,20,23,.94)"; c.fill(); pen(c, rgba(WHITE, 0.25), 1); c.stroke();
    c.font = '600 10.7px "Segoe UI Variable Text", "Segoe UI"';
    c.fillStyle = WHITE; c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText(text, 23, 117.5);
    c.textAlign = "start"; c.textBaseline = "alphabetic";
  }
}

// Draws on a canvas while visible: 30 fps moving, 12 fps at rest, 6 fps asleep. With reduced
// motion the springs jump to their pose and it repaints only when something changes.
window.AmritRobot = (canvas) => {
  const face = new Face(), ctx = canvas.getContext("2d");
  let timer = 0, last = 0, running = false;
  function draw() {
    const dpr = window.devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    face.paint(ctx, w, h);
  }
  function tick() {
    if (!running) return;
    const now = performance.now() / 1000, moving = face.step(Math.min(now - last, 0.05));
    last = now;
    draw();
    timer = setTimeout(tick, face.mood === "asleep" ? 166 : moving ? 33 : 83);
  }
  function still() {
    for (let i = 0; i < 120; i++) face.step(0.05);
    face.blink = 0;
    draw();
  }
  return {
    set(mood, opts = {}) {
      face.setMood(mood);
      Object.assign(face, opts);
      if (running && reduced) still();
    },
    strike() { face.strike(); if (running && reduced) still(); },
    shield() { face.shield(); if (running && reduced) still(); },
    start() {
      if (running) return;
      running = true;
      if (reduced) { still(); return; }
      last = performance.now() / 1000;
      tick();
    },
    stop() { running = false; clearTimeout(timer); },
  };
};
})();
