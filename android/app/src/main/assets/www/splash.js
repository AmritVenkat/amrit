"use strict";
// The sign-in opening: a full-screen, see-through window over the desktop (desktop/src/main.rs,
// open_splash). Night on a mountain pass. One headlight climbs the hairpins and leaves a red line
// of tail light; the camera pulls back, the line turns out to be the T of the Touge emblem, the
// mountain catches the light, and the name lands under it. Then the road opens onto the desktop.
// One canvas and one clock: draw(t) paints any moment, so nothing drifts when the laptop is busy.
// The phone app shows the same two files in a frame (opening.js there): keep both copies equal.
// Click or any key skips it. Not shown when Windows animations are off. Nothing flashes.

(() => {
  const CLIMB = 0.35, TOP = 2.35, CROSS = 2.2, LIGHT = 2.55, NAME = 2.95, OPEN = 4.75, END = 5.5;
  const RED = "#D7141A", INK = "#0A0B0D", WHITE = "#F1ECE2", GREY = "#3A3E43";
  const TAGLINE = "THE MOUNTAIN IS THE JOURNEY.", CREDIT = "Built by Amrit";
  const FONT = 'Bahnschrift, "sans-serif-condensed", "Roboto Condensed", "Segoe UI", sans-serif';
  // the brand's own drawings: emblem 1000 x 880, wordmark 1791 x 700, touge kanji 1000 x 1000
  const MOUNT = new Path2D("M507 52L502 49L498 49L493 52L355 284L645 284ZM8 867L8 875L15 880L253 880L255 849L261 818L272 790L288 763L308 740L331 720L357 704L383 694L551 639L555 635L555 628L551 623L518 608L494 591L473 569L454 540L444 512L439 488L439 400L286 400ZM984 880L989 879L992 875L993 871L992 866L714 400L561 400L562 469L567 484L578 494L615 509L643 529L665 554L681 584L687 606L689 622L690 645L687 662L681 684L674 699L666 714L652 732L630 751L606 766L425 835L416 842L409 853L407 863L407 880Z");
  const ROAD = new Path2D("M701 300L299 300L249 384L456 384L454 481L459 508L466 529L480 552L497 572L522 592L562 611L569 620L572 632L568 645L558 653L381 711L360 721L340 733L313 758L293 784L280 814L271 850L269 880L391 880L391 861L394 847L403 833L415 823L599 751L625 735L647 713L662 687L672 659L674 628L669 599L657 571L636 544L608 523L569 507L560 500L552 490L546 469L544 384L751 384Z");
  const WORD = new Path2D("M69 0H287L356 116H236V700H120V116H0ZM480 0H602a104 104 0 0 1 104 104V596a104 104 0 0 1 -104 104H480a104 104 0 0 1 -104 -104V104a104 104 0 0 1 104 -104ZM514 116a22 22 0 0 0 -22 22V562a22 22 0 0 0 22 22H568a22 22 0 0 0 22 -22V138a22 22 0 0 0 -22 -22ZM750 0H866V562a22 22 0 0 0 22 22H942a22 22 0 0 0 22 -22V0H1080V596a104 104 0 0 1 -104 104H854a104 104 0 0 1 -104 -104ZM1228 0H1350a104 104 0 0 1 104 104V212L1338 143V138a22 22 0 0 0 -22 -22H1262a22 22 0 0 0 -22 22V562a22 22 0 0 0 22 22H1316a22 22 0 0 0 22 -22V414H1291V322H1454V596a104 104 0 0 1 -104 104H1228a104 104 0 0 1 -104 -104V104a104 104 0 0 1 104 -104ZM1498 0H1721L1790 116H1614V304H1686L1746 404H1614V584H1790L1721 700H1498Z");
  const KANJI = new Path2D("M768 307V332H969V474H541V332H576V111H768V177H921V307ZM354 644H376V150H520V833H197V873H37V150H197V644H217V115H354ZM546 635V496H963V635H769L859 661Q882 667 906 674Q930 682 954 688L916 834Q818 796 764 779V882H579V635Z");
  // the road's two edges, foot to summit, so it can be drawn only as far as the rider has come
  const EDGES = [[269, 880, 391, 880], [272, 846, 393, 850], [283, 808, 399, 841], [313, 758, 409, 828], [345, 730, 425, 819],
    [381, 711, 455, 807], [470, 682, 545, 773], [540, 659, 625, 735], [560, 648, 662, 687], [572, 632, 674, 628], [564, 613, 657, 571],
    [548, 604, 636, 544], [518, 589, 602, 520], [480, 552, 569, 507],
    [462, 515, 550, 485], [454, 481, 545, 450], [456, 384, 544, 384], [456, 300, 544, 300]];

  const cv = document.getElementById("stage"), ctx = cv.getContext("2d");
  let W, H, S, topo, ridges, stars, run, cut;

  const clamp = (x) => Math.min(1, Math.max(0, x));
  const span = (t, a, b) => clamp((t - a) / (b - a));
  const mix = (a, b, p) => a + (b - a) * p;
  const out = (p) => 1 - Math.pow(1 - p, 4);
  const inOut = (p) => (p < 0.5 ? 4 * p ** 3 : 1 - 4 * (1 - p) ** 3);
  const rng = (seed) => () => ((seed = (seed * 16807) % 2147483647) / 2147483647);

  // ---- the set, painted once ---------------------------------------------------------------

  function contours() {                        // a survey map of the pass: rings round three summits
    const c = document.createElement("canvas"), k = 0.5;       // half size: it is faint and soft
    c.width = Math.ceil(W * 1.15 * k); c.height = Math.ceil(H * 1.15 * k);
    const g = c.getContext("2d"), u = Math.max(W, H) * k;
    const hills = [[0.2, 0.3, 1, 1.7], [0.86, 0.22, 0.8, 4.1], [0.72, 0.95, 0.9, 2.6]];
    g.strokeStyle = GREY;
    hills.forEach(([x, y, size, ph], n) => {
      g.save();                                // each hill keeps to its own side of the valley
      g.beginPath();
      hills.forEach(([x2, y2], m) => {
        if (m === n) return;
        const mx = (x + x2) / 2 * c.width, my = (y + y2) / 2 * c.height, a = Math.atan2((y2 - y) * c.height, (x2 - x) * c.width);
        const p = new Path2D(), far = u * 3, cs = Math.cos(a), sn = Math.sin(a);
        p.moveTo(mx - sn * far, my + cs * far); p.lineTo(mx + sn * far, my - cs * far);
        p.lineTo(mx + sn * far - cs * far, my - cs * far - sn * far); p.lineTo(mx - sn * far - cs * far, my + cs * far - sn * far); p.closePath();
        g.clip(p);
      });
      for (let i = 1; i < 26; i++) {
        const r = u * size * 0.024 * i;
        g.lineWidth = i % 5 ? 0.6 : 1.3; g.globalAlpha = i % 5 ? 0.55 : 0.9;
        g.beginPath();
        for (let q = 0; q <= 90; q++) {
          const a = (q / 90) * Math.PI * 2;
          const rr = r * (1 + 0.2 * Math.sin(a * 2 + ph) + 0.09 * Math.sin(a * 3 + ph * 2 + i * 0.09) + 0.045 * Math.sin(a * 7 + ph + i * 0.16));
          g.lineTo(x * c.width + Math.cos(a) * rr * 1.25, y * c.height + Math.sin(a) * rr);
        }
        g.stroke();
      }
      g.restore();
    });
    return c;
  }

  function ridge(seed, base, height, step) {   // one mountain skyline, all straight edges
    const r = rng(seed), p = new Path2D();
    let x = -0.2 * W, up = true;
    p.moveTo(x, H * 1.6);
    while (x < W * 1.3) {
      p.lineTo(x, H * (base - (up ? 0.45 + r() * 0.55 : r() * 0.3) * height));
      x += step * W * (0.5 + r()); up = !up;
    }
    p.lineTo(x, H * 1.6); p.closePath();
    return p;
  }

  function setup() {
    const dpr = Math.min(devicePixelRatio || 1, 1.5);
    W = innerWidth; H = innerHeight; S = H > W ? Math.min(W / 760, H / 900) : Math.min(W / 1600, H / 900);
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    topo = contours();
    const wide = H > W ? 2.2 : 1;
    ridges = [[ridge(17, 0.66, 0.34, 0.09 * wide), "#14171B", 0.05], [ridge(53, 0.8, 0.3, 0.07 * wide), "#0F1215", 0.12], [ridge(91, 0.98, 0.26, 0.05 * wide), "#070809", 0.3]];
    const r = rng(7);
    stars = Array.from({ length: 70 }, () => [r() * W, r() * H * 0.5, 0.5 + r() * 1.1, 0.15 + r() * 0.5]);
    run = [0];                                 // how far along the road each pair of edges is
    for (let i = 1; i < EDGES.length; i++) {
      const [a, b, c, d] = EDGES[i], [e, f, g, h] = EDGES[i - 1];
      run.push(run[i - 1] + Math.hypot((a + c - e - g) / 2, (b + d - f - h) / 2));
    }
    cut = new Path2D();                        // the winding way through to the desktop
    cut.moveTo(W * 0.42, H * 1.15);
    cut.bezierCurveTo(W * 0.42, H * 0.8, W * 0.66, H * 0.82, W * 0.62, H * 0.6);
    cut.bezierCurveTo(W * 0.58, H * 0.4, W * 0.38, H * 0.42, W * 0.42, H * 0.2);
    cut.bezierCurveTo(W * 0.45, H * 0.05, W * 0.52, H * 0.02, W * 0.52, -H * 0.15);
  }

  // ---- the shots ---------------------------------------------------------------------------

  const climbed = (t) => inOut(span(t, CLIMB, TOP)) * run[run.length - 1];

  // The camera rides behind the headlight, then pulls back to the finished emblem.
  function camera(t) {
    const p = inOut(span(t, 0.7, LIGHT + 0.15)), k = Math.exp(mix(Math.log(H / 400), Math.log(425 * S / 880), p));
    const e = edgeAt(climbed(t))[1], fx = mix((e[0] + e[2]) / 2, 500, p), fy = mix((e[1] + e[3]) / 2, 440, p);
    return { k, x: W / 2 - fx * k, y: H * mix(0.66, 0.35, p) - fy * k };
  }

  function night(t) {
    ctx.fillStyle = INK; ctx.fillRect(0, 0, W, H);
    const drift = t * 7 * S;
    ctx.globalAlpha = 0.75 * out(span(t, 0, 0.8));
    ctx.drawImage(topo, -W * 0.07 - drift, -H * 0.07 - drift * 0.4, W * 1.15, H * 1.15);
    ctx.fillStyle = WHITE;
    for (const [x, y, r, a] of stars) { ctx.globalAlpha = a * out(span(t, 0, 0.8)); ctx.fillRect(x, y, r, r); }
    ctx.globalAlpha = 1;
    const g = ctx.createRadialGradient(W / 2, H * 0.62, 0, W / 2, H * 0.62, Math.max(W, H) * 0.55);
    g.addColorStop(0, "rgba(120,14,18,.34)"); g.addColorStop(1, "rgba(10,11,13,0)");
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  }

  function range(t, from, to) {                // ridges slide past at their own speeds as we climb
    const p = inOut(span(t, 0, LIGHT + 0.2));
    for (let i = from; i < to; i++) {
      const [path, fill, par] = ridges[i];
      ctx.save(); ctx.translate((0.5 - p) * W * par * 0.8, p * H * par * 1.1);
      ctx.fillStyle = fill; ctx.fill(path); ctx.restore();
    }
  }

  function edgeAt(d) {
    let i = 1;
    while (i < run.length - 1 && run[i] < d) i++;
    const u = clamp((d - run[i - 1]) / (run[i] - run[i - 1]));
    return [i, EDGES[i].map((v, n) => mix(EDGES[i - 1][n], v, u))];
  }

  function emblem(t, cam) {
    const px = 1 / cam.k, lit = inOut(span(t, LIGHT - 0.25, LIGHT + 0.4)), gone = span(t, CLIMB, TOP);
    ctx.save(); ctx.translate(cam.x, cam.y); ctx.scale(cam.k, cam.k);
    const night = ctx.createLinearGradient(0, 50, 0, 880);
    night.addColorStop(0, "#2A2E33"); night.addColorStop(1, "#15181B");
    ctx.fillStyle = night; ctx.fill(MOUNT);
    ctx.strokeStyle = "rgba(241,236,226,.28)"; ctx.lineWidth = 1.5 * px; ctx.lineJoin = "round"; ctx.stroke(MOUNT);
    if (lit > 0) {                             // first light comes down from the summit
      ctx.save(); ctx.beginPath(); ctx.moveTo(-200, -200); ctx.lineTo(1200, -200);
      const y = mix(-160, 1240, lit); ctx.lineTo(1200, y - 220); ctx.lineTo(-200, y); ctx.closePath(); ctx.clip();
      ctx.fillStyle = WHITE; ctx.fill(MOUNT); ctx.restore();
    }
    if (gone <= 0) return ctx.restore();
    if (gone < 1) {
      const d = climbed(t), [i, e] = edgeAt(d), done = [...EDGES.slice(0, i), e];
      ctx.strokeStyle = "rgba(241,236,226,.16)"; ctx.lineWidth = 2 * px;       // the road ahead, unlit
      ctx.beginPath();
      for (const s of [0, 2]) EDGES.forEach((q, n) => (n ? ctx.lineTo(q[s], q[s + 1]) : ctx.moveTo(q[s], q[s + 1])));
      ctx.stroke();
      ctx.beginPath();
      done.forEach((q, n) => (n ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1])));
      done.reverse().forEach((q) => ctx.lineTo(q[2], q[3])); ctx.closePath();
      ctx.fillStyle = RED; ctx.fill();
      rider(e, edgeAt(d + 14)[1], px, Math.min(1, gone * 8, (1 - gone) * 8));
    } else {
      const c = out(span(t, CROSS + 0.15, CROSS + 0.6)), half = mix(44, 260, c);
      ctx.save(); ctx.beginPath(); ctx.rect(500 - half, 290, half * 2, 96); ctx.rect(200, 384, 600, 520); ctx.clip();
      ctx.fillStyle = RED; ctx.fill(ROAD); ctx.restore();
    }
    ctx.restore();
  }

  function rider(e, next, px, a) {             // a headlight and the light it throws ahead
    const x = (e[0] + e[2]) / 2, y = (e[1] + e[3]) / 2, ang = Math.atan2((next[1] + next[3]) / 2 - y, (next[0] + next[2]) / 2 - x);
    ctx.save(); ctx.translate(x, y); ctx.globalAlpha = a; ctx.globalCompositeOperation = "lighter";
    ctx.save(); ctx.rotate(ang);
    let g = ctx.createRadialGradient(0, 0, 0, 0, 0, 190);
    g.addColorStop(0, "rgba(255,240,214,.6)"); g.addColorStop(1, "rgba(255,240,214,0)");
    ctx.fillStyle = g; ctx.beginPath(); ctx.moveTo(0, -5); ctx.lineTo(190, -62); ctx.lineTo(190, 62); ctx.lineTo(0, 5); ctx.fill(); ctx.restore();
    g = ctx.createRadialGradient(0, 0, 0, 0, 0, 46);
    g.addColorStop(0, "rgba(255,248,232,1)"); g.addColorStop(0.16, "rgba(255,240,214,.85)"); g.addColorStop(1, "rgba(215,20,26,0)");
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(0, 0, 46, 0, 7); ctx.fill();
    ctx.restore();
  }

  // Wordmark and kanji side by side, a red centre line between the tagline and the credit.
  function words(t) {
    const h = 128 * S, k = h / 700, kj = h / 880, gap = 34 * S, w = 1791 * k + gap + 1000 * kj, x = W / 2 - w / 2, y = H * 0.35 + 262 * S;
    const slide = (at, from, draw) => {
      const p = out(span(t, NAME + at, NAME + at + 0.55));
      if (p) { ctx.save(); ctx.globalAlpha = Math.min(1, p * 1.4); ctx.translate((1 - p) * from * S, 0); draw(p); ctx.restore(); }
    };
    slide(0, -220, () => { ctx.translate(x, y); ctx.scale(k, k); ctx.fillStyle = WHITE; ctx.fill(WORD); });
    slide(0.14, 220, () => { ctx.translate(x + 1791 * k + gap, y - 60 * kj); ctx.scale(kj, kj); ctx.fillStyle = RED; ctx.fill(KANJI); });
    const line = y + h + 34 * S, dash = 34 * S;
    slide(0.3, 0, (p) => {
      ctx.fillStyle = RED;
      for (let q = 0; q < w * p; q += dash * 1.6) ctx.fillRect(x + q, line, Math.min(dash, w * p - q), 5 * S);
    });
    ctx.textBaseline = "middle"; ctx.textAlign = "left";
    slide(0.4, 0, () => {                      // spread the tagline to the exact width of the name
      ctx.font = `600 condensed ${30 * S}px ${FONT}`; ctx.fillStyle = WHITE;
      let free = w; for (const ch of TAGLINE) free -= ctx.measureText(ch).width;
      let at = x; for (const ch of TAGLINE) { ctx.fillText(ch, at, line + 42 * S); at += ctx.measureText(ch).width + free / (TAGLINE.length - 1); }
    });
    slide(0.6, 0, () => {
      ctx.textAlign = "center"; ctx.font = `500 ${26 * S}px ${FONT}`; ctx.fillStyle = "#B9B5AD";
      ctx.fillText(CREDIT, W / 2, line + 98 * S);
    });
  }

  function open(t) {                           // the road widens until only the desktop is left
    const p = span(t, OPEN, END), grow = p * p * p, wide = mix(0, Math.hypot(W, H) * 2.1, grow) + 60 * S * out(clamp(p * 4));
    ctx.lineCap = "butt"; ctx.lineJoin = "round";
    ctx.strokeStyle = RED; ctx.lineWidth = wide + 26 * S; ctx.stroke(cut);
    ctx.strokeStyle = INK; ctx.lineWidth = wide + 12 * S; ctx.stroke(cut);
    ctx.globalCompositeOperation = "destination-out"; ctx.strokeStyle = "#000"; ctx.lineWidth = wide; ctx.stroke(cut);
    ctx.globalCompositeOperation = "source-over";
  }

  // ---- the clock ---------------------------------------------------------------------------

  function draw(t) {
    ctx.clearRect(0, 0, W, H);
    night(t); range(t, 0, 2); emblem(t, camera(t)); range(t, 2, 3); words(t);
    if (t > OPEN) open(t);
    const cover = Math.min(out(span(t, 0, 0.3)), 1 - span(t, END - 0.12, END));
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
