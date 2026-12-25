// Tiny, safe markdown for chat answers. Everything is HTML-escaped first; only the tags written
// here can appear in the result, and links can only be http(s). Links carry data-url: the page
// never navigates, panel.js hands the address to the app.

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
// a bare address is shown short: the site and the start of the path
function shortUrl(url) {
  const s = url.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "");
  return s.length > 42 && !/&[a-z#0-9]*$/.test(s.slice(0, 40)) ? s.slice(0, 40) + "…" : s;
}
function inline(s) {
  const held = [];      // finished links and code: later rules must not touch them
  const hold = (html) => `\u0001${held.push(html) - 1}\u0001`;
  const link = (url, label) => hold(`<a data-url="${url}" title="${url}">${label}</a>`);
  s = s.replace(/&lt;br\s*\/?&gt;/gi, "<br>");
  s = s.replace(/`([^`\n]+)`/g, (_, c) => hold(`<code>${c}</code>`));
  s = s.replace(/\[([^\]\n\u0001]+)\]\((?:&lt;)?(https?:\/\/(?:(?!&gt;)[^\s)\u0001])+)(?:&gt;)?\)/g, (_, t, u) => link(u, t));
  s = s.replace(/&lt;(https?:\/\/(?:(?!&gt;)[^\s\u0001])+)&gt;/g, (_, u) => link(u, shortUrl(u)));
  s = s.replace(/https?:\/\/(?:(?!&quot;|&lt;|&gt;|&#39;)[^\s<\u0001])+/g, (u) => {
    const tail = (u.match(/[.,;:!?)\]*]+$/) || [""])[0];
    const url = u.slice(0, u.length - tail.length);
    return link(url, shortUrl(url)) + tail;
  });
  s = s.replace(/\*\*([^*\n]+)\*\*/g, "<b>$1</b>");
  s = s.replace(/(^|[^*\w])\*([^*\n]+)\*/g, '$1<i class="em">$2</i>');
  return s.replace(/\u0001(\d+)\u0001/g, (_, i) => held[+i]);
}

const cells = (row) => row.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
const isRule = (row) => /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(row || "") && row.includes("|");

function md(text) {
  const parts = esc(String(text).replace(/\u0001/g, "")).split("```");
  let out = "";
  parts.forEach((part, i) => {
    if (i % 2) { out += "<pre><code>" + part.replace(/^[a-z]*\n/, "") + "</code></pre>"; return; }
    let list = null;
    const close = () => { if (list) { out += `</${list}>`; list = null; } };
    let para = [];
    const flush = () => { if (para.length) { out += "<p>" + para.map(inline).join("<br>") + "</p>"; para = []; } };
    const lines = part.split(/\r?\n/);
    for (let n = 0; n < lines.length; n++) {
      const line = lines[n];
      if (line.includes("|") && isRule(lines[n + 1])) {
        flush(); close();
        const head = cells(line);
        out += `<div class="table"><table><thead><tr>${head.map((c) => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>`;
        for (n += 2; n < lines.length && lines[n].includes("|"); n++) {
          const row = cells(lines[n]);
          out += "<tr>" + head.map((_, k) => `<td>${inline(row[k] || "")}</td>`).join("") + "</tr>";
        }
        n--;
        out += "</tbody></table></div>";
        continue;
      }
      const h = line.match(/^(#{1,6})\s+(.*)/);
      const ul = line.match(/^\s*[-*•]\s+(.*)/);
      const ol = line.match(/^\s*(\d+)[.)]\s+(.*)/);
      if (h) { flush(); close(); out += `<h${h[1].length > 2 ? 4 : 3}>${inline(h[2])}</h${h[1].length > 2 ? 4 : 3}>`; }
      else if (ul || ol) {
        flush();
        const kind = ul ? "ul" : "ol";
        if (list !== kind) {
          close();
          // models often split one numbered list with bullets: keep the numbering going
          out += ol && ol[1] !== "1" ? `<ol start="${ol[1]}">` : `<${kind}>`;
          list = kind;
        }
        out += "<li>" + inline(ul ? ul[1] : ol[2]) + "</li>";
      } else if (!line.trim()) { flush(); close(); }
      else { close(); para.push(line); }
    }
    flush(); close();
  });
  return out;
}
