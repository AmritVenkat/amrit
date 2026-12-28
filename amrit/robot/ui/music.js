// The Music tab: tells the desktop app where to lay Spotify's own player, and shows what plays
// in the top bar on every tab. Song names come from a web page: textContent only.
const Music = (() => {
  let on = false, off = false, wired = false, sent = "";
  let still = false, busy = false;        // tab at rest; one request at a time, or two players open

  function place() {
    if (!on || off || !still || busy) return;
    const r = $("#musicStage").getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return;
    const at = [r.left, r.top, r.width, r.height].join();
    if (at === sent) return;
    sent = at;
    busy = true;
    bridge.musicPlace(r).catch((e) => {
      $("#musicNote").textContent = `Spotify did not open: ${e}`;
    }).finally(() => {
      busy = false;
      if (!on) bridge.musicHide();         // left the tab while it opened
      else if (off) bridge.musicClose();
      else place();                        // the window changed size meanwhile
    });
  }

  function tab(show) {
    if (!wired) { on = show; return; }
    if (show) {
      on = true; off = false; sent = "";
      $("#musicNote").textContent = "Opening Spotify…";
      // after the tab's slide-in, so the player lands where the tab comes to rest
      setTimeout(() => { still = true; place(); }, reduced.matches ? 0 : 230);
    } else if (on) {
      on = still = false;
      bridge.musicHide();
    }
  }

  function paint(m) {
    const named = m.open && m.title;
    $("#now").hidden = !named;
    $("#now").classList.toggle("playing", m.playing);
    $("#nowText").textContent = named ? `${m.title} · ${m.artist}` : "";
    $("#nowSong").title = named ? `${m.title} · ${m.artist} (on Spotify)` : "";
    $("#nowPlay").setAttribute("aria-label", m.playing ? "Pause" : "Play");
    $("#nowPlay i").textContent = m.playing ? "\uE769" : "\uE768";
  }

  function wire() {
    if (!bridge.musicPlace) return;       // the old Qt window has no player
    wired = true;
    $("#musicTab").hidden = false;
    bridge.music.connect(paint);
    new ResizeObserver(place).observe($("#musicStage"));
    addEventListener("resize", place);
    $("#nowSong").addEventListener("click", () => showTab("music"));
    for (const b of $$(".now-key")) b.addEventListener("click", () => bridge.musicKey(b.dataset.key));
    $("#musicOff").addEventListener("click", () => {
      off = true; sent = "";
      bridge.musicClose();
      paint({ open: false });
      $("#musicNote").replaceChildren("Spotify is off. ",
        el("button", { class: "btn yes", text: "Turn on", onclick: () => tab(true) }));
    });
  }
  return { tab, wire, paint };
})();
