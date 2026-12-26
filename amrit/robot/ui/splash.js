"use strict";
// The sign-in opening: a full-screen, see-through window over the desktop (desktop/src/main.rs,
// open_splash). Akshaya's own web-runner (graphite suit, one lit visor, gold scarf) swings across a
// neon city, swings back and dives at the screen; a web hits the glass, the visor lights up behind
// it, AKSHAYA; then the web tears open onto the desktop.
// One canvas and one clock: draw(t) paints any moment, so nothing drifts when the laptop is busy.
// Click or any key skips it. Not shown when Windows animations are off.

(() => {
  const END = 5.0, TEAR = 4.4, HIT = 2.35;
  const SUIT = "#262B3D", PLATE = "#4A5273", INK = "#05060C", SILK = "#F4F6FF", GOLD = "#FFC94D", GLOW = "#8B6CFF", VISOR = "#5CF2E3";
  const cv = document.getElementById("stage"), ctx = cv.getContext("2d");
  let W, H, S, skyline, stars, web;

  const clamp = (x) => Math.min(1, Math.max(0, x));
  const span = (t, a, b) => clamp((t - a) / (b - a));
  const mix = (a, b, p) => a + (b - a) * p;
  const out = (p) => 1 - Math.pow(1 - p, 4);
  const inOut = (p) => (p < 0.5 ? 8 * p ** 4 : 1 - 8 * (1 - p) ** 4);
  const rng = (seed) => () => ((seed = (seed * 16807) % 2147483647) / 2147483647);

  // ---- the set, painted once ---------------------------------------------------------------

  function city(seed, base, tall, body, lit) {
    const c = document.createElement("canvas"), r = rng(seed);
    c.width = Math.ceil(W * 1.2); c.height = Math.ceil(H);
    const g = c.getContext("2d");
    for (let x = -10; x < c.width;) {
      const w = (0.03 + r() * 0.05) * W, h = (base + r() * tall) * H, y = H - h;
      g.fillStyle = body;
      g.fillRect(x, y, w + 1, h);
      if (r() < 0.4) g.fillRect(x + w * 0.46, y - H * 0.05, Math.max(2, w * 0.05), H * 0.05);
      if (r() < 0.4) g.fillRect(x + w * 0.2, y - H * 0.018, w * 0.6, H * 0.02);
      const s = Math.max(6, W * 0.0062);
      for (let wy = y + s * 1.4; wy < H; wy += s * 1.9)
        for (let wx = x + s; wx < x + w - s; wx += s * 1.6)
          if (r() < lit) {
            g.fillStyle = r() < 0.7 ? "rgba(92,242,227,.5)" : "rgba(169,140,255,.6)";
            g.fillRect(wx, wy, s * 0.55, s * 0.8);
          }
      x += w + r() * W * 0.006;
    }
    return c;
  }

  function setup() {
    const dpr = Math.min(devicePixelRatio || 1, 1.5);
    W = innerWidth; H = innerHeight; S = Math.min(W / 1600, H / 900);
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    skyline = [city(77, 0.16, 0.26, "#101A3C", 0.1), city(1234, 0.06, 0.2, "#060814", 0.2)];
    const r = rng(9);
    stars = Array.from({ length: 90 }, () => [r() * W, r() * H * 0.6, 0.5 + r() * 1.2, 0.2 + r() * 0.6]);
    // the web on the glass: uneven spokes, sagging rings
    const n = 18, reach = Math.hypot(W, H) * 0.62;
    web = { n, reach, a: [], rings: [] };
    for (let k = 0; k < n; k++) web.a.push(((k + (r() - 0.5) * 0.45) / n) * Math.PI * 2);
    for (let i = 0; i < 11; i++) {
      const base = reach * (0.05 + 0.95 * Math.pow((i + 1) / 11, 1.55));
      web.rings.push(web.a.map(() => base * (0.94 + r() * 0.12)));
    }
  }

  function backdrop(t, pan) {
    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, "#03040B"); g.addColorStop(0.62, "#14123F"); g.addColorStop(1, "#0E4A5C");
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = SILK;
    for (const [x, y, s, a] of stars) { ctx.globalAlpha = a; ctx.fillRect(x, y, s, s); }
    ctx.globalAlpha = 1;
    // a huge ring of light standing behind the city
    const mx = W * 0.5 - pan * W * 0.01, my = H * 0.46, mr = H * 0.36;
    const halo = ctx.createRadialGradient(mx, my, mr * 0.5, mx, my, mr * 1.9);
    halo.addColorStop(0, "rgba(139,108,255,.10)"); halo.addColorStop(0.36, "rgba(139,108,255,.42)"); halo.addColorStop(1, "rgba(92,242,227,0)");
    ctx.fillStyle = halo; ctx.fillRect(0, 0, W, H);
    const rim = ctx.createLinearGradient(mx - mr, my - mr, mx + mr, my + mr);
    rim.addColorStop(0, VISOR); rim.addColorStop(1, GLOW);
    ctx.strokeStyle = rim;
    for (const [w, a] of [[26, 0.18], [12, 0.35], [4, 1]]) {
      ctx.globalAlpha = a; ctx.lineWidth = w * S; ctx.beginPath(); ctx.arc(mx, my, mr, 0, 7); ctx.stroke();
    }
    ctx.globalAlpha = 0.6; ctx.lineWidth = 2 * S; ctx.setLineDash([mr * 0.16, mr * 0.07]);
    ctx.beginPath(); ctx.arc(mx, my, mr * 0.88, t * 0.35, t * 0.35 + 6.28); ctx.stroke();
    ctx.setLineDash([]); ctx.globalAlpha = 1;
    ctx.drawImage(skyline[0], -W * 0.1 - pan * W * 0.025, 0);
    ctx.drawImage(skyline[1], -W * 0.1 - pan * W * 0.07, H * 0.03);
  }

  // ---- the web-slinger ---------------------------------------------------------------------
  // Joints in body units, x forward. Swinging poses hang from the hand at 0,0; DIVE is centred.

  const BACK = { hand: [0, 0], elbow: [-4, 18], neck: [-1, 35], hip: [-17, 66], head: [11, 29], elbow2: [-19, 45], hand2: [-37, 37],
    knee: [6, 74], foot: [-9, 93], knee2: [-37, 82], foot2: [-62, 80] };
  const FRONT = { hand: [0, 0], elbow: [6, 17], neck: [0, 35], hip: [7, 69], head: [12, 27], elbow2: [-17, 50], hand2: [-31, 63],
    knee: [31, 62], foot: [44, 82], knee2: [25, 84], foot2: [27, 109] };
  const DIVE = { hand: [22, -46], elbow: [17, -26], neck: [0, -8], hip: [-3, 24], head: [1, -22], elbow2: [-22, 2], hand2: [-37, 17],
    knee: [9, 44], foot: [2, 66], knee2: [-12, 42], foot2: [-26, 58] };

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

  // The scarf streams behind the neck: two tails that ripple with time.
  function scarf(n, t, dx, dy) {
    ctx.lineJoin = "round";
    for (const [len, off, w] of [[46, 0, 5], [36, 1.7, 4]]) {
      const top = [], low = [];
      for (let i = 0; i <= 12; i++) {
        const u = i / 12, wave = Math.sin(u * 6 - t * 16 + off) * 5 * u, half = w * (1 - u * 0.55);
        const x = n[0] + dx * len * u - dy * wave, y = n[1] + dy * len * u + dx * wave + off * u * 4;
        top.push([x, y - half]); low.unshift([x, y + half]);
      }
      ctx.beginPath(); [...top, ...low].forEach((q, i) => (i ? ctx.lineTo(...q) : ctx.moveTo(...q))); ctx.closePath();
      ctx.fillStyle = off ? "#D99A1E" : GOLD; ctx.strokeStyle = INK; ctx.lineWidth = 1.4; ctx.stroke(); ctx.fill();
    }
  }

  function hero(q, front, t) {
    const at = (a, b, p) => [mix(a[0], b[0], p), mix(a[1], b[1], p)];
    const chest = at(q.neck, q.hip, 0.22), waist = at(q.neck, q.hip, 0.7);
    const parts = [
      [q.neck, q.elbow2, 4.6, 3.6, SUIT], [q.elbow2, q.hand2, 4.2, 3, PLATE],
      [q.hip, q.knee2, 7, 4.8, SUIT], [q.knee2, q.foot2, 5, 2.8, PLATE],
      [chest, waist, 10, 6.4, SUIT], [waist, q.hip, 6.4, 7, SUIT],
      [q.hip, q.knee, 7.2, 5, SUIT], [q.knee, q.foot, 5.2, 2.8, PLATE],
      [q.neck, q.elbow, 5, 3.8, SUIT], [q.elbow, q.hand, 4.4, 3, PLATE],
    ];
    scarf(q.neck, t, front ? -0.5 : -0.97, front ? 0.86 : 0.1);
    for (const [a, b, ra, rb] of parts) limb(a, b, ra + 1.3, rb + 1.3, INK);
    for (const p of parts) limb(...p);
    // light seams: joints and the spine
    ctx.lineCap = "round"; ctx.strokeStyle = VISOR; ctx.lineWidth = 1.3; ctx.beginPath();
    ctx.moveTo(...chest); ctx.lineTo(...waist);
    for (const [a, b] of [[q.elbow, q.hand], [q.elbow2, q.hand2], [q.knee, q.foot], [q.knee2, q.foot2]]) {
      ctx.moveTo(...at(a, b, 0.2)); ctx.lineTo(...at(a, b, 0.75));
    }
    ctx.stroke();
    limb(at(q.neck, q.head, 0.1), at(q.neck, q.head, 0.3), 5.6, 5.6, GOLD);     // scarf round the neck
    ctx.save(); ctx.translate(...q.head); ctx.rotate(front ? 0 : 0.25);
    helmet(9.5, 1, front ? 0 : 0.3);
    ctx.restore();
  }

  // A smooth angular helmet with one band of light across it. `turn` slides the band to the side.
  function helmet(r, lit, turn) {
    const h = new Path2D();
    h.moveTo(-r * 0.55, -r * 1.05); h.lineTo(r * 0.55, -r * 1.05);
    h.quadraticCurveTo(r * 1.02, -r * 0.95, r * 1.02, -r * 0.3); h.lineTo(r * 0.92, r * 0.45);
    h.lineTo(r * 0.42, r * 1.08); h.lineTo(-r * 0.42, r * 1.08); h.lineTo(-r * 0.92, r * 0.45); h.lineTo(-r * 1.02, -r * 0.3);
    h.quadraticCurveTo(-r * 1.02, -r * 0.95, -r * 0.55, -r * 1.05); h.closePath();
    const g = ctx.createLinearGradient(-r, -r, r, r);
    g.addColorStop(0, "#6B7599"); g.addColorStop(0.45, "#30364D"); g.addColorStop(1, "#12141F");
    ctx.lineJoin = "round"; ctx.strokeStyle = INK; ctx.lineWidth = r * 0.24; ctx.stroke(h); ctx.fillStyle = g; ctx.fill(h);
    ctx.save(); ctx.clip(h);
    ctx.strokeStyle = "rgba(5,6,12,.7)"; ctx.lineWidth = r * 0.05; ctx.beginPath();     // panel lines
    ctx.moveTo(0, -r * 1.1); ctx.lineTo(0, -r * 0.42);
    for (const s of [-1, 1]) { ctx.moveTo(s * r, r * 0.2); ctx.lineTo(s * r * 0.36, r * 0.5); ctx.lineTo(s * r * 0.24, r * 1.1); }
    ctx.stroke();
    const x = turn * r;
    const band = (k) => { ctx.beginPath(); ctx.moveTo(x - r * 0.86, -r * 0.3 * k - r * 0.08); ctx.lineTo(x + r * 0.86, -r * 0.3 * k - r * 0.08);
      ctx.lineTo(x + r * 0.7, r * 0.16 * k - r * 0.08); ctx.lineTo(x + r * 0.14, r * 0.26 * k - r * 0.08); ctx.lineTo(x - r * 0.14, r * 0.26 * k - r * 0.08);
      ctx.lineTo(x - r * 0.7, r * 0.16 * k - r * 0.08); ctx.closePath(); };
    band(1.25); ctx.fillStyle = INK; ctx.fill();
    band(mix(0.06, 0.9, lit)); ctx.fillStyle = VISOR; ctx.fill();
    ctx.globalAlpha *= lit; band(0.4 * lit); ctx.fillStyle = "#EFFFFC"; ctx.fill();
    ctx.restore();
  }

  function silk(x0, y0, x1, y1, w, a) {
    ctx.lineCap = "round";
    ctx.strokeStyle = GLOW; ctx.globalAlpha = a * 0.3; ctx.lineWidth = w * 4;
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
    ctx.strokeStyle = SILK; ctx.globalAlpha = a; ctx.lineWidth = w; ctx.stroke();
    ctx.globalAlpha = 1;
  }

  // One swing on a line: hand position, line angle and progress at time t.
  function swing(s, t) {
    const p = (t - s.t0) / (s.t1 - s.t0), th = -s.arc * Math.cos(Math.PI * p) * s.dir;
    return { p, th, x: s.ax * W + Math.sin(th) * s.len * H, y: s.ay * H + Math.cos(th) * s.len * H, k: mix(s.k0, s.k1, clamp(p)) * S };
  }
  const SWINGS = [
    { t0: 0.2, t1: 1.3, ax: 0.5, ay: -0.38, len: 0.66, arc: 1.12, dir: 1, k0: 1.5, k1: 1.9 },
    { t0: 1.2, t1: 2.35, ax: 0.58, ay: -0.5, len: 0.8, arc: 1.05, dir: -1, k0: 2.3, k1: 3.4 },
  ];
  const LET_GO = 1.95;

  function flight(t) {
    for (const s of SWINGS) {
      const end = s === SWINGS[1] ? LET_GO : s.t1;
      if (t < s.t0 || t > end) continue;
      const ax = s.ax * W, ay = s.ay * H;
      for (const lag of [0.075, 0.05, 0.025, 0]) {
        const h = swing(s, Math.max(s.t0, t - lag));
        if (!lag) silk(ax, ay, h.x, h.y, 1.6 * S + h.k * 0.25, 0.95);
        ctx.save(); ctx.globalAlpha = lag ? 0.09 : 1;
        ctx.translate(h.x, h.y); ctx.rotate(-h.th); ctx.scale(h.k * s.dir, h.k);
        hero(pose(BACK, FRONT, inOut(clamp(h.p * 1.1))), false, t);
        ctx.restore();
      }
    }
    if (t >= LET_GO && t < HIT + 0.05) {        // lets go and dives at the screen
      const h = swing(SWINGS[1], LET_GO), p = span(t, LET_GO, HIT), e = p * p * p;
      ctx.save();
      ctx.translate(mix(h.x - 40 * S, W / 2, out(p)), mix(h.y + 130 * S, H * 0.45, out(p)) - Math.sin(p * Math.PI) * 50 * S);
      ctx.rotate(mix(-h.th, Math.PI * -2, out(p)));
      const k = mix(h.k, 17 * S, e);
      ctx.scale(k, k); hero(DIVE, true, t);
      ctx.restore();
    }
  }

  // ---- the web on the glass, the face, the name ----------------------------------------------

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
    ctx.strokeStyle = "rgba(139,108,255,.28)"; ctx.lineWidth = 7 * S; ctx.stroke(strands);
    ctx.strokeStyle = "rgba(244,246,255,.85)"; ctx.lineWidth = 1.7 * S; ctx.stroke(strands);
  }

  function face(t) {
    const p = out(span(t, HIT + 0.1, HIT + 0.55)), lit = out(span(t, HIT + 0.4, HIT + 0.75));
    if (!p) return;
    const r = 150 * S;
    ctx.save(); ctx.translate(W / 2, H * 0.42 - 10 * S); ctx.scale(mix(0.94, 1, p), mix(0.94, 1, p));
    const l = ctx.createRadialGradient(0, 0, r * 0.3, 0, 0, r * 2.6);
    l.addColorStop(0, `rgba(92,242,227,${0.42 * lit})`); l.addColorStop(1, "rgba(92,242,227,0)");
    ctx.fillStyle = l; ctx.fillRect(-r * 3, -r * 3, r * 6, r * 6);
    ctx.globalAlpha = p; helmet(r, lit, 0);
    ctx.restore();
  }

  function words(t) {
    const name = "AKSHAYA", size = 92 * S, gap = size * 1.02, y = H * 0.42 + 290 * S;
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = `600 ${size}px Bahnschrift, "Segoe UI", sans-serif`;
    [...name].forEach((ch, i) => {
      const p = out(span(t, HIT + 0.55 + i * 0.055, HIT + 1.0 + i * 0.055));
      if (!p) return;
      const x = W / 2 + (i - (name.length - 1) / 2) * gap, yy = y - (1 - p) * 60 * S;
      ctx.globalAlpha = p * 0.5; ctx.strokeStyle = GLOW; ctx.lineWidth = 9 * S; ctx.lineJoin = "round"; ctx.strokeText(ch, x, yy);
      ctx.globalAlpha = p; ctx.fillStyle = SILK; ctx.fillText(ch, x, yy);
    });
    const c = out(span(t, HIT + 1.1, HIT + 1.5));
    ctx.globalAlpha = c; ctx.fillStyle = GOLD;
    ctx.font = `500 ${30 * S}px Bahnschrift, "Segoe UI", sans-serif`;
    ctx.strokeStyle = INK; ctx.lineWidth = 8 * S; ctx.strokeText("Built by Amrit", W / 2, y + 84 * S + (1 - c) * 8 * S);
    ctx.fillText("Built by Amrit", W / 2, y + 84 * S + (1 - c) * 8 * S);
    ctx.globalAlpha = 1;
  }

  // ---- the clock ---------------------------------------------------------------------------

  function draw(t) {
    ctx.clearRect(0, 0, W, H);
    ctx.save();
    const jolt = t > HIT ? Math.exp(-(t - HIT) * 11) * 16 * S : 0;
    ctx.translate(Math.sin(t * 95) * jolt, Math.cos(t * 80) * jolt);
    ctx.save(); ctx.translate(W / 2, H / 2); ctx.scale(1.03, 1.03); ctx.translate(-W / 2, -H / 2);
    backdrop(t, Math.sin(clamp(t / HIT) * Math.PI * 2));
    ctx.restore();
    flight(t);
    if (t > HIT) {
      ctx.fillStyle = `rgba(3,4,11,${0.84 * out(span(t, HIT, HIT + 0.3))})`; ctx.fillRect(-50, -50, W + 100, H + 100);
      face(t);
      const hole = inOut(span(t, TEAR, END)) * web.reach * 1.12;
      webOnGlass(t, hole);
      words(t);
      const flash = 1 - span(t, HIT, HIT + 0.22);
      if (flash > 0) { ctx.fillStyle = `rgba(225,245,255,${flash * 0.6})`; ctx.fillRect(-50, -50, W + 100, H + 100); }
      if (hole > 0) {                            // the web tears open onto the desktop
        const cx = W / 2, cy = H * 0.42, rip = new Path2D();
        for (let k = 0; k <= web.n; k++) {
          const i = k % web.n, a = web.a[i], b = web.a[(i + 1) % web.n] + (i === web.n - 1 ? Math.PI * 2 : 0), m = (a + b) / 2;
          if (!k) rip.moveTo(cx + Math.cos(a) * hole * 1.12, cy + Math.sin(a) * hole * 1.12);
          if (k < web.n) rip.quadraticCurveTo(cx + Math.cos(m) * hole * 0.86, cy + Math.sin(m) * hole * 0.86,
            cx + Math.cos(b) * hole * 1.12, cy + Math.sin(b) * hole * 1.12);
        }
        ctx.strokeStyle = GLOW; ctx.lineWidth = 16 * S; ctx.stroke(rip);
        ctx.strokeStyle = SILK; ctx.lineWidth = 6 * S; ctx.stroke(rip);
        ctx.globalCompositeOperation = "destination-out"; ctx.fillStyle = "#000"; ctx.fill(rip);
        ctx.globalCompositeOperation = "source-over";
      }
    }
    ctx.restore();
    const cover = Math.min(out(span(t, 0, 0.35)), 1 - span(t, END - 0.12, END));   // in and out over the desktop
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
  setup();
  if (T) T.core.invoke("splash_ready").then(play, finish);
  else if (!location.hash) play();               // opened in a browser; #still leaves it to Splash.draw
})();
