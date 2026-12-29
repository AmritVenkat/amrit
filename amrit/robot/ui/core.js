"use strict";
// Core view: the reactor (a sphere of ~1600 sparks around a bright core, set in
// turning display rings, inside a tachometer) plus the HUD cards around it. It shows
// what the assistant is doing:
//   standby  slow turn, soft breathing          thinking  sparks pull in, lights run the rings
//   working  fast spin, the needle near the top  speaking  the shell ripples with the words
//   needs you  warm                               offline   grey, dim, almost still
// Motion rules: values glide toward their targets (frame-rate independent), constant
// spin is linear, nothing flashes faster than a few times a second, and with reduced
// motion on it draws one still frame per state change.

const Core = (() => {
  const N = 1600;
  const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  let COLORS, LIVE, WARM, PALE;
  function recolor() {                          // the character's colours
    const h = Hero.now, [, voice, think, , , , error, off] = h.glow.map(rgb);
    LIVE = rgb(h.accent); WARM = rgb(h.warm); PALE = rgb(h.light).map((c) => c * 0.94 | 0);
    COLORS = { standby: LIVE, think, work: LIVE.map((c) => c + (255 - c) * 0.35 | 0), speak: voice, needs: WARM, off, error };
    if (ctx) kick();
  }
  const TARGET = {   // spin speed, jitter, shell scale, core glow
    standby: [0.18, 0.012, 1.0, 0.75], think: [0.35, 0.03, 0.9, 1.0], work: [1.25, 0.02, 1.02, 1.0],
    speak: [0.5, 0.05, 1.0, 1.0], needs: [0.22, 0.015, 1.0, 0.85], off: [0.05, 0.0, 0.96, 0.18],
    error: [0.3, 0.05, 1.0, 0.7],
  };
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  let canvas, ctx, w = 0, h = 0, dpr = 1;
  recolor();
  const pts = [];
  let mode = "standby", running = false, last = 0, t = 0, ry = 0;
  const cur = { speed: 0.18, jitter: 0.01, scale: 1, glow: 0.75, col: COLORS.standby };
  let spawn = 1, ripple = 0, flash = 0;

  function init() {
    canvas = document.getElementById("coreCanvas");
    if (!canvas) return;
    ctx = canvas.getContext("2d");
    const golden = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < N; i++) {
      const y = 1 - (i / (N - 1)) * 2, r = Math.sqrt(1 - y * y), th = golden * i;
      pts.push({ x: Math.cos(th) * r, y, z: Math.sin(th) * r, s: Math.random() * 6.28, k: 0.6 + Math.random() * 0.8 });
    }
    new ResizeObserver(resize).observe(canvas);
    document.addEventListener("visibilitychange", kick);
    resize();
  }

  function resize() {
    if (!canvas) return;
    dpr = window.devicePixelRatio || 1;
    w = canvas.clientWidth; h = canvas.clientHeight;
    canvas.width = Math.max(1, w * dpr); canvas.height = Math.max(1, h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (!running) frame(performance.now(), true);
  }

  function visible() {
    return canvas && !document.hidden && document.getElementById("view-core").classList.contains("on");
  }

  function kick() {
    if (reduce.matches) { frame(performance.now(), true); return; }
    if (!running && visible()) { running = true; last = performance.now(); requestAnimationFrame(loop); }
  }

  function loop(now) {
    if (!visible()) { running = false; return; }
    frame(now, false);
    requestAnimationFrame(loop);
  }

  const easeBack = (x) => { const c = 1.6; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };

  function frame(now, still) {
    if (!ctx || !w || !h) return;
    const dt = still ? 1 : Math.min(0.05, (now - last) / 1000);
    last = now;
    t += still ? 0 : dt;
    const k = still ? 1 : 1 - Math.exp(-dt * 3.5);          // glide toward targets
    const [ts, tj, tsc, tg] = TARGET[mode];
    cur.speed += (ts - cur.speed) * k; cur.jitter += (tj - cur.jitter) * k;
    cur.scale += (tsc - cur.scale) * k; cur.glow += (tg - cur.glow) * k;
    cur.col = cur.col.map((c, i) => c + (COLORS[mode][i] - c) * k);
    if (!still) {
      ry += cur.speed * dt;
      spawn = Math.min(1, spawn + dt / 1.3);
      ripple = Math.max(0, ripple - dt * 2.2);
      flash = Math.max(0, flash - dt * 2.5);
    }

    const cx = w / 2, cy = h / 2, R = Math.min(w, h) * 0.31;
    const breathe = reduce.matches ? 1 : 1 + 0.018 * Math.sin(t * 1.6);
    const think = mode === "think" ? (0.88 + 0.08 * Math.sin(t * 5)) : 1;
    const grow = reduce.matches ? 1 : Math.max(0.02, easeBack(spawn));
    const rad = R * cur.scale * breathe * grow * (mode === "think" ? think : 1);
    const cosY = Math.cos(ry), sinY = Math.sin(ry), tilt = 0.38 + 0.05 * Math.sin(t * 0.3);
    const cosX = Math.cos(tilt), sinX = Math.sin(tilt);
    const [r, g, b] = cur.col.map(Math.round);

    ctx.clearRect(0, 0, w, h);
    ctx.globalCompositeOperation = "lighter";

    // halo + core
    const glow = cur.glow + flash * 0.8;
    let gr = ctx.createRadialGradient(cx, cy, 0, cx, cy, rad * 1.35);
    gr.addColorStop(0, `rgba(${r},${g},${b},${0.10 * glow})`);
    gr.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = gr; ctx.fillRect(0, 0, w, h);
    const cr = rad * (0.30 + 0.04 * Math.sin(t * 2.2)) * (0.6 + 0.4 * glow) * grow;
    gr = ctx.createRadialGradient(cx, cy, 0, cx, cy, cr);
    gr.addColorStop(0, `rgba(255,255,255,${0.95 * glow})`);
    gr.addColorStop(0.35, `rgba(${Math.min(255, r + 120)},${Math.min(255, g + 30)},${Math.min(255, b + 10)},${0.75 * glow})`);
    gr.addColorStop(1, `rgba(${r},${g},${b},0)`);
    ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(cx, cy, cr, 0, 6.2832); ctx.fill();

    // the shell: points bucketed by depth so we change fillStyle 4 times, not 1600
    const buckets = [[], [], [], []];
    const speakAmp = mode === "speak" ? 0.04 + ripple * 0.06 : ripple * 0.05;
    for (const p of pts) {
      const j = 1 + cur.jitter * Math.sin(t * 3 * p.k + p.s) + speakAmp * Math.sin(t * 9 + p.y * 7 + p.s);
      let x = p.x * j, y = p.y * j, z = p.z * j;
      const x1 = x * cosY - z * sinY, z1 = x * sinY + z * cosY;
      const y1 = y * cosX - z1 * sinX, z2 = y * sinX + z1 * cosX;
      const persp = 2.6 / (2.6 - z2);
      const depth = (z2 + 1) / 2;
      buckets[Math.min(3, (depth * 4) | 0)].push(cx + x1 * rad * persp, cy + y1 * rad * persp, persp);
    }
    for (let i = 0; i < 4; i++) {
      const a = 0.12 + i * 0.22, list = buckets[i];
      ctx.fillStyle = `rgba(${r},${g},${b},${a})`;
      for (let q = 0; q < list.length; q += 3) {
        const s = 0.9 + list[q + 2] * 0.9 + i * 0.25;
        ctx.fillRect(list[q] - s / 2, list[q + 1] - s / 2, s, s);
      }
    }

    // working: an electric belt racing round the equator
    if (cur.speed > 0.6 && !reduce.matches) {
      const a = Math.min(1, (cur.speed - 0.6) / 0.6);
      ctx.strokeStyle = `rgba(${r},${g},${b},${0.55 * a})`;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      for (let i = 0; i <= 64; i++) {
        const th = ry * 2.2 + (i / 64) * Math.PI * 0.9;
        const x = Math.cos(th) * rad * 1.12, z = Math.sin(th) * rad * 1.12;
        const y1 = -z * sinX * 0.9;
        const jx = (Math.random() - 0.5) * 3, jy = (Math.random() - 0.5) * 3;
        i ? ctx.lineTo(cx + x + jx, cy + y1 + jy) : ctx.moveTo(cx + x, cy + y1);
      }
      ctx.stroke();
    }

    ctx.globalCompositeOperation = "source-over";
    // the display rings it sits in: broken circles that turn slowly against each other
    const ringR = R * 1.32, turn = reduce.matches ? 0 : t * 0.08;
    const GAPS = [[1.2, 3, 1.5, 0.22, 1.2], [1.27, 2, 2.6, 0.12, 5], [1.36, 4, 1.1, 0.16, 1.2], [1.5, 3, 1.7, 0.08, 1]];
    GAPS.forEach(([q, n, len, a, wide], k) => {
      ctx.strokeStyle = `rgba(${PALE},${a})`; ctx.lineWidth = wide; ctx.lineCap = "butt";
      for (let i = 0; i < n; i++) {
        const from = (k % 2 ? -1 : 1) * turn * (1 + k * 0.4) + (i / n) * 6.2832 + k;
        ctx.beginPath(); ctx.arc(cx, cy, ringR * q, from, from + len); ctx.stroke();
      }
    });
    // thinking: lights run round the rings, each with its trail
    if (mode === "think" && !reduce.matches) {
      GAPS.forEach(([q], k) => {
        const dir = k % 2 ? 1 : -1, head = -dir * t * (1.6 - k * 0.2) + k * 2.1;
        for (let i = 0; i < 9; i++) {
          const a = head + dir * i * 0.05, b = a + dir * 0.055;
          ctx.strokeStyle = `rgba(${LIVE},${0.9 * (1 - i / 9)})`; ctx.lineWidth = 3 - i * 0.2;
          ctx.beginPath(); ctx.arc(cx, cy, ringR * q, Math.min(a, b), Math.max(a, b)); ctx.stroke();
        }
        ctx.fillStyle = "#FFFFFF"; ctx.beginPath();
        ctx.arc(cx + Math.cos(head) * ringR * q, cy + Math.sin(head) * ringR * q, 2.6, 0, 6.2832); ctx.fill();
      });
    }

    // the tachometer round the sphere: 270 degrees of ticks, amber at the top end, and a
    // needle that follows how hard it is working
    const A0 = Math.PI * 0.75, SWEEP = Math.PI * 1.5;
    ctx.lineCap = "butt";
    for (let i = 0; i <= 54; i++) {
      const a = A0 + (i / 54) * SWEEP, big = i % 6 === 0, high = i >= 45;
      ctx.strokeStyle = high ? `rgba(${WARM},${big ? 1 : 0.75})` : `rgba(${PALE},${big ? 0.75 : 0.3})`;
      ctx.lineWidth = big ? 2.4 : 1.2;
      const l = big ? 13 : 6;
      ctx.beginPath(); ctx.moveTo(cx + Math.cos(a) * ringR, cy + Math.sin(a) * ringR);
      ctx.lineTo(cx + Math.cos(a) * (ringR + l), cy + Math.sin(a) * (ringR + l)); ctx.stroke();
    }
    ctx.strokeStyle = `rgba(${WARM},0.85)`; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.arc(cx, cy, ringR + 17, A0 + (45 / 54) * SWEEP, A0 + SWEEP); ctx.stroke();
    const rev = Math.min(1, cur.speed / 1.45) + (cur.speed > 0.6 && !reduce.matches ? 0.02 * Math.sin(t * 11) : 0);
    const na = A0 + Math.max(0, rev) * SWEEP;
    ctx.strokeStyle = `rgb(${r},${g},${b})`; ctx.lineWidth = 3; ctx.lineCap = "round";
    ctx.beginPath(); ctx.arc(cx, cy, ringR - 7, A0, na); ctx.stroke();
    ctx.lineWidth = 4;
    ctx.beginPath(); ctx.moveTo(cx + Math.cos(na) * (ringR - 20), cy + Math.sin(na) * (ringR - 20));
    ctx.lineTo(cx + Math.cos(na) * (ringR + 13), cy + Math.sin(na) * (ringR + 13)); ctx.stroke();
  }

  return {
    init,
    recolor,
    kick,
    setMode(m) {
      if (!TARGET[m] || m === mode) return;
      mode = m;
      if (reduce.matches) frame(performance.now(), true);
    },
    pulse() { ripple = 1; },
    flash() { flash = 1; },
    spawn() { spawn = 0; kick(); },
    center() {
      const r = canvas.getBoundingClientRect();
      return [r.left + r.width / 2, r.top + r.height / 2];
    },
  };
})();

