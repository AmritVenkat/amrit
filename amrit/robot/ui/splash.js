"use strict";
// The sign-in opening: a full-screen, see-through window over the desktop (desktop/src/main.rs,
// open_splash). A dark hangar. The plates of Touge's helmet fly in one after another and lock into
// place, the display behind the visor starts, the amber eyes open, and the name lands under it.
// Then the picture parts along an armour seam, like a hatch, and the desktop is behind it.
// One canvas and one clock: draw(t) paints any moment, so nothing drifts when the laptop is busy.
// The phone app shows the same files in a frame (opening.js there): keep both copies equal.
// Click or any key skips it. Not shown when Windows animations are off. Nothing flashes.

(() => {
  const BUILD = 0.3, STEP = 0.19, FLY = 0.5, BOOT = 2.0, EYES = 2.3, NAME = 2.8, OPEN = 4.75, END = 5.5;
  const CYAN = "#37D5E3", AMBER = "#FFB02E", INK = "#0E151A", WHITE = "#F4F4F0", STEEL = "#8D99A1";
  const TAGLINE = "THE MOUNTAIN IS THE JOURNEY.", CREDIT = "Built by Amrit";
  const FONT = 'Bahnschrift, "sans-serif-condensed", "Roboto Condensed", "Segoe UI", sans-serif';
  // the brand's own drawings: wordmark 1791 x 700; the helmet and 峠 are in helmet.js
  const WORD = new Path2D("M69 0H287L356 116H236V700H120V116H0ZM480 0H602a104 104 0 0 1 104 104V596a104 104 0 0 1 -104 104H480a104 104 0 0 1 -104 -104V104a104 104 0 0 1 104 -104ZM514 116a22 22 0 0 0 -22 22V562a22 22 0 0 0 22 22H568a22 22 0 0 0 22 -22V138a22 22 0 0 0 -22 -22ZM750 0H866V562a22 22 0 0 0 22 22H942a22 22 0 0 0 22 -22V0H1080V596a104 104 0 0 1 -104 104H854a104 104 0 0 1 -104 -104ZM1228 0H1350a104 104 0 0 1 104 104V212L1338 143V138a22 22 0 0 0 -22 -22H1262a22 22 0 0 0 -22 22V562a22 22 0 0 0 22 22H1316a22 22 0 0 0 22 -22V414H1291V322H1454V596a104 104 0 0 1 -104 104H1228a104 104 0 0 1 -104 -104V104a104 104 0 0 1 104 -104ZM1498 0H1721L1790 116H1614V304H1686L1746 404H1614V584H1790L1721 700H1498Z");
  // where each part of the helmet comes from (head widths), and how far it turns on the way
  const FROM = [[0, 0.5, 0], [0, 0, 0], [0, -2.4, 0], [0, -2.8, 0], [0, 0, 0], [0, -2.2, 0], [0, 2.2, 0], [0, 2.6, 0], [0, 2.4, 0]];

  const cv = document.getElementById("stage"), ctx = cv.getContext("2d"), H = window.Helmet;
  let W, Hh, S, dpr, back, still;

  const clamp = (x) => Math.min(1, Math.max(0, x));
  const span = (t, a, b) => clamp((t - a) / (b - a));
  const mix = (a, b, p) => a + (b - a) * p;
  const out = (p) => 1 - Math.pow(1 - p, 4);
  const inOut = (p) => (p < 0.5 ? 4 * p ** 3 : 1 - 4 * (1 - p) ** 3);
  const settle = (p) => 1 + 2.2 * Math.pow(p - 1, 3) + 1.2 * Math.pow(p - 1, 2);   // a small push past, then home
  const rng = (seed) => () => ((seed = (seed * 16807) % 2147483647) / 2147483647);

  // ---- the set, painted once ---------------------------------------------------------------

  function hangar() {                          // slate wall with panel seams, chequer and warm-to-cold light
    const c = document.createElement("canvas"), k = 0.6;       // smaller: it is soft
    c.width = Math.ceil(W * k); c.height = Math.ceil(Hh * k);
    const g = c.getContext("2d"), r = rng(23), w = c.width, h = c.height, u = Math.max(w, h);
    g.fillStyle = INK; g.fillRect(0, 0, w, h);
    const l = g.createRadialGradient(w / 2, h * 0.38, 0, w / 2, h * 0.38, u * 0.6);
    l.addColorStop(0, "rgba(58,92,106,.55)"); l.addColorStop(0.5, "rgba(32,50,60,.3)"); l.addColorStop(1, "rgba(14,21,26,0)");
    g.fillStyle = l; g.fillRect(0, 0, w, h);
    g.strokeStyle = "rgba(180,205,216,.09)"; g.lineWidth = 1;
    for (let i = 0; i < 13; i++) {             // seams: straight runs with one chamfer
      const y = h * (i + 0.5) / 13, x = w * (0.1 + r() * 0.8), n = u * 0.025 * (r() < 0.5 ? -1 : 1);
      g.beginPath(); g.moveTo(0, y); g.lineTo(x, y); g.lineTo(x + Math.abs(n), y + n); g.lineTo(w, y + n); g.stroke();
      if (i % 2) { g.beginPath(); g.moveTo(x, y); g.lineTo(x, y - h / 13); g.stroke(); }
    }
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
    ctx.strokeStyle = WHITE; ctx.lineCap = "round";                                   // speed streaks
    const r = rng(5);
    for (let i = 0; i < 26; i++) {
      const y = r() * Hh, n = (60 + r() * 240) * S, v = 700 + r() * 1100, x = (r() * W * 2 + t * v * S) % (W * 1.6) - W * 0.3;
      ctx.globalAlpha = (0.05 + r() * 0.12) * (1 - 0.6 * span(t, BOOT, NAME)); ctx.lineWidth = (0.8 + r() * 1.6) * S;
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x - n, y); ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }

  function ring(t) {                           // the ring from the badge, drawn round the head
    const p = inOut(span(t, 0.15, 1.5)), on = out(span(t, BOOT, BOOT + 0.6)), turn = t * 0.35;
    ctx.lineCap = "butt";
    ctx.globalAlpha = 0.5 * p; ctx.fillStyle = "#121A20"; ctx.beginPath(); ctx.arc(0, 0, 47, 0, 7); ctx.fill();
    ctx.globalAlpha = 0.8; ctx.strokeStyle = STEEL; ctx.lineWidth = 0.6; arc(47, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * p);
    ctx.globalAlpha = p; ctx.fillStyle = STEEL;
    for (const s of [-1, 1]) for (let i = 0; i < 9; i += 2) ctx.fillRect(s * 42 - 3.6 + (i % 3) * 2.4, -3.6 + ((i / 3) | 0) * 2.4, 2.4, 2.4);
    ctx.globalAlpha = on; ctx.strokeStyle = CYAN; ctx.lineWidth = 1.5;
    for (const k of [2.6, 5.75]) arc(50.5, k + turn, k + turn + 1.1 * on);
    ctx.strokeStyle = AMBER; ctx.lineWidth = 0.7;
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
    const boot = span(t, BOOT, BOOT + 0.5), p = out(span(t, EYES, EYES + 0.4));
    const v = ctx.createLinearGradient(0, -5, 0, 13);
    v.addColorStop(0, "#061014"); v.addColorStop(1, `rgb(18,${mix(26, 66, boot) | 0},${mix(32, 78, boot) | 0})`);
    ctx.fillStyle = v; ctx.fill(H.VISOR);
    for (const s of [1, -1]) {
      ctx.save(); ctx.scale(s, 1);
      if (boot) { ctx.strokeStyle = CYAN; ctx.lineWidth = 0.95; ctx.lineCap = "butt"; ctx.setLineDash([40 * inOut(boot), 60]); ctx.stroke(H.HUD); ctx.setLineDash([]); }
      if (p) {
        const g = ctx.createRadialGradient(-10, 4.1, 0, -10, 4.1, 13);
        g.addColorStop(0, `rgba(255,176,46,${0.6 * p})`); g.addColorStop(1, "rgba(255,176,46,0)");
        ctx.fillStyle = g; ctx.fillRect(-24, -9, 27, 27);
        ctx.translate(-10, 4.1);
        for (const [k, col] of [[1, AMBER], [0.55, "#FFF1C2"]]) {
          ctx.save(); ctx.scale(k, k * p); ctx.translate(10, -4.1); ctx.fillStyle = col; ctx.fill(H.EYE); ctx.restore();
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
    ctx.strokeStyle = CYAN; ctx.lineWidth = 1.4; ctx.lineJoin = "round"; ctx.stroke(H.EDGE); ctx.globalAlpha = 1;
    for (let i = 0; i < H.PARTS; i++) {
      if (i === 1) ears(t);
      else part(t, i, () => (i === H.GLASS ? eyes(t) : H.draw(ctx, i, i)));
    }
    ctx.restore();
  }

  // Wordmark and kanji side by side, a lit line between the tagline and the credit.
  function words(t) {
    const h = 128 * S, k = h / 700, kj = h / 960, gap = 34 * S, w = 1791 * k + gap + 1000 * kj, x = W / 2 - w / 2, y = Hh * 0.33 + 268 * S;
    const slide = (at, from, draw) => {
      const p = out(span(t, NAME + at, NAME + at + 0.55));
      if (p) { ctx.save(); ctx.globalAlpha = Math.min(1, p * 1.4); ctx.translate((1 - p) * from * S, 0); draw(p); ctx.restore(); }
    };
    slide(0, -220, () => { ctx.translate(x, y); ctx.scale(k, k); ctx.fillStyle = WHITE; ctx.fill(WORD); });
    slide(0.14, 220, () => { ctx.translate(x + 1791 * k + gap, y - 24 * kj); ctx.scale(kj, kj); ctx.fillStyle = AMBER; ctx.fill(H.KANJI); });
    const line = y + h + 34 * S, dash = 34 * S;
    slide(0.3, 0, (p) => {
      ctx.fillStyle = CYAN;
      for (let q = 0; q < w * p; q += dash * 1.6) ctx.fillRect(x + q, line, Math.min(dash, w * p - q), 5 * S);
    });
    ctx.textBaseline = "middle"; ctx.textAlign = "left";
    slide(0.4, 0, () => {                      // spread the tagline to the exact width of the name
      ctx.font = `600 condensed ${30 * S}px ${FONT}`; ctx.fillStyle = WHITE;
      let free = w; for (const ch of TAGLINE) free -= ctx.measureText(ch).width;
      let at = x; for (const ch of TAGLINE) { ctx.fillText(ch, at, line + 42 * S); at += ctx.measureText(ch).width + free / (TAGLINE.length - 1); }
    });
    slide(0.6, 0, () => {
      ctx.textAlign = "center"; ctx.font = `500 ${26 * S}px ${FONT}`; ctx.fillStyle = "#A9B8C1";
      ctx.fillText(CREDIT, W / 2, line + 98 * S);
    });
  }

  function scene(t) { wall(t); head(t); words(t); }

  // The hatch: the last picture is kept once, then its two halves slide apart along the seam.
  function hatch(t) {
    if (!still) {
      scene(OPEN); still = document.createElement("canvas"); still.width = cv.width; still.height = cv.height;
      still.getContext("2d").drawImage(cv, 0, 0);
      ctx.clearRect(0, 0, W, Hh);
    }
    const p = inOut(span(t, OPEN, END)), n = Math.min(W, Hh) * 0.09, m = W / 2;
    for (const s of [-1, 1]) {
      const edge = [[m + n, -9], [m + n, Hh * 0.28], [m - n, Hh * 0.28 + n * 2], [m - n, Hh * 0.72], [m, Hh * 0.72 + n], [m, Hh + 9]];
      ctx.save(); ctx.translate(s * p * (m + n * 1.3), 0);
      ctx.beginPath(); edge.forEach(([x, y]) => ctx.lineTo(x, y));
      ctx.lineTo(s < 0 ? -9 : W + 9, Hh + 9); ctx.lineTo(s < 0 ? -9 : W + 9, -9); ctx.closePath();
      ctx.save(); ctx.clip(); ctx.drawImage(still, 0, 0, W, Hh); ctx.restore();
      ctx.beginPath(); edge.forEach(([x, y]) => ctx.lineTo(x, y));
      ctx.strokeStyle = CYAN; ctx.globalAlpha = Math.min(1, p * 12); ctx.lineWidth = 5 * S; ctx.lineJoin = "miter"; ctx.stroke();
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
