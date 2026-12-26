"use strict";
// The sign-in opening: a full-screen, see-through window over the desktop (desktop/src/main.rs,
// open_splash). Red and black, two original characters. A heartbeat runs along a red thread; Mira
// leaps off a roof and throws it; Veer catches it and swings in; they dive at each other; the hit
// throws a web over the glass and their faces join, AKSHAYA; then it tears open onto the desktop.
// One canvas and one clock: draw(t) paints any moment, so nothing drifts when the laptop is busy.
// The phone app shows the same two files in a frame (opening.js there): keep both copies equal.
// Click or any key skips it. Not shown when Windows animations are off.

(() => {
  const LEAP = 0.75, THROW = 1.55, WHIP = 2.05, CATCH = 2.3, SPLIT = 3.2, HIT = 3.8, TEAR = 5.5, END = 6.1;
  const RED = "#F5102F", DEEP = "#8E0418", DARK = "#2B0209", INK = "#050304", SILK = "#FFF1F0", SKIN = "#B9785A";
  const cv = document.getElementById("stage"), ctx = cv.getContext("2d");
  let W, H, S, blackCity, redCity, web, blots, streaks;

  const clamp = (x) => Math.min(1, Math.max(0, x));
  const span = (t, a, b) => clamp((t - a) / (b - a));
  const mix = (a, b, p) => a + (b - a) * p;
  const out = (p) => 1 - Math.pow(1 - p, 4);
  const inOut = (p) => (p < 0.5 ? 8 * p ** 4 : 1 - 8 * (1 - p) ** 4);
  const rng = (seed) => () => ((seed = (seed * 16807) % 2147483647) / 2147483647);

  // ---- the set, painted once ---------------------------------------------------------------

  function city(seed, body, lit, edge) {       // leaning towers, all hard edges
    const c = document.createElement("canvas"), r = rng(seed);
    c.width = Math.ceil(W * 1.4); c.height = Math.ceil(H);
    const g = c.getContext("2d");
    for (let x = -W * 0.1; x < c.width;) {
      const w = (0.045 + r() * 0.06) * W, h = (0.12 + r() * 0.36) * H, y = H - h, lean = (r() - 0.5) * w * 0.5;
      g.beginPath(); g.moveTo(x, H); g.lineTo(x + lean, y + r() * w * 0.4); g.lineTo(x + lean + w, y); g.lineTo(x + w, H); g.closePath();
      g.fillStyle = body; g.fill();
      if (edge) { g.strokeStyle = edge; g.lineWidth = 2 * S; g.stroke(); }
      g.fillStyle = lit;
      for (let wy = y + w * 0.5; wy < H; wy += 17 * S) if (r() < 0.45) g.fillRect(x + lean * ((H - wy) / h) + w * (0.15 + r() * 0.5), wy, w * (0.08 + r() * 0.2), 5 * S);
      x += w * 1.02;
    }
    return c;
  }

  function setup() {
    const dpr = Math.min(devicePixelRatio || 1, 1.5);
    W = innerWidth; H = innerHeight; S = H > W ? Math.min(W / 1000, H / 900) : Math.min(W / 1600, H / 900);
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    blackCity = city(41, INK, "#C20A24"); redCity = city(88, "#1A0206", RED, DEEP);
    const r = rng(9), n = 18, reach = Math.hypot(W, H) * 0.62;
    web = { n, reach, a: [], rings: [] };
    for (let k = 0; k < n; k++) web.a.push(((k + (r() - 0.5) * 0.45) / n) * Math.PI * 2);
    for (let i = 0; i < 11; i++) {
      const base = reach * (0.05 + 0.95 * Math.pow((i + 1) / 11, 1.55));
      web.rings.push(web.a.map(() => base * (0.94 + r() * 0.12)));
    }
    blots = Array.from({ length: 70 }, () => ({ a: r() * 6.283, d: 0.12 + r() * 0.75, s: 4 + r() * r() * 46, l: 1 + r() * 3 }));
    streaks = Array.from({ length: 60 }, () => ({ y: r(), h: 1 + r() * r() * 22, x: r(), l: 0.2 + r() * 0.7, v: 1 + r() * 2, c: r() }));
  }

  function speed(t, dir, a) {                  // streaks of ink and light rushing past
    for (const k of streaks) {
      const x = (((k.x + dir * t * k.v) % 1.6) + 1.6) % 1.6 - 0.5;
      ctx.globalAlpha = a; ctx.fillStyle = k.c < 0.45 ? INK : k.c < 0.9 ? RED : SILK;
      ctx.fillRect(x * W, k.y * H, k.l * W, k.h * S * (k.c > 0.9 ? 0.2 : 1));
    }
    ctx.globalAlpha = 1;
  }

  function redSet(pan) {
    const g = ctx.createRadialGradient(W * 0.62, H * 0.5, 0, W * 0.62, H * 0.5, W * 0.8);
    g.addColorStop(0, "#FF2A44"); g.addColorStop(0.5, "#D60A27"); g.addColorStop(1, "#5E0210");
    ctx.fillStyle = g; ctx.fillRect(-60, -60, W + 120, H + 120);
    ctx.fillStyle = "rgba(5,3,4,.2)";                         // black rays from behind the city
    for (let k = 0; k < 16; k++) {
      const a = k * 0.3927 + pan * 0.25;
      ctx.beginPath(); ctx.moveTo(W * 0.62, H * 0.85);
      ctx.lineTo(W * 0.62 + Math.cos(a) * (W + H), H * 0.85 + Math.sin(a) * (W + H));
      ctx.lineTo(W * 0.62 + Math.cos(a + 0.15) * (W + H), H * 0.85 + Math.sin(a + 0.15) * (W + H)); ctx.fill();
    }
    ctx.drawImage(blackCity, -W * 0.12 - pan * W * 0.12, H * 0.1);
  }

  function blackSet(pan) {
    ctx.fillStyle = INK; ctx.fillRect(-60, -60, W + 120, H + 120);
    const g = ctx.createLinearGradient(0, H * 0.2, 0, H);
    g.addColorStop(0, "rgba(120,3,20,0)"); g.addColorStop(1, "rgba(225,10,40,.75)");
    ctx.fillStyle = g; ctx.fillRect(-60, 0, W + 120, H + 60);
    ctx.drawImage(redCity, -W * 0.2 + pan * W * 0.14, H * 0.08);
  }

  // ---- Mira and Veer -----------------------------------------------------------------------
  // Joints in body units, x forward. `hand` leads; Veer's swing hangs from it at 0,0.

  const CROUCH = { hand: [14, 12], elbow: [16, -2], neck: [6, -14], hip: [-12, 8], head: [15, -25], elbow2: [-10, -8], hand2: [-24, 0],
    knee: [10, 14], foot: [0, 34], knee2: [-8, 30], foot2: [-30, 36] };
  const FLY = { hand: [40, -30], elbow: [22, -24], neck: [2, -12], hip: [-13, 17], head: [10, -25], elbow2: [-17, -16], hand2: [-34, -30],
    knee: [13, 25], foot: [3, 46], knee2: [-36, 27], foot2: [-62, 20] };
  const BACK = { hand: [0, 0], elbow: [-4, 18], neck: [-1, 35], hip: [-17, 66], head: [11, 29], elbow2: [-19, 45], hand2: [-37, 37],
    knee: [6, 74], foot: [-9, 93], knee2: [-37, 82], foot2: [-62, 80] };
  const FRONT = { hand: [0, 0], elbow: [6, 17], neck: [0, 35], hip: [7, 69], head: [12, 27], elbow2: [-17, 50], hand2: [-31, 63],
    knee: [31, 62], foot: [44, 82], knee2: [25, 84], foot2: [27, 109] };
  const REACH = { hand: [54, -6], elbow: [30, -7], neck: [7, -5], hip: [-26, 6], head: [18, -14], elbow2: [-6, 12], hand2: [-26, 22],
    knee: [-44, 20], foot: [-68, 14], knee2: [-52, 2], foot2: [-80, -4] };

  function pose(a, b, p) {
    const o = {};
    for (const k in a) o[k] = [mix(a[k][0], b[k][0], p), mix(a[k][1], b[k][1], p)];
    return o;
  }

  function limb(a, b, ra, rb, fill) {
    const ang = Math.atan2(b[1] - a[1], b[0] - a[0]);
    ctx.fillStyle = fill; ctx.beginPath();
    ctx.arc(a[0], a[1], ra, ang + Math.PI / 2, ang - Math.PI / 2);
    ctx.arc(b[0], b[1], rb, ang - Math.PI / 2, ang + Math.PI / 2);
    ctx.closePath(); ctx.fill();
  }

  // A ribbon that ripples away from `n` along dx,dy: hair, coat tails, scarf.
  function ribbon(n, t, dx, dy, len, w, fill, rim, off) {
    const top = [], low = [];
    for (let i = 0; i <= 12; i++) {
      const u = i / 12, wave = Math.sin(u * 6 - t * 15 + off) * 6 * u, half = w * (1 - u * 0.8);
      const x = n[0] + dx * len * u - dy * wave, y = n[1] + dy * len * u + dx * wave;
      top.push([x + dy * half, y - dx * half]); low.unshift([x - dy * half, y + dx * half]);
    }
    ctx.beginPath(); [...top, ...low].forEach((q, i) => (i ? ctx.lineTo(...q) : ctx.moveTo(...q))); ctx.closePath();
    ctx.lineJoin = "round"; ctx.strokeStyle = rim; ctx.lineWidth = 1.6; ctx.stroke(); ctx.fillStyle = fill; ctx.fill();
  }

  // On the red set they are ink with pale seams; on the black set a red rim cuts them out.
  function body(q, who, onRed, t) {
    const at = (a, b, p) => [mix(a[0], b[0], p), mix(a[1], b[1], p)];
    const rim = onRed ? INK : RED, seam = onRed ? SILK : RED, suit = "#120A0E", plate = onRed ? "#2A1219" : "#3A0A14";
    const slim = who === "mira" ? 0.8 : 1, chest = at(q.neck, q.hip, 0.22), waist = at(q.neck, q.hip, 0.68);
    const tail = [q.hip[0] - q.neck[0], q.hip[1] - q.neck[1]], tl = Math.hypot(...tail) || 1, d = [mix(-1, tail[0] / tl, 0.35), mix(0, tail[1] / tl, 0.35)];
    if (who === "mira") {
      ribbon(q.hip, t, d[0], d[1] + 0.12, 62, 10, onRed ? INK : DEEP, rim, 0);          // long split coat
      ribbon(q.hip, t, d[0], d[1] + 0.42, 54, 9, onRed ? DARK : DARK, rim, 1.4);
    } else {
      ribbon(q.neck, t, d[0], d[1] - 0.05, 62, 5, onRed ? SILK : RED, INK, 0);
      ribbon(q.neck, t, d[0], d[1] + 0.12, 46, 4, onRed ? "#D8C4C4" : DEEP, INK, 1.7);
    }
    const parts = [
      [q.neck, q.elbow2, 4.6, 3.4, suit], [q.elbow2, q.hand2, 4, 2.6, plate],
      [q.hip, q.knee2, 7, 4.6, suit], [q.knee2, q.foot2, 4.8, 2.4, plate],
      [chest, waist, 9.6, 6, suit], [waist, q.hip, 6, 7, suit],
      [q.hip, q.knee, 7.2, 4.8, suit], [q.knee, q.foot, 5, 2.4, plate],
      [q.neck, q.elbow, 4.8, 3.5, suit], [q.elbow, q.hand, 4.2, 2.6, plate],
    ].map(([a, b, x, y, c]) => [a, b, x * slim, y * slim, c]);
    for (const [a, b, x, y] of parts) limb(a, b, x + 1.2, y + 1.2, rim);
    for (const p of parts) limb(...p);
    ctx.lineCap = "round"; ctx.strokeStyle = seam; ctx.lineWidth = 1.1; ctx.beginPath();
    ctx.moveTo(...chest); ctx.lineTo(...waist);
    for (const [a, b] of [[q.elbow, q.hand], [q.elbow2, q.hand2], [q.knee, q.foot], [q.knee2, q.foot2]]) { ctx.moveTo(...at(a, b, 0.2)); ctx.lineTo(...at(a, b, 0.75)); }
    ctx.stroke();
    if (who === "mira") {
      ribbon([q.head[0] - 5, q.head[1] - 3], t, d[0], d[1] - 0.12, 58, 5.5, INK, onRed ? INK : RED, 0.6);   // braid with a red streak
      ribbon([q.head[0] - 6, q.head[1] - 2], t, d[0], d[1] - 0.1, 50, 1.4, onRed ? SILK : RED, "rgba(0,0,0,0)", 0.6);
    }
    ctx.save(); ctx.translate(...q.head); ctx.rotate(0.12);
    if (who === "mira") mira(8.6, 1, 0.3, rim); else veer(9.4, 1, 0.3, rim);
    ctx.restore();
  }

  function veer(r, lit, turn, rim) {           // angular helmet, one band of light
    const h = new Path2D();
    h.moveTo(-r * 0.55, -r * 1.05); h.lineTo(r * 0.55, -r * 1.05);
    h.quadraticCurveTo(r * 1.02, -r * 0.95, r * 1.02, -r * 0.3); h.lineTo(r * 0.92, r * 0.45);
    h.lineTo(r * 0.42, r * 1.08); h.lineTo(-r * 0.42, r * 1.08); h.lineTo(-r * 0.92, r * 0.45); h.lineTo(-r * 1.02, -r * 0.3);
    h.quadraticCurveTo(-r * 1.02, -r * 0.95, -r * 0.55, -r * 1.05); h.closePath();
    const g = ctx.createLinearGradient(-r, -r, r, r);
    g.addColorStop(0, "#4A2028"); g.addColorStop(0.5, "#1C0D12"); g.addColorStop(1, "#070405");
    ctx.lineJoin = "round"; ctx.strokeStyle = rim; ctx.lineWidth = r * 0.2; ctx.stroke(h); ctx.fillStyle = g; ctx.fill(h);
    ctx.save(); ctx.clip(h);
    ctx.strokeStyle = DEEP; ctx.lineWidth = r * 0.04; ctx.beginPath();
    ctx.moveTo(0, -r * 1.1); ctx.lineTo(0, -r * 0.45);
    for (const s of [-1, 1]) { ctx.moveTo(s * r, r * 0.2); ctx.lineTo(s * r * 0.36, r * 0.5); ctx.lineTo(s * r * 0.24, r * 1.1); }
    ctx.stroke();
    const x = turn * r, k = mix(0.06, 0.9, lit);
    for (const [q, c, a] of [[1.25, INK, 1], [k, RED, 1], [0.4 * k, SILK, lit]]) {
      ctx.save(); ctx.globalAlpha *= a; ctx.fillStyle = c; ctx.beginPath();
      ctx.moveTo(x - r * 0.86, -r * 0.3 * q - r * 0.08); ctx.lineTo(x + r * 0.86, -r * 0.3 * q - r * 0.08); ctx.lineTo(x + r * 0.7, r * 0.16 * q - r * 0.08);
      ctx.lineTo(x, r * 0.28 * q - r * 0.08); ctx.lineTo(x - r * 0.7, r * 0.16 * q - r * 0.08); ctx.fill(); ctx.restore();
    }
    ctx.restore();
  }

  function mira(r, lit, turn, rim) {           // bare face, black crescent mask, swept black hair
    const x = turn * r * 0.7, f = new Path2D(), h = new Path2D();
    f.moveTo(-r * 0.78, -r * 0.5); f.bezierCurveTo(-r * 0.84, r * 0.3, -r * 0.5, r * 0.75, 0, r * 1.12);
    f.bezierCurveTo(r * 0.5, r * 0.75, r * 0.84, r * 0.3, r * 0.78, -r * 0.5); f.bezierCurveTo(r * 0.6, -r * 1.2, -r * 0.6, -r * 1.2, -r * 0.78, -r * 0.5);
    h.moveTo(-r * 0.86, r * 0.42); h.bezierCurveTo(-r * 1.25, -r * 0.4, -r * 0.95, -r * 1.22, 0, -r * 1.22);
    h.bezierCurveTo(r * 0.95, -r * 1.22, r * 1.25, -r * 0.4, r * 0.86, r * 0.42); h.bezierCurveTo(r * 0.84, -r * 0.1, r * 0.72, -r * 0.42, r * 0.5, -r * 0.62);
    h.bezierCurveTo(r * 0.1, -r * 0.46, -r * 0.5, -r * 0.4, -r * 0.7, -r * 0.2); h.closePath();
    ctx.lineJoin = "round"; ctx.strokeStyle = rim; ctx.lineWidth = r * 0.2; ctx.stroke(f); ctx.stroke(h);
    const g = ctx.createLinearGradient(-r, 0, r, r * 0.4);
    g.addColorStop(0, "#D9977A"); g.addColorStop(0.6, SKIN); g.addColorStop(1, "#5A2A22");
    ctx.fillStyle = g; ctx.fill(f);
    ctx.save(); ctx.clip(f);
    ctx.fillStyle = INK; ctx.beginPath(); ctx.moveTo(-r, -r * 0.5);              // the crescent
    ctx.quadraticCurveTo(x, -r * 0.2, r, -r * 0.5); ctx.lineTo(r, r * 0.08); ctx.quadraticCurveTo(x, r * 0.5, -r, r * 0.08); ctx.fill();
    for (const s of [-1, 1]) {
      const ex = x + s * r * 0.4, k = mix(0.1, 1, lit);
      ctx.fillStyle = RED; ctx.beginPath(); ctx.moveTo(ex - r * 0.26, r * 0.02); ctx.quadraticCurveTo(ex, -r * 0.2 * k, ex + r * 0.26, r * 0.02 - s * r * 0.03);
      ctx.quadraticCurveTo(ex, r * 0.17 * k, ex - r * 0.26, r * 0.02); ctx.fill();
      ctx.fillStyle = SILK; ctx.beginPath(); ctx.arc(ex, r * 0.01, r * 0.055 * k, 0, 7); ctx.fill();
    }
    ctx.fillStyle = "#A00A22"; ctx.beginPath(); ctx.moveTo(x - r * 0.2, r * 0.7); ctx.quadraticCurveTo(x, r * 0.6, x + r * 0.2, r * 0.7); ctx.quadraticCurveTo(x, r * 0.84, x - r * 0.2, r * 0.7); ctx.fill();
    ctx.restore();
    ctx.fillStyle = "#0E070A"; ctx.fill(h);
    ctx.save(); ctx.clip(h); ctx.strokeStyle = RED; ctx.lineWidth = r * 0.09; ctx.beginPath();
    ctx.moveTo(-r * 0.1, -r * 1.25); ctx.bezierCurveTo(-r * 0.7, -r, -r * 0.95, -r * 0.5, -r * 0.92, r * 0.5); ctx.stroke(); ctx.restore();
  }

  function stamp(q, who, onRed, t, x, y, k, rot, flip) {
    ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.scale(flip ? -k : k, k); body(q, who, onRed, t); ctx.restore();
  }

  function thread(path, w, onRed) {
    ctx.lineCap = ctx.lineJoin = "round";
    ctx.strokeStyle = onRed ? INK : "rgba(245,16,47,.35)"; ctx.lineWidth = w * 3.4; ctx.stroke(path);
    ctx.strokeStyle = onRed ? SILK : "#FF5468"; ctx.lineWidth = w; ctx.stroke(path);
  }

  // ---- the story ---------------------------------------------------------------------------

  function heartbeat(t) {
    ctx.fillStyle = INK; ctx.fillRect(-60, -60, W + 120, H + 120);
    const p = inOut(span(t, 0.1, LEAP - 0.05)), path = new Path2D(), y = H * 0.5;
    const beat = [[0, 0], [0.4, 0], [0.43, -0.05], [0.46, 0.03], [0.49, -0.3], [0.53, 0.24], [0.56, -0.07], [0.59, 0], [1, 0]];
    path.moveTo(0, y);
    for (let i = 1; i < beat.length; i++) {
      const [x0, y0] = beat[i - 1], [x1, y1] = beat[i], u = clamp((p - x0) / (x1 - x0));
      path.lineTo(mix(x0, x1, u) * W, y + mix(y0, y1, u) * H);
      if (u < 1) break;
    }
    thread(path, 5 * S, false);
  }

  function miraLeaps(t) {
    // time stretches at the top of the jump, then snaps back as she throws
    const p = mix(out(span(t, LEAP, THROW + 0.2)), 1, 0.25 * span(t, THROW, WHIP)), x = mix(W * 0.02, W * 0.4, p), y = H * 0.62 - Math.sin(p * 2.1) * H * 0.2;
    redSet(p);
    ctx.fillStyle = INK; ctx.beginPath(); ctx.moveTo(-60, H + 60); ctx.lineTo(-60, H * 0.76); ctx.lineTo(W * (0.2 - p * 0.12), H * 0.72); ctx.lineTo(W * (0.17 - p * 0.12), H + 60); ctx.fill();
    speed(t * 0.5, -1, 0.12);
    const q = pose(CROUCH, FLY, out(span(t, LEAP + 0.02, LEAP + 0.4))), k = mix(4.2, 5.4, p) * S, rot = mix(0.1, -0.16, p);
    const go = out(span(t, THROW, WHIP - 0.05));
    if (go > 0) {
      const hx = x + (q.hand[0] * Math.cos(rot) - q.hand[1] * Math.sin(rot)) * k, hy = y + (q.hand[0] * Math.sin(rot) + q.hand[1] * Math.cos(rot)) * k;
      const path = new Path2D(), ex = mix(hx, W * 1.1, go), ey = mix(hy, H * 0.16, go);
      path.moveTo(hx, hy); path.quadraticCurveTo((hx + ex) / 2, (hy + ey) / 2 + Math.sin(go * 9) * 90 * S * (1 - go), ex, ey);
      thread(path, 5 * S, true);
    }
    stamp(q, "mira", true, t, x, y, k, rot, false);
  }

  function veerSwings(t) {
    const p = span(t, CATCH - 0.1, SPLIT + 0.25), len = H * 0.92, arc = Math.asin(Math.min(0.72, (W * 0.44) / len)), th = arc * Math.cos(Math.PI * p), ax = W * 0.52, ay = -H * 0.62;
    blackSet(p); speed(t, 1, 0.16);
    const x = ax + Math.sin(th) * len, y = ay + Math.cos(th) * len, path = new Path2D(), k = mix(4.4, 5.6, p) * S;
    path.moveTo(ax, ay); path.lineTo(x, y);
    ctx.save(); ctx.globalAlpha = 0.22;                        // one ghost, a beat behind
    const g = arc * Math.cos(Math.PI * Math.max(0, p - 0.05));
    stamp(pose(BACK, FRONT, inOut(p)), "veer", false, t, ax + Math.sin(g) * len, ay + Math.cos(g) * len, k, -g, true); ctx.restore();
    thread(path, 5 * S, false);
    stamp(pose(BACK, FRONT, inOut(p)), "veer", false, t, x, y, k, -th, true);
  }

  function collide(t) {                        // a slanted split: both fly in along the same thread
    const inn = out(span(t, SPLIT, SPLIT + 0.22)), p = span(t, SPLIT, HIT), rush = p * p * p, lean = H * 0.22;
    const half = (side) => { ctx.beginPath(); const e = side * W * (1 - inn) * 0.6;
      ctx.moveTo(W / 2 + lean / 2 - e * -1, -60); ctx.lineTo(W / 2 - lean / 2 - e * -1, H + 60); ctx.lineTo(side < 0 ? -80 : W + 80, H + 60); ctx.lineTo(side < 0 ? -80 : W + 80, -60); ctx.closePath(); };
    const k = mix(4.6, 7.5, rush) * S, y = H * 0.5;
    ctx.save(); half(-1); ctx.clip(); redSet(1 + p); speed(t * 1.6, 1, 0.3); ctx.restore();
    ctx.save(); half(1); ctx.clip(); blackSet(1 - p); speed(t * 1.6, -1, 0.3); ctx.restore();
    const line = new Path2D(); line.moveTo(-20, y - 26 * S); line.lineTo(W + 20, y - 26 * S); thread(line, 5 * S, false);
    ctx.save(); half(-1); ctx.clip(); stamp(REACH, "mira", true, t, mix(W * 0.1, W * 0.5 - 54 * k, mix(inn * 0.5, 1, rush)), y, k, 0.03, false); ctx.restore();
    ctx.save(); half(1); ctx.clip(); stamp(REACH, "veer", false, t, mix(W * 0.9, W * 0.5 + 54 * k, mix(inn * 0.5, 1, rush)), y, k, -0.03, true); ctx.restore();
    if (inn > 0.95) { ctx.strokeStyle = SILK; ctx.lineWidth = 6 * S; ctx.beginPath(); ctx.moveTo(W / 2 + lean / 2, -60); ctx.lineTo(W / 2 - lean / 2, H + 60); ctx.stroke(); }
  }

  // ---- the web on the glass, the joined face, the name ----------------------------------------

  function webOnGlass(t, hole) {
    const cx = W / 2, cy = H * 0.42, grow = out(span(t, HIT, HIT + 0.32));
    const pt = (k, r) => [cx + Math.cos(web.a[k % web.n]) * r, cy + Math.sin(web.a[k % web.n]) * r];
    const strands = new Path2D();
    for (let k = 0; k < web.n; k++) {
      const a = pt(k, Math.max(hole, 0)), b = pt(k, web.reach * grow * 1.05);
      if (hole < web.reach * grow) { strands.moveTo(...a); strands.lineTo(...b); }
    }
    web.rings.forEach((ring, i) => {
      const p = out(span(t, HIT + 0.08 + i * 0.03, HIT + 0.38 + i * 0.03));
      if (!p) return;
      for (let k = 0; k < web.n; k++) {
        const r0 = ring[k], r1 = ring[(k + 1) % web.n];
        if (Math.min(r0, r1) < hole) continue;
        const a = pt(k, r0 * p), b = pt(k + 1, r1 * p);
        const mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2;    // silk sags inward
        strands.moveTo(...a); strands.quadraticCurveTo(mx + (cx - mx) * 0.14, my + (cy - my) * 0.14, ...b);
      }
    });
    ctx.lineCap = "round";
    ctx.strokeStyle = "rgba(245,16,47,.4)"; ctx.lineWidth = 7 * S; ctx.stroke(strands);
    ctx.strokeStyle = "rgba(255,96,112,.9)"; ctx.lineWidth = 1.7 * S; ctx.stroke(strands);
  }

  function burst(t) {
    const p = out(span(t, HIT, HIT + 0.35)), cx = W / 2, cy = H * 0.42, g = ctx.createRadialGradient(cx, cy, 0, cx, cy, W * 0.62);
    ctx.fillStyle = INK; ctx.fillRect(-60, -60, W + 120, H + 120);
    g.addColorStop(0, "#E00B2B"); g.addColorStop(0.4, "#6B0315"); g.addColorStop(1, "rgba(5,3,4,0)");
    ctx.fillStyle = g; ctx.fillRect(-60, -60, W + 120, H + 120);
    blots.forEach((b, i) => {                  // ink and red thrown outward
      const d = b.d * W * 0.6 * p, s = b.s * S * p;
      ctx.save(); ctx.translate(cx + Math.cos(b.a) * d, cy + Math.sin(b.a) * d); ctx.rotate(b.a);
      ctx.fillStyle = i % 3 ? INK : RED; ctx.beginPath(); ctx.ellipse(0, 0, s * b.l, s * 0.55, 0, 0, 7); ctx.fill(); ctx.restore();
    });
  }

  function face(t) {
    const p = out(span(t, HIT + 0.08, HIT + 0.5)), lit = out(span(t, HIT + 0.35, HIT + 0.7)), r = 172 * S;
    if (!p) return;
    ctx.save(); ctx.globalAlpha = p; ctx.translate(W / 2, H * 0.42 - 26 * S);
    const slip = (1 - p) * 70 * S, cut = (s) => { ctx.beginPath(); ctx.moveTo(r * 0.16, -r * 2); ctx.lineTo(-r * 0.16, r * 2); ctx.lineTo(s * r * 3, r * 2); ctx.lineTo(s * r * 3, -r * 2); ctx.closePath(); ctx.clip(); };
    ctx.save(); ctx.translate(0, -slip); cut(-1); mira(r, lit, 0, INK); ctx.restore();
    ctx.save(); ctx.translate(0, slip); cut(1); veer(r, lit, 0, INK); ctx.restore();
    const seam = new Path2D(); seam.moveTo(r * 0.12, -r * 1.5); seam.lineTo(-r * 0.12, r * 1.45); thread(seam, 4 * S, false);
    ctx.restore();
  }

  function words(t) {
    const name = "AKSHAYA", size = 104 * S, gap = size * 1.02, y = H * 0.42 + 290 * S;
    ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.lineJoin = "round";
    ctx.font = `700 ${size}px Bahnschrift, "Segoe UI", sans-serif`;
    [...name].forEach((ch, i) => {
      const p = out(span(t, HIT + 0.45 + i * 0.05, HIT + 0.85 + i * 0.05));
      if (!p) return;
      const x = W / 2 + (i - (name.length - 1) / 2) * gap, yy = y + (i % 2 ? 1 : -1) * (1 - p) * 70 * S;
      ctx.globalAlpha = p; ctx.strokeStyle = INK; ctx.lineWidth = 20 * S; ctx.strokeText(ch, x, yy);
      ctx.fillStyle = RED; ctx.fillText(ch, x + 5 * S, yy + 5 * S); ctx.fillStyle = SILK; ctx.fillText(ch, x, yy);
    });
    const c = out(span(t, HIT + 1.0, HIT + 1.35));
    ctx.globalAlpha = c; ctx.font = `600 ${38 * S}px Bahnschrift, "Segoe UI", sans-serif`;
    ctx.strokeStyle = INK; ctx.lineWidth = 9 * S; ctx.strokeText("Built by Amrit", W / 2, y + 88 * S);
    ctx.fillStyle = "#FFC2C8"; ctx.fillText("Built by Amrit", W / 2, y + 88 * S);
    ctx.globalAlpha = 1;
  }

  function tear(hole) {
    const cx = W / 2, cy = H * 0.42, rip = new Path2D();
    for (let k = 0; k < web.n; k++) {
      const a = web.a[k], b = web.a[(k + 1) % web.n] + (k === web.n - 1 ? Math.PI * 2 : 0), m = (a + b) / 2;
      if (!k) rip.moveTo(cx + Math.cos(a) * hole * 1.12, cy + Math.sin(a) * hole * 1.12);
      rip.quadraticCurveTo(cx + Math.cos(m) * hole * 0.86, cy + Math.sin(m) * hole * 0.86, cx + Math.cos(b) * hole * 1.12, cy + Math.sin(b) * hole * 1.12);
    }
    ctx.strokeStyle = RED; ctx.lineWidth = 26 * S; ctx.stroke(rip);
    ctx.strokeStyle = INK; ctx.lineWidth = 12 * S; ctx.stroke(rip);
    ctx.globalCompositeOperation = "destination-out"; ctx.fillStyle = "#000"; ctx.fill(rip);
    ctx.globalCompositeOperation = "source-over";
  }

  // ---- the clock ---------------------------------------------------------------------------

  function draw(t) {
    ctx.clearRect(0, 0, W, H);
    ctx.save();
    const jolt = t > HIT ? Math.exp(-(t - HIT) * 9) * 22 * S : 0;
    ctx.translate(Math.sin(t * 95) * jolt, Math.cos(t * 80) * jolt);
    if (t < LEAP) heartbeat(t);
    else if (t < WHIP) miraLeaps(t);
    else if (t < SPLIT) veerSwings(t);
    else if (t < HIT) { if (t < SPLIT + 0.22) veerSwings(t); collide(t); }
    else {
      const hole = inOut(span(t, TEAR, END)) * web.reach * 1.12;
      burst(t); webOnGlass(t, hole); face(t); words(t);
      if (hole > 0) tear(hole);
    }
    const whip = 1 - Math.abs(t - WHIP) / 0.14;               // the camera whips after the thread
    if (whip > 0) speed(t * 5, -1, whip);
    const flash = t > HIT ? 1 - span(t, HIT, HIT + 0.2) : 0;   // the only flash
    if (flash > 0) { ctx.fillStyle = `rgba(255,40,64,${flash * 0.7})`; ctx.fillRect(-60, -60, W + 120, H + 120); }
    ctx.restore();
    const cover = Math.min(out(span(t, 0, 0.25)), 1 - span(t, END - 0.12, END));
    if (cover < 1) {
      ctx.globalCompositeOperation = "destination-in"; ctx.fillStyle = `rgba(0,0,0,${cover})`;
      ctx.fillRect(0, 0, W, H); ctx.globalCompositeOperation = "source-over";
    }
  }

  const T = window.__TAURI__;
  let over = false;
  function finish() {
    if (over) return;
    over = true;
    ctx.clearRect(0, 0, W, H);
    if (T) T.core.invoke("splash_done");
    else if (parent !== window) parent.postMessage("opening-done", location.origin);
  }

  function play() {
    let t = 0, last = 0;
    const step = (now) => {
      if (over) return;
      // a busy sign-in drops frames; never let one skip more than 50 ms of the show
      t += last ? Math.min(0.05, (now - last) / 1000) : 0; last = now;
      if (t >= END) return finish();
      draw(t);
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
    addEventListener("pointerdown", finish); addEventListener("keydown", finish);
  }

  window.Splash = { draw, setup, END };          // for still frames in tests and previews
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return finish();
  if (!innerWidth || !innerHeight) return addEventListener("resize", () => location.reload(), { once: true });
  setup();
  if (T) T.core.invoke("splash_ready").then(play, finish);
  else if (!location.hash) play();               // opened in a browser; #still leaves it to Splash.draw
})();
