"use strict";
// The opening for windows that don't have the full-screen one (splash.html): the emblem's red
// road climbs the mountain, the name lands, then the reactor grows from the centre. About 2.6 s,
// click or any key skips it. The drawing is in panel.html, the motion in panel.css. Off when
// Windows animations are off.

(() => {
  const intro = document.getElementById("intro");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  let timer = 0, done = false;

  function finish() {
    if (done) return;
    done = true;
    clearTimeout(timer);
    intro.classList.add("leave");
    Core.spawn();
    setTimeout(() => { intro.classList.remove("play", "leave"); }, 480);
    removeEventListener("keydown", finish, true);
  }

  function play() {
    if (reduce.matches || window.__NO_INTRO) return;   // the desktop app plays splash.html instead
    done = false;
    intro.classList.remove("play", "leave");
    void intro.offsetWidth;                      // restart every animation
    intro.classList.add("play");
    timer = setTimeout(finish, 2600);
    intro.addEventListener("click", finish, { once: true });
    addEventListener("keydown", finish, true);
  }

  window.playIntro = play;
  document.addEventListener("DOMContentLoaded", play);
})();