// ---- HUD cards around the core -------------------------------------------------------
const CoreHud = (() => {
  let statsTimer = 0;
  const log = [];

  function setBar(id, pct, hot) {
    const b = document.getElementById(id);
    if (!b) return;
    b.style.width = (pct == null ? 0 : Math.max(2, Math.min(100, pct))) + "%";
    b.classList.toggle("hot", !!hot);
  }

  function stats() {
    if (!bridge || !document.getElementById("view-core").classList.contains("on") || document.hidden) return;
    bridge.sysStats((j) => {
      const s = JSON.parse(j);
      $("#sysCpu").textContent = s.cpu == null ? "--" : Math.round(s.cpu) + "%";
      setBar("sysCpuBar", s.cpu, s.cpu > 85);
      if (s.mem) {
        $("#sysMem").textContent = `${s.mem.used_gb} / ${s.mem.total_gb} GB`;
        setBar("sysMemBar", s.mem.percent, s.mem.percent > 90);
      }
      if (s.battery && s.battery.percent != null) {
        $("#sysBat").textContent = s.battery.percent + "%" + (s.battery.plugged ? " · plugged" : "");
        setBar("sysBatBar", s.battery.percent, s.battery.percent < 20 && !s.battery.plugged);
      } else { $("#sysBat").textContent = "mains"; setBar("sysBatBar", 100); }
    });
  }

  function kv(box, rows) {
    box.replaceChildren(...rows.flatMap(([k, v, cls]) => [el("dt", { text: k }), el("dd", { class: cls || "", text: v })]));
  }

  function link(st, setup) {
    const box = $("#hudLink");
    if (!box) return;
    kv(box, [
      ["Daemon", st.offline ? "offline" : "online", st.offline ? "bad" : "ok"],
      ["Brain", st.privacy ? "local only" : "cloud + local", st.privacy ? "warn" : "ok"],
      ["Google", setup ? (setup.google ? "connected" : "not connected") : "…", setup && setup.google ? "ok" : "warn"],
      ["Phone", setup ? (setup.ntfy ? "alerts on" : "off") : "…", setup && setup.ntfy ? "ok" : ""],
    ]);
  }

  function today(b) {
    const box = $("#hudToday");
    if (!box || !b) return;
    const rows = [];
    if (b.calendar.ok) {
      const next = b.calendar.data.find((e) => e.all_day || (e.start || "") >= new Date().toISOString().slice(0, 16));
      rows.push(["Next", next ? `${next.all_day ? "today" : next.start.slice(11, 16)} ${next.summary}` : "nothing booked"]);
    }
    if (b.tasks.ok) rows.push(["Tasks", `${b.tasks.data.length} open`, b.tasks.data.length ? "" : "ok"]);
    if (b.leetcode.ok) {
      const p = b.leetcode.data[0];
      rows.push(["Streak", `${p.streak} days${p.submitted_today ? " · done" : ""}`, p.submitted_today ? "ok" : "warn"]);
    }
    if (b.github.ok) {
      const f = (b.github.data.failing_ci || []).length;
      rows.push(["CI", f ? `${f} failing` : "all green", f ? "bad" : "ok"]);
    }
    kv(box, rows.length ? rows : [["Today", "connect Google for more"]]);
  }

  function pending(n) {
    const s = $("#hudPending");
    if (!s) return;
    s.textContent = n || 0;
    s.parentElement.classList.toggle("gold", n > 0);
  }

  function addLog(ev, animate) {
    if (!ev || ev.type === "heartbeat") return;
    log.unshift(ev);
    log.length = Math.min(log.length, 7);
    const ul = $("#miniLog");
    if (!ul) return;
    ul.replaceChildren(...log.map((e, i) => el("li", { class: (e.ok === false || e.type === "error" ? "err" : "") + (i === 0 && animate ? " new" : "") },
      el("span", { class: "t", text: clock(e.ts) }), el("span", { text: e.human || e.summary || e.type }))));
  }

  function start() {
    clearInterval(statsTimer);
    stats();
    statsTimer = setInterval(stats, 2000);
  }

  return { start, link, today, pending, addLog };
})();

function tickClock() {
  const d = new Date();
  const c = document.getElementById("clock");
  if (!c) return;
  c.textContent = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  document.getElementById("date").textContent = d.toLocaleDateString([], { weekday: "short", day: "numeric", month: "short" });
}
setInterval(tickClock, 1000);
document.addEventListener("DOMContentLoaded", () => { tickClock(); Core.init(); });
