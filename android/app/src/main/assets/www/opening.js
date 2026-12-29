"use strict";
// Plays the opening (splash.html, the same files as on the laptop) over the page when the app
// starts. A tap skips it. The frame is emptied afterwards, so it keeps no memory. The switch is
// in Settings and lives on this phone only.

(() => {
  const KEY = "opening_off", frame = document.getElementById("opening");
  let timer = 0;
  const off = () => { try { return localStorage.getItem(KEY) === "1"; } catch { return false; } };
  const close = () => { clearTimeout(timer); frame.hidden = true; frame.removeAttribute("src"); };
  const play = () => {
    clearTimeout(timer);
    frame.src = "splash.html?character=" + window.Hero.now.id; frame.hidden = false;
    timer = setTimeout(close, 12000);            // never stays over the app, whatever happens
  };
  addEventListener("message", (e) => { if (e.source === frame.contentWindow && e.data === "opening-done") close(); });
  document.addEventListener("DOMContentLoaded", () => {
    const b = document.getElementById("openingtoggle");
    const paint = () => { b.textContent = off() ? "Off" : "On"; b.setAttribute("aria-pressed", String(!off())); };
    b.onclick = () => { try { localStorage.setItem(KEY, off() ? "0" : "1"); } catch { /* no storage */ } paint(); };
    document.getElementById("openingplay").onclick = play;
    paint();
  });
  if (!off() && !matchMedia("(prefers-reduced-motion: reduce)").matches) play();
})();
