// The character on the phone: a helmet, one hand, and a ring that shows how busy it is. The same
// drawing as the laptop's robot (desktop/src/robot/face.rs), so keep the numbers in step. Who it is,
// with the plates and the colours, comes from helmet.js.
"use strict";
(() => {
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

// ---- the character and its poses (same values as face.rs) --------------------------------------

let H, GLOW;
function wear() {
  H = window.Hero.now;
  GLOW = Object.fromEntries(["idle", "listening", "thinking", "working", "needs_you", "happy", "worried", "asleep"].map((m, i) => [m, H.glow[i]]));
}
wear();
const POSE = {
  idle: [1.00, 1.00, 0.0, 0.0, 0.0], listening: [1.15, 1.05, 0.0, -0.2, 0.0],
  thinking: [0.55, 1.10, -0.5, -0.6, 0.0], working: [0.60, 1.10, 0.0, 0.3, 0.0],
  needs_you: [1.05, 1.00, 0.0, 0.0, 0.0], happy: [1.00, 1.00, 0.0, 0.0, 0.0],
  worried: [0.85, 0.95, 0.0, 0.3, 14.0], asleep: [0.00, 1.00, 0.0, 0.4, 0.0],
};
const BUSY = new Set(["thinking", "working"]);
const ARM = {                       // the hand: wrist, fingers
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

// What the character sends out when something is finished, from a towards b (grow 0..1 of the way).
// It may swing `bend` to each side; `t` moves the lightning. The same as `throw` in face.rs.
function send(c, a, b, grow, alpha, width, bend, t) {
  if (alpha <= 0 || grow <= 0) return;
  grow = Math.min(1, grow);
  const dx = b[0] - a[0], dy = b[1] - a[1], n = Math.hypot(dx, dy) || 1;
  const at = (u, off) => [a[0] + dx * u - dy / n * off, a[1] + dy * u + dx / n * off];
  const draw = (pts, col, a_, w, cap) => { poly(c, pts); pen(c, rgba(col, a_ * alpha), w, cap); c.stroke(); };
  if (H.shot === "road") {                           // slate between two lit edges, with a dashed centre line
    const pts = Array.from({ length: 49 }, (_, i) => { const u = i / 48 * grow; return at(u, bend * Math.sin(u * TAU * 1.5) * (1 - (2 * u - 1) ** 4)); });
    draw(pts, H.ink, 0.55, width * 1.35); draw(pts, H.accent, 1, width); draw(pts, "#1B262D", 1, width * 0.7);
    c.setLineDash([width, width * 0.8]); draw(pts, H.light, 0.9, width * 0.12, "butt"); c.setLineDash([]);
  } else if (H.shot === "web") {                     // a thread that snaps tight, two finer ones wound round it
    const strand = (amp, turns) => Array.from({ length: 33 }, (_, i) => { const u = i / 32; return at(u * grow, bend * (1 - grow) * Math.sin(u * Math.PI) + amp * Math.sin(u * Math.PI * turns)); });
    const mid = strand(0, 1);
    draw(mid, H.ink, 0.4, width * 0.75); draw(mid, H.accent, 0.55, width * 0.5); draw(mid, H.light, 1, width * 0.24);
    for (const side of [-1, 1]) draw(strand(side * width * 0.42, 9), H.light, 0.75, width * 0.1);
  } else {                                           // lightning: a new crooked path a few times a second, two forks
    let seed = ((t * 9 | 0) + 3) * 48271 % 2147483647;
    const rand = () => (seed = seed * 16807 % 2147483647) / 2147483647, pts = [a], forks = [], steps = 9;
    for (let i = 1; i <= steps && i / steps <= grow + 0.001; i++) pts.push(i === steps ? b : at(i / steps, (rand() * 1.1 - 0.55) * bend));
    for (const k of [3, 6]) if (k + 1 < pts.length) {
      const side = rand() < 0.5 ? -1 : 1, u = k / steps;
      forks.push([pts[k], at(u + 0.08, side * bend * 0.6), at(u + 0.13, side * bend * 0.95)]);
    }
    for (const [col, a_, k] of [[H.ink, 0.35, 1], [H.accent, 0.45, 0.72], [H.accent, 1, 0.36], ["#FFFFFF", 1, 0.16]]) {
      draw(pts, col, a_, width * k);
      for (const f of forks) draw(f, col, a_, width * k * 0.55);
    }
  }
}

function sign(c, x, y, r, alpha) {                   // the sign planted at the end of it, with the character's mark
  if (alpha <= 0 || r <= 0) return;
  c.save(); c.translate(x, y); c.scale(r, r); c.globalAlpha = alpha;
  pen(c, rgba(H.ink), 0.22); c.stroke(H.SIGN);
  c.fillStyle = H.shot === "web" ? H.light : H.warm; c.fill(H.SIGN);
  c.save(); c.scale(0.84, 0.84); c.lineWidth = 0.06; c.stroke(H.SIGN); c.restore();
  const k = (H.shot === "road" ? 0.95 : 1.15) / 1000;
  c.scale(k, k); c.translate(-500, -500); c.fillStyle = rgba(H.ink); c.fill(H.MARK);
  c.restore();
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
      busy: new Spring(0, 90, 19), squash: new Spring(0, 300, 18),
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
      this.sp.bob.vel = -300; this.sp.squash.vel = 6;
    }
    if (m === "needs_you") this.nudgeAt = this.t + 0.2;
  }

  strike() {
    this.flareT = this.t;
    if (reduced) return;
    this.strikeT = this.t;
    this.sp.squash.vel = -5; this.sp.hraise.vel = 16;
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
      g.addColorStop(0, rgba(H.light, 0.45 * fa)); g.addColorStop(0.5, rgba(H.accent, 0.2 * fa)); g.addColorStop(1, rgba(H.accent, 0));
      c.fillStyle = g; ell(c, cx, cy - 10, 70, 66); c.fill();
    }
    const g = c.createRadialGradient(cx, cy, 0, cx, cy, 56);
    g.addColorStop(0, rgba(this.glow, this.mood !== "asleep" ? 0.24 : 0.08)); g.addColorStop(1, rgba(this.glow, 0));
    c.fillStyle = g; ell(c, cx, cy, 56, 52); c.fill();

    const busy = clamp(sp.busy.value), orb = clamp(sp.orb.value), rest = clamp(sp.hrest.value);
    this.ring(c, cx, cy, busy);
    if (orb > 0.01) this.orb(c, cx, cy, orb, true);
    this.pilot(c, bob + breathe, rest);
    if (orb > 0.01) this.orb(c, cx, cy, orb, false);
    if (since >= 0 && since < STRIKE_S) this.strikeShot(c, since);
    if (this.t - this.shieldT < SHIELD_S) this.shieldSign(c, cx, cy, (this.t - this.shieldT) / SHIELD_S);
    if (this.privacy) { c.fillStyle = H.warm; ell(c, 16, 118, 2.6, 2.6); c.fill(); }   // local-only mode
    if (this.mood === "asleep") this.zzz(c, cx, cy);
    if (this.badge) this.badgeDot(c, this.badge);
    if (this.timerText) this.pill(c, this.timerText);
    c.restore();
  }

  // Two arcs that turn faster the busier it is. Thinking runs a wave of ticks round the ring,
  // working sends a light round the rim.
  ring(c, cx, cy, busy) {
    const d = this.offline ? 0.55 : 1, t = reduced ? 0 : this.t;
    const arc = (r, from, sweep) => { c.beginPath(); c.arc(cx, cy, r, rad(Math.min(from, from + sweep)), rad(Math.max(from, from + sweep))); };
    ell(c, cx, cy, 44, 44); c.fillStyle = rgba(H.slate, 0.62); c.fill(); pen(c, rgba(H.steel, 0.6 * d), 0.8, "butt"); c.stroke();
    c.save(); c.translate(cx, cy);
    for (const row of H.back) H.shapes(c, [row], (col) => rgba(col, 0.7 * d * (row[1] ? 0.6 : 1)));
    c.restore();
    const turn = t * (10 + 80 * busy);
    pen(c, rgba(this.glow, (0.55 + 0.4 * busy) * d), 1.8, "butt");
    for (const k of [0, 180]) { arc(47.5, turn + k + 200, 50 + 30 * busy); c.stroke(); }
    if (busy < 0.01) return;
    if (this.mood === "thinking") {
      for (let i = 0; i < 36; i++) {
        const a = rad(i * 10), wave = 0.5 + 0.5 * Math.sin(a * 3 - t * 5), r1 = 51 + 4 * wave;
        pen(c, rgba(this.glow, busy * (0.2 + 0.7 * wave)), 1.3, "butt");
        line(c, [cx + 50.5 * Math.cos(a), cy + 50.5 * Math.sin(a)], [cx + r1 * Math.cos(a), cy + r1 * Math.sin(a)]);
      }
    } else {
      const head = reduced ? 35 : this.t * 300, a = rad(head);
      for (let i = 0; i < 8; i++) { pen(c, rgba(H.warm, busy * (1 - i / 8)), 2.4, "butt"); arc(52.5, head - i * 12, -12.5); c.stroke(); }
      ell(c, cx + 52.5 * Math.cos(a), cy + 52.5 * Math.sin(a), 2.4, 2.4); c.fillStyle = `rgba(255,255,255,${busy})`; c.fill();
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
    if (r > 0.01) {                                   // points up: here it comes
      e = [e[0] + (102 - e[0]) * r, e[1] + (72 - e[1]) * r];
      h = [h[0] + (108 - h[0]) * r, h[1] + (58 - h[1]) * r];
    }
    return [e, h];
  }

  shade(col) { const d = this.offline ? 0.55 : 1; return rgba(hex(col).map((x) => x * d)); }
  rim(a) { return rgba(mix(hex(H.light), this.glow, 0.45), a * (this.offline ? 0.55 : 1)); }

  pilot(c, oy, rest) {
    const sq = this.sp.squash.value * 0.03;
    c.save();
    c.translate(60, 98 + oy + 3 * rest); c.rotate(rad(this.sway())); c.scale(1 + sq, 1 - sq); c.translate(0, -35);
    this.helmet(c);
    c.restore();
    c.save(); c.translate(0, oy); this.gauntlet(c); c.restore();
  }

  helmet(c) {
    const lx = this.sp.look_x.value, ly = this.sp.look_y.value, tone = (x) => this.shade(x);
    pen(c, this.rim(0.5), 3); c.stroke(H.EDGE);      // edge light
    H.draw(c, 0, H.GLASS - 1, tone);
    const v = c.createLinearGradient(0, -5, 0, 13);
    v.addColorStop(0, H.glass[0]); v.addColorStop(1, tone(H.glass[1]));
    c.fillStyle = v; c.fill(H.VISOR);
    this.eyes(c, lx * 2.4, ly * 1.6);
    H.draw(c, H.GLASS + 1, H.PARTS, tone);
  }

  eyes(c, dx, dy) {
    const sp = this.sp, open = Math.max(0, sp.eye.value * (1 - this.blink));
    const col = this.offline ? [120, 130, 137] : this.t - this.flareT < 0.6 ? [255, 255, 255] : this.glow;
    const awake = !this.offline && this.mood !== "asleep", glint = this.t < this.sparkUntil, [ex, ey] = H.eye_at;
    for (const side of [-1, 1]) {
      c.save();
      c.scale(-side, 1);                             // the shapes are drawn for the left eye
      pen(c, rgba(awake ? H.hud_pen[0] : H.steel, awake ? 0.95 : 0.35), H.hud_pen[1], "butt"); c.stroke(H.HUD);
      c.translate(ex - side * dx, ey + dy);
      c.rotate(rad(-sp.tilt.value + 6 * sp.guard.value));
      if (this.mood === "happy") {
        poly(c, [[-5, 2.2], [0, -2.8], [5, 2.2]]);
        pen(c, rgba(col, 0.35), 5); c.stroke(); pen(c, rgba(col), 2.4); c.stroke();
      } else if (open < 0.12) {
        pen(c, rgba(col, 0.85), 1.5); line(c, [-4.6, 0], [4.6, 1.6]);
      } else {
        const halo = c.createRadialGradient(0, 0, 0, 0, 0, 9);
        halo.addColorStop(0, rgba(col, 0.55)); halo.addColorStop(1, rgba(col, 0));
        ell(c, 0, 0, 9, 6.5); c.fillStyle = halo; c.fill();
        for (const [k, tone] of [[1, col], [0.55, mix(col, [255, 255, 255], 0.75)]]) {
          c.save(); c.scale(k * sp.eye_w.value, k * open * 1.12); c.translate(-ex, -ey);
          c.fillStyle = rgba(tone); c.fill(H.EYE); c.restore();
        }
      }
      if (glint && side > 0) {
        const k = 1 - Math.abs((this.sparkUntil - this.t) / 0.22 * 2 - 1);
        pen(c, `rgba(255,255,255,${k})`, 0.9);
        line(c, [-4 - 4 * k, -2], [-4 + 4 * k, -2]); line(c, [-4, -2 - 4 * k], [-4, -2 + 4 * k]);
      }
      c.restore();
    }
  }

  gauntlet(c) {                                      // fingers, a plate over the back, a lit cuff, and what it holds
    const [e, h] = this.freeHand(), ink = rgba(H.ink);
    const tone = (col) => (col === "glow" ? rgba(this.glow, this.offline ? 0.55 : 1) : this.shade(col));
    c.save(); c.translate(h[0], h[1]); c.rotate(Math.atan2(h[1] - e[1], h[0] - e[0]) + Math.PI / 2);   // fingers point up
    const point = this.sp.hraise.value > 0.35;
    const fingers = [-4.2, -1.4, 1.4, 4.2].map((x, i) => [[x, -1], [x * 1.25, -(point && i > 1 ? 3.5 : H.fingers[i])]]);
    fingers.push([[-4, 3], [-8.6, -0.6]]);
    const palm = () => poly(c, [[-6.4, -3], [6.4, -3], [6.8, 3.6], [4.2, 8], [-4.2, 8], [-6.8, 3.6]], true);
    H.shapes(c, H.behind, tone);
    for (const [col, wide, edge] of [[this.rim(0.5), 5.8, 3.2], [ink, 4.4, 1.9], [this.shade(H.finger), 2.8, 0]]) {
      pen(c, col, wide); for (const [a, b] of fingers) line(c, a, b);
      if (edge) { palm(); pen(c, col, edge); c.stroke(); }
    }
    H.shapes(c, H.hand, tone);
    c.restore();
  }

  orb(c, cx, cy, orb, back) {                        // pointed at: one light circles it
    for (let i = 6; i >= 0; i--) {
      const a = this.t * 5 - i * 0.14, x = 50 * Math.cos(a), y = 12 * Math.sin(a);
      if ((y < 0) !== back) continue;
      const px = cx + x, py = cy + 24 + y;
      if (i) { c.fillStyle = rgba(H.accent, (1 - i / 7) * orb); ell(c, px, py, 2.2 - i * 0.22, 2.2 - i * 0.22); c.fill(); continue; }
      c.fillStyle = rgba(H.accent, 0.35 * orb); ell(c, px, py, 7, 7); c.fill();
      c.fillStyle = `rgba(255,255,255,${orb})`; ell(c, px, py, 2.6, 2.6); c.fill();
    }
  }

  strikeShot(c, since) {                             // a task finished: a road, a thread or lightning, and a sign
    const start = this.freeHand()[1], end = [112, 14], grow = Math.min(1, since / 0.22);
    const fade = since < 0.7 ? 1 : Math.max(0, 1 - (since - 0.7) / (STRIKE_S - 0.7));
    send(c, start, end, grow, fade, 5, 6, since);
    sign(c, end[0], end[1], clamp((since - 0.2) / 0.16) * 11, fade);
  }

  shieldSign(c, cx, cy, f) {                         // a warning sign opens round it: it asked first
    let r = 58, a = 0.6 * (1 - f);
    if (!reduced) { r = 46 + 16 * (1 - (1 - f) ** 3); a = (1 - f) ** 1.5; }
    for (const [k, w, o] of [[1, 3, 0.95], [0.9, 1, 0.5]]) {
      c.save(); c.translate(cx, cy); c.scale(r * k, r * k);
      if (k === 1) { c.fillStyle = rgba(H.warm, 0.1 * a); c.fill(H.SIGN); }
      pen(c, rgba(H.warm, o * a), w / (r * k)); c.stroke(H.SIGN); c.restore();
    }
  }

  zzz(c, cx, cy) {
    for (let i = 0; i < 3; i++) {
      const ph = (this.t * (reduced ? 0 : 0.3) + i / 3) % 1;
      c.font = `600 ${((7 + 4 * ph) | 0) * 1.333}px "Segoe UI Variable Display", "Segoe UI"`;
      c.fillStyle = `rgba(170,184,192,${0.9 * (1 - ph)})`;
      c.fillText("z", cx + 32 + 10 * ph, cy - 32 - 22 * ph);
    }
  }

  badgeDot(c, n) {
    const txt = n < 100 ? String(n) : "99", wd = txt.length === 1 ? 18 : 24;
    c.beginPath(); c.roundRect(98 - wd / 2, 18, wd, 18, 9);
    c.fillStyle = H.warm; c.fill(); pen(c, "rgb(20,28,34)", 2); c.stroke();
    c.font = '600 10.7px "Segoe UI Variable Text", "Segoe UI"';
    c.fillStyle = "rgb(40,26,0)"; c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText(txt, 98, 27.5);
    c.textAlign = "start"; c.textBaseline = "alphabetic";
  }

  pill(c, text) {
    c.beginPath(); c.roundRect(2, 108, 42, 18, 9);
    c.fillStyle = "rgba(20,28,34,.94)"; c.fill(); pen(c, rgba(H.light, 0.25), 1); c.stroke();
    c.font = '600 10.7px "Segoe UI Variable Text", "Segoe UI"';
    c.fillStyle = H.light; c.textAlign = "center"; c.textBaseline = "middle";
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
  window.addEventListener("character", () => {      // the new one arrives with its own shot
    wear(); face.strike();
    if (running && reduced) still();
  });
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
