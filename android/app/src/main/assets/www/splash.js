"use strict";
// The sign-in opening: a full-screen, see-through window over the desktop (desktop/src/main.rs,
// open_splash). A dark hangar. The plates of the character's helmet fly in one after another and
// lock into place, the eyes open, and the name lands under it. Touge gets speed streaks, Akshaya
// threads strung across the wall, Thor rain and slow lightning; all of it comes from helmet.js.
// Then the picture parts along an armour seam, like a hatch, and the desktop is behind it.
// One canvas and one clock: draw(t) paints any moment, so nothing drifts when the laptop is busy.
// The phone app shows the same files in a frame (opening.js there): keep both copies equal.
// Click or any key skips it. Not shown when Windows animations are off. Nothing flashes.

(() => {
  const BUILD = 0.3, STEP = 0.19, FLY = 0.5, BOOT = 2.0, EYES = 2.3, NAME = 2.8, OPEN = 4.75, END = 5.5;
  const H = window.Hero.now, LIGHT = H.accent, WARM = H.warm, TAGLINE = H.tagline.toUpperCase(), CREDIT = "Built by Amrit";
  const FONT = 'Bahnschrift, "sans-serif-condensed", "Roboto Condensed", "Segoe UI", sans-serif';
  const rgba = (h, a) => `rgba(${[1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16))},${a})`;
  // where each part of the helmet comes from (head widths), and how far it turns on the way
  const FROM = [[0, 0.5, 0], [0, 0, 0], [0, -2.4, 0], [0, -2.8, 0], [0, 0, 0], [0, -2.2, 0], [0, 2.2, 0], [0, 2.6, 0], [0, 2.4, 0]];

  const cv = document.getElementById("stage"), ctx = cv.getContext("2d");
  let W, Hh, S, dpr, back, still;

  const clamp = (x) => Math.min(1, Math.max(0, x));
  const span = (t, a, b) => clamp((t - a) / (b - a));
  const mix = (a, b, p) => a + (b - a) * p;
  const out = (p) => 1 - Math.pow(1 - p, 4);
  const inOut = (p) => (p < 0.5 ? 4 * p ** 3 : 1 - 4 * (1 - p) ** 3);
  const settle = (p) => 1 + 2.2 * Math.pow(p - 1, 3) + 1.2 * Math.pow(p - 1, 2);   // a small push past, then home
  const rng = (seed) => () => ((seed = (seed * 16807) % 2147483647) / 2147483647);

  // ---- the set, painted once ---------------------------------------------------------------

  function hangar() {                          // a wall with panel seams, lit from behind the head
    const c = document.createElement("canvas"), k = 0.6;       // smaller: it is soft
    c.width = Math.ceil(W * k); c.height = Math.ceil(Hh * k);
    const g = c.getContext("2d"), r = rng(23), w = c.width, h = c.height, u = Math.max(w, h);
    g.fillStyle = H.void; g.fillRect(0, 0, w, h);
    const l = g.createRadialGradient(w / 2, h * 0.38, 0, w / 2, h * 0.38, u * 0.6);
    l.addColorStop(0, rgba(H.wall[0], 0.55)); l.addColorStop(0.5, rgba(H.wall[1], 0.3)); l.addColorStop(1, rgba(H.void, 0));
    g.fillStyle = l; g.fillRect(0, 0, w, h);
    g.strokeStyle = "rgba(180,205,216,.09)"; g.lineWidth = 1;
    for (let i = 0; i < 13; i++) {             // seams: straight runs with one chamfer
      const y = h * (i + 0.5) / 13, x = w * (0.1 + r() * 0.8), n = u * 0.025 * (r() < 0.5 ? -1 : 1);
      g.beginPath(); g.moveTo(0, y); g.lineTo(x, y); g.lineTo(x + Math.abs(n), y + n); g.lineTo(w, y + n); g.stroke();
      if (i % 2) { g.beginPath(); g.moveTo(x, y); g.lineTo(x, y - h / 13); g.stroke(); }
    }
    if (H.shot !== "road") return c;
    g.fillStyle = "rgba(190,212,222,.08)";
    const q = u * 0.011;
    for (const [x, y] of [[0.05, 0.08], [0.86, 0.86]]) {
      for (let i = 0; i < 8; i++) for (let j = 0; j < 3; j++) if ((i + j) % 2 === 0) g.fillRect(w * x + i * q, h * y + j * q, q, q);
    }
    return c;
  }

  function setup() {
    dpr = Math.min(devicePixelRatio || 1, 1.5);
    W = innerWidth; Hh = innerHeight; S = Hh > W ? Math.min(W / 760, Hh / 900) : Math.min(W / 1600, Hh / 900);
    cv.width = Math.round(W * dpr); cv.height = Math.round(Hh * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    back = hangar(); still = null;
  }

  // ---- the shots ---------------------------------------------------------------------------

  const arc = (r, a, b) => { ctx.beginPath(); ctx.arc(0, 0, r, a, b); ctx.stroke(); };

  function wall(t) {
    const z = 1.08 - 0.05 * out(span(t, 0, OPEN));
    ctx.drawImage(back, W / 2 * (1 - z), Hh / 2 * (1 - z), W * z, Hh * z);
    ctx.lineCap = "round";
    ({ road: streaks, web: threads, bolt: storm })[H.shot](t);
    ctx.globalAlpha = 1;
  }

  function streaks(t, lean = 0, count = 26) {  // things rushing past; `lean` tips them over into rain
    ctx.strokeStyle = H.light;
    const r = rng(5), len = Math.max(W, Hh);
    ctx.save(); ctx.translate(W / 2, Hh / 2); ctx.rotate(lean); ctx.translate(-len / 2, -len / 2);
    for (let i = 0; i < count; i++) {
      const y = r() * len, n = (60 + r() * 240) * S, v = 700 + r() * 1100, x = (r() * len * 2 + t * v * S) % (len * 1.6) - len * 0.3;
      ctx.globalAlpha = (0.05 + r() * 0.12) * (1 - 0.6 * span(t, BOOT, NAME)); ctx.lineWidth = (0.8 + r() * 1.6) * S;
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x - n, y); ctx.stroke();
    }
    ctx.restore();
  }

  function threads(t) {                        // lines shot from the edges to the ring, then the rounds between them
    const r = rng(11), cx = W / 2, cy = Hh * 0.35, far = Math.hypot(W, Hh) * 0.62, near = 200 * S, n = 14;
    const spoke = Array.from({ length: n }, (_, i) => (i + r() * 0.5) / n * Math.PI * 2);
    ctx.strokeStyle = H.light; ctx.lineJoin = "round";
    spoke.forEach((a, i) => {
      const p = out(span(t, 0.1 + r() * 0.7, 0.75 + (i % 5) * 0.12)), q = mix(far, near, p);
      ctx.globalAlpha = 0.3 * Math.min(1, p * 3); ctx.lineWidth = 1.5 * S;
      ctx.beginPath(); ctx.moveTo(cx + Math.cos(a) * far, cy + Math.sin(a) * far); ctx.lineTo(cx + Math.cos(a) * q, cy + Math.sin(a) * q); ctx.stroke();
    });
    for (let k = 0; k < 6; k++) {
      const p = inOut(span(t, 0.7 + k * 0.16, 1.5 + k * 0.16)) * n, d = near * (1.25 + k * 0.42 + k * k * 0.05);
      if (!p) continue;
      ctx.globalAlpha = 0.2; ctx.lineWidth = 1.1 * S; ctx.beginPath();
      for (let i = 0; i < p; i++) {
        const a = spoke[i], b = i + 1 < n ? spoke[i + 1] : spoke[0] + Math.PI * 2, u = Math.min(1, p - i), m = (a + b) / 2, sag = d * 0.9;
        ctx.moveTo(cx + Math.cos(a) * d, cy + Math.sin(a) * d);
        const e = mix(a, b, u), f = mix(a, m, u);
        ctx.quadraticCurveTo(cx + Math.cos(f) * mix(d, sag, u), cy + Math.sin(f) * mix(d, sag, u), cx + Math.cos(e) * d, cy + Math.sin(e) * d);
      }
      ctx.stroke();
    }
  }

  function storm(t) {                          // rain, and lightning that swells and dies away, never a flash
    streaks(t, Math.PI * 0.58, 40);
    [[0.35, 0.13, 3], [1.15, 0.87, 9], [BOOT, 0.24, 17], [NAME + 0.5, 0.79, 29]].forEach(([at, x, seed]) => {
      const p = span(t, at, at + 1.3), a = Math.sin(Math.PI * Math.sqrt(p));
      if (p <= 0 || p >= 1) return;
      const r = rng(seed), grow = out(span(t, at, at + 0.35)), pts = [[W * x, -10]], fork = [];
      for (let i = 1; i <= 11; i++) pts.push([pts[i - 1][0] + (r() - 0.5) * 130 * S, Hh * 0.062 * i]);
      const k = 4; fork.push(pts[k]);
      for (let i = 1; i <= 4; i++) fork.push([fork[i - 1][0] + (x < 0.5 ? 1 : -1) * (20 + r() * 50) * S, fork[i - 1][1] + Hh * 0.05]);
      ctx.save(); ctx.beginPath(); ctx.rect(0, 0, W, Hh * 0.72 * grow); ctx.clip(); ctx.lineJoin = "miter";
      for (const [col, wide, o] of [[LIGHT, 16, 0.1], [LIGHT, 6, 0.35], [H.light, 2.2, 0.9]]) {
        ctx.strokeStyle = col; ctx.globalAlpha = o * a;
        for (const [q, m] of [[pts, 1], [fork, 0.55]]) { ctx.lineWidth = wide * m * S; ctx.beginPath(); q.forEach(([a, b]) => ctx.lineTo(a, b)); ctx.stroke(); }
      }
      ctx.restore();
    });
  }

  function ring(t) {                           // the ring from the badge, drawn round the head
    const p = inOut(span(t, 0.15, 1.5)), on = out(span(t, BOOT, BOOT + 0.6)), turn = t * 0.35;
    ctx.lineCap = "butt";
    ctx.globalAlpha = 0.5 * p; ctx.fillStyle = H.tile; ctx.beginPath(); ctx.arc(0, 0, 47, 0, 7); ctx.fill();
    ctx.globalAlpha = 0.8; ctx.strokeStyle = H.steel; ctx.lineWidth = 0.6; arc(47, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * p);
    ctx.globalAlpha = p; H.shapes(ctx, H.back);
    ctx.globalAlpha = on; ctx.strokeStyle = LIGHT; ctx.lineWidth = 1.5;
    for (const k of [2.6, 5.75]) arc(50.5, k + turn, k + turn + 1.1 * on);
    ctx.strokeStyle = WARM; ctx.lineWidth = 0.7;
    for (const k of [0.4, 3.5]) arc(53.5, k - turn, k - turn + 0.7 * on);
    ctx.globalAlpha = 1;
  }

  function part(t, i, draw) {                  // one group of plates: flies in, locks
    const at = BUILD + i * STEP, p = span(t, at, at + FLY);
    if (p <= 0) return;
    const [x, y, a] = FROM[i], far = (1 - settle(p)) * 65;
    ctx.save(); ctx.globalAlpha = Math.min(1, p * 3);
    ctx.translate(x * far, y * far); ctx.rotate(a * (1 - p));
    draw(); ctx.restore();
  }

  function ears(t) {                           // the two pods come from the sides
    const p = span(t, BUILD + STEP, BUILD + STEP + FLY), far = (1 - settle(p)) * 150;
    if (p <= 0) return;
    for (const s of [-1, 1]) {
      ctx.save(); ctx.globalAlpha = Math.min(1, p * 3); ctx.translate(s * far, 0);
      ctx.beginPath(); ctx.rect(s < 0 ? -400 : 0, -200, 400, 400); ctx.clip(); H.draw(ctx, 1, 1); ctx.restore();
    }
  }

  function eyes(t) {
    const boot = span(t, BOOT, BOOT + 0.5), [ex, ey] = H.eye_at, eye = H.glow[0], p = out(span(t, EYES, EYES + 0.4));
    const v = ctx.createLinearGradient(0, -5, 0, 13);
    v.addColorStop(0, H.glass[0]); v.addColorStop(1, H.glass[1]);
    ctx.fillStyle = v; ctx.fill(H.VISOR);
    for (const s of [1, -1]) {
      ctx.save(); ctx.scale(s, 1);
      if (boot) { ctx.strokeStyle = H.hud_pen[0]; ctx.lineWidth = H.hud_pen[1]; ctx.lineCap = "butt"; ctx.setLineDash([40 * inOut(boot), 60]); ctx.stroke(H.HUD); ctx.setLineDash([]); }
      if (p) {
        const g = ctx.createRadialGradient(ex, ey, 0, ex, ey, 13);
        g.addColorStop(0, rgba(eye, 0.6 * p)); g.addColorStop(1, rgba(eye, 0));
        ctx.fillStyle = g; ctx.fillRect(ex - 14, ey - 13, 27, 27);
        ctx.translate(ex, ey);
        for (const [k, col] of [[1, eye], [0.55, H.shot === "road" ? "#FFF1C2" : "#FFFFFF"]]) {
          ctx.save(); ctx.scale(k, k * p); ctx.translate(-ex, -ey); ctx.fillStyle = col; ctx.fill(H.EYE); ctx.restore();
        }
      }
      ctx.restore();
    }
  }

  function head(t) {
    const p = inOut(span(t, 0, BOOT)), k = mix(6.4, 4.7, p) * S;
    ctx.save(); ctx.translate(W / 2, Hh * mix(0.46, 0.33, inOut(span(t, BOOT - 0.3, NAME)))); ctx.scale(k, k);
    ring(t);
    ctx.globalAlpha = 0.9 * span(t, 0.1, 0.5) * (1 - span(t, BOOT - 0.4, BOOT));                 // the plan it is built to
    ctx.strokeStyle = LIGHT; ctx.lineWidth = 1.4; ctx.lineJoin = "round"; ctx.stroke(H.EDGE); ctx.globalAlpha = 1;
    for (let i = 0; i < H.PARTS; i++) {
      if (i === 1) ears(t);
      else part(t, i, () => (i === H.GLASS ? eyes(t) : H.draw(ctx, i, i)));
    }
    ctx.restore();
  }

  // Wordmark and mark side by side, a lit line between the tagline and the credit.
  function words(t) {
    const h = 128 * S, k = h / 700, kj = h / 960, gap = 34 * S, w = H.word_w * k + gap + 1000 * kj, x = W / 2 - w / 2, y = Hh * 0.33 + 268 * S;
    const slide = (at, from, draw) => {
      const p = out(span(t, NAME + at, NAME + at + 0.55));
      if (p) { ctx.save(); ctx.globalAlpha = Math.min(1, p * 1.4); ctx.translate((1 - p) * from * S, 0); draw(p); ctx.restore(); }
    };
    slide(0, -220, () => { ctx.translate(x, y); ctx.scale(k, k); ctx.fillStyle = H.light; ctx.fill(H.WORD); });
    slide(0.14, 220, () => { ctx.translate(x + H.word_w * k + gap, y - 24 * kj); ctx.scale(kj, kj); ctx.fillStyle = WARM; ctx.fill(H.MARK); });
    const line = y + h + 34 * S, dash = 34 * S;
    slide(0.3, 0, (p) => {
      ctx.fillStyle = LIGHT;
      for (let q = 0; q < w * p; q += dash * 1.6) ctx.fillRect(x + q, line, Math.min(dash, w * p - q), 5 * S);
    });
    ctx.textBaseline = "middle"; ctx.textAlign = "left";
    slide(0.4, 0, () => {                      // spread the tagline to the exact width of the name
      ctx.font = `600 condensed ${30 * S}px ${FONT}`; ctx.fillStyle = H.light;
      let free = w; for (const ch of TAGLINE) free -= ctx.measureText(ch).width;
      let at = x; for (const ch of TAGLINE) { ctx.fillText(ch, at, line + 42 * S); at += ctx.measureText(ch).width + free / (TAGLINE.length - 1); }
    });
    slide(0.6, 0, () => {
      ctx.textAlign = "center"; ctx.font = `500 ${26 * S}px ${FONT}`; ctx.fillStyle = "#A9B8C1";
      ctx.fillText(CREDIT, W / 2, line + 98 * S);
    });
  }

  function scene(t) { wall(t); head(t); words(t); }

  // The hatch: the last picture is kept once, then its two halves slide apart along a seam: an armour
  // step for Touge, one straight cut for Akshaya, a lightning line for Thor.
  function hatch(t) {
    if (!still) {
      scene(OPEN); still = document.createElement("canvas"); still.width = cv.width; still.height = cv.height;
      still.getContext("2d").drawImage(cv, 0, 0);
      ctx.clearRect(0, 0, W, Hh);
    }
    const p = inOut(span(t, OPEN, END)), n = Math.min(W, Hh) * 0.09, m = W / 2;
    for (const s of [-1, 1]) {
      const edge = {
        road: [[m + n, -9], [m + n, Hh * 0.28], [m - n, Hh * 0.28 + n * 2], [m - n, Hh * 0.72], [m, Hh * 0.72 + n], [m, Hh + 9]],
        web: [[m + n * 1.2, -9], [m - n * 1.2, Hh + 9]],
        bolt: [[m + n, -9], [m - n * 0.5, Hh * 0.36], [m + n * 0.7, Hh * 0.33], [m - n * 0.8, Hh * 0.7], [m + n * 0.4, Hh * 0.67], [m - n * 0.4, Hh + 9]],
      }[H.shot];
      ctx.save(); ctx.translate(s * p * (m + n * 1.3), 0);
      ctx.beginPath(); edge.forEach(([x, y]) => ctx.lineTo(x, y));
      ctx.lineTo(s < 0 ? -9 : W + 9, Hh + 9); ctx.lineTo(s < 0 ? -9 : W + 9, -9); ctx.closePath();
      ctx.save(); ctx.clip(); ctx.drawImage(still, 0, 0, W, Hh); ctx.restore();
      ctx.beginPath(); edge.forEach(([x, y]) => ctx.lineTo(x, y));
      ctx.strokeStyle = LIGHT; ctx.globalAlpha = Math.min(1, p * 12); ctx.lineWidth = 5 * S; ctx.lineJoin = "miter"; ctx.stroke();
      ctx.restore();
    }
  }

  // ---- the clock ---------------------------------------------------------------------------

  function draw(t) {
    ctx.clearRect(0, 0, W, Hh);
    if (t > OPEN) hatch(t); else scene(t);
    const cover = out(span(t, 0, 0.3));
    if (cover < 1) {
      ctx.globalCompositeOperation = "destination-in"; ctx.fillStyle = `rgba(0,0,0,${cover})`;
      ctx.fillRect(0, 0, W, Hh); ctx.globalCompositeOperation = "source-over";
    }
  }

  const T = window.__TAURI__;
  let over = false;
  function finish() {
    if (over) return;
    over = true;
    ctx.clearRect(0, 0, W, Hh);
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
