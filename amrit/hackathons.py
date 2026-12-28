"""Chat answers to "which hackathons close this week?", straight from Devpost and Unstop.

Web search returns old pages with no usable dates, so a model reading them lists expired
events. The two public feeds hold every open hackathon with its real deadline: the dates are
compared here and no model is involved. Anything this cannot answer returns None, and the
question goes to the web search as before.
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta

from amrit import feeds
from amrit.toolroute import MONTH_RE, MONTHS

SHOWN = 8
CACHE_S = 1800
_cache: dict = {"t": 0.0, "items": [], "failed": []}

# a bare "hack" only counts as a list ("all hack", "list of hacks"): it is also a trick or a verb
_HACK = re.compile(r"\b(hackathons?|hackthons?|hackatons?|buildathons?|devpost|unstop|"
                   r"(?:all|list|list of|open|upcoming|new)(?: the| my)? hacks?)\b", re.I)
_FIND = re.compile(
    r"\b(find|check|list|show|search|look|which|any|what|give|get|suggest|recommend|upcoming|open|"
    r"dead ?lin\w*|clos(?:e|es|ing)|regist\w*|submissions?|week|weekend|month|today|tomorrow|"
    r"good|best|new|online|are there)\b", re.I)
# about one event, the user's own things, or work for a model: not a listing question
_OTHER = re.compile(
    r"\b(how (?:do|to|can|should|does)|why|prepare|ideas?|write|explain|draft|plan|build|pitch|won|"
    r"win|winners?|mails?|e-?mails?|inbox|cards?|my|remind|calendar|tasks?|rules|teams?|"
    r"what (?:is|are) (?:a )?hackathons?)\b", re.I)
# places the two feeds do not cover, or an explicit "web:" / "local:"
_ELSEWHERE = re.compile(r"\b(devfolio|mlh|major league hacking|hackerearth|kaggle|hack2skill|"
                        r"dorahacks|lablab)\b|^\s*(web|search|local|offline)\s*:", re.I)
TOPICS = {
    "AI": r"\b(ai|ml|machine learning|artificial intelligence|llms?|gen ?ai|agents?|agentic)\b",
    "web3": r"\b(web ?3|blockchain|crypto|ethereum|solana|defi)\b",
    "beginner": r"\bbeginners?\b",
    "security": r"\b(cyber ?security|security|ctf|capture the flag)\b",
    "health": r"\b(health\w*|medical|medtech)\b",
    "fintech": r"\b(fintech|finance)\b",
    "game": r"\b(games?|gaming)\b",
}


@dataclass
class Window:
    start: date
    end: date
    label: str          # reads after "close": "this week (by Thu 31 Dec)"


def _day(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b}"


def _month_end(y: int, m: int) -> date:
    return date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)


def window(text: str, today: date) -> Window | None:
    """The deadline range the question names; None when it names none."""
    low = text.lower()
    if re.search(r"\btoday\b|\btonight\b", low):
        return Window(today, today, "today")
    if re.search(r"\btomorrow\b", low):
        d = today + timedelta(days=1)
        return Window(d, d, f"tomorrow ({_day(d)})")
    m = re.search(r"\b(?:next|within|in) (\d{1,2}) (day|week)s?\b", low)
    if m:
        end = today + timedelta(days=int(m.group(1)) * (7 if m.group(2) == "week" else 1))
        return Window(today, end, f"by {_day(end)}")
    monday = today - timedelta(days=today.weekday())
    if re.search(r"\bnext week\b", low):
        s = monday + timedelta(days=7)
        return Window(s, s + timedelta(days=6), f"next week ({_day(s)} to {_day(s + timedelta(days=6))})")
    if re.search(r"\bweekend\b", low):
        end = monday + timedelta(days=6)
        s = max(today, end - timedelta(days=1))
        return Window(s, end, f"this weekend (by {_day(end)})")
    if re.search(r"\bweek\b", low):
        end = today + timedelta(days=6)      # on a Friday "this week" means more than two days
        return Window(today, end, f"in the next 7 days (by {_day(end)})")
    if re.search(r"\bnext month\b", low):
        s = _month_end(today.year, today.month) + timedelta(days=1)
        return Window(s, _month_end(s.year, s.month), f"in {s:%B}")
    if re.search(r"\bmonth\b", low):
        end = _month_end(today.year, today.month)
        return Window(today, end, f"this month (by {_day(end)})")
    # "may" is usually the verb, so it only counts as "in May" / "by May"
    named = [MONTHS.index(m.group(1)[:3].lower()) + 1 for m in MONTH_RE.finditer(text)
             if m.group(1).lower() != "may" or re.search(r"\b(in|by|before|until) $", low[:m.start()])]
    if named:
        spans = []
        for mo in named:
            y = today.year + (1 if mo < today.month else 0)
            spans.append((date(y, mo, 1), _month_end(y, mo)))
        s, e = max(today, min(spans)[0]), max(x[1] for x in spans)
        months = f"{s:%B}" if (s.year, s.month) == (e.year, e.month) else f"{s:%B} to {e:%B}"
        return Window(s, e, f"in {months}")
    return None


def asks(text: str) -> bool:
    return bool(_HACK.search(text) and _FIND.search(text)
                and not _OTHER.search(text) and not _ELSEWHERE.search(text))


_IN_INBOX = re.compile(r"\b(inbox|cards?|pending|approvals?)\b", re.I)
# a decision, a question about them, or real mail: not "show me the list"
_NOT_INBOX = re.compile(
    r"\b(how|why|when|best|top|recommend|should|which (?:one|is)|explain|summar\w+|compare|"
    r"add|put|save|send|move|make|create|approve|reject|decline|accept|delete|remove|clear|"
    r"say|yes|no|mails?|e-?mails?|gmail|write|draft|plan|remind|ideas?)\b", re.I)


def asks_inbox(text: str) -> bool:
    """"all hackathons from the inbox": the hackathon cards waiting for a Yes or No."""
    return bool(re.search(r"\bhack\w*", text, re.I) and _IN_INBOX.search(text)
                and len(text) < 120 and not _NOT_INBOX.search(text))


def _alike(a: dict, b: dict) -> bool:
    """The scout can file one event twice, under a shorter and a longer name."""
    x, y = sorted((a["key"], b["key"]), key=len)
    da, db = a["deadline"], b["deadline"]
    return len(x) >= 8 and y.startswith(x) and (da == db or not da or not db)


def inbox_answer(cards: list[dict]) -> str:
    """Every waiting hackathon card once, soonest deadline first. No model: a small one given
    54 cards starts listing the same few again and again."""
    if not cards:
        return "**No hackathons are waiting in your inbox.**"
    rows: list[dict] = []
    for c in sorted(cards, key=lambda c: c["id"]):
        p = c.get("payload") or {}
        try:
            day = date.fromisoformat(str(p.get("deadline") or "")[:10])
        except ValueError:
            day = None
        row = {"ids": [c["id"]], "name": _clean(c["title"]), "deadline": day,
               "url": str(p.get("url") or ""), "mode": str(p.get("mode") or ""),
               "key": re.sub(r"\b20\d\d\b|\bhackathon\b|[^a-z0-9]", "", c["title"].lower())}
        twin = next((r for r in rows if _alike(r, row)), None)
        if twin:
            twin["ids"] += row["ids"]
            for k in ("deadline", "url", "mode"):
                twin[k] = twin[k] or row[k]
        else:
            rows.append(row)
    n = len(rows)
    head = f"**{n} hackathon{'s are' if n > 1 else ' is'} waiting in your inbox.**"
    if n > 1:
        head += " Soonest deadline first."
    if len(cards) > n:
        head += f" ({len(cards)} cards: some look like the same event twice.)"
    out = []
    for r in sorted(rows, key=lambda r: (r["deadline"] or date.max, r["ids"][0])):
        name = f"[{r['name']}]({_safe_url(r['url'])})" if r["url"].startswith("http") else r["name"]
        bits = [f"closes **{_day(r['deadline'])}**" if r["deadline"] else "no date given",
                _clean(r["mode"]), "card " + ", ".join(f"#{i}" for i in r["ids"])]
        out.append(f"- {name}: " + " · ".join(b for b in bits if b))
    return f"{head}\n\n" + "\n".join(out) + "\n\nSay Yes or No to them in the Inbox tab."


def _clean(name: str) -> str:
    """Names come from the sites: no markdown of theirs may break the link."""
    return re.sub(r"\s+", " ", re.sub(r"[\[\]*_`|<>]", " ", name)).strip()[:90]


def _safe_url(url: str) -> str:
    return re.sub(r"[()\s<>]", lambda m: f"%{ord(m.group()):02X}", url)


def fetch() -> tuple[list[dict], list[str]]:
    """Every open hackathon on both sites, and the sites that did not answer. Kept 30 min."""
    if _cache["items"] and time.time() - _cache["t"] < CACHE_S:
        return _cache["items"], _cache["failed"]
    items, failed = [], []

    def one(job):
        try:
            return job[0], job[1](20)
        except Exception:      # one site down never stops the other
            return job[0], None

    with ThreadPoolExecutor(2) as ex:
        for name, got in ex.map(one, (("Devpost", feeds.devpost), ("Unstop", feeds.unstop))):
            if got is None:
                failed.append(name)
            else:
                items += got
    if items and not failed:
        _cache.update(t=time.time(), items=items, failed=failed)
    return items, failed


def pick(text: str, items: list[dict], w: Window | None, today: date) -> tuple[list[dict], str]:
    """Matching hackathons, best first, and the words for the filters used."""
    lo, hi = ((w.start - today).days, (w.end - today).days) if w else (0, 75)
    hs = feeds.rank_hackathons(items, today, lo, hi, hardware=bool(feeds.HARDWARE.search(text)))
    words = []
    for topic, rx in TOPICS.items():
        if re.search(rx, text, re.I):
            words.append(topic)
            hs = [h for h in hs if re.search(rx, f"{h['name']} {h['theme']}", re.I)]
    if re.search(r"\bonline\b|\bvirtual\b|\bremote\b", text, re.I):
        words.append("online")
        hs = [h for h in hs if h["mode"] == "online"]
    elif re.search(r"\boffline\b|\bin[- ]person\b", text, re.I):
        words.append("in-person")
        hs = [h for h in hs if h["mode"] in ("offline", "hybrid")]
    for site in ("devpost", "unstop"):
        other = "unstop" if site == "devpost" else "devpost"
        if re.search(rf"\b{site}\b", text, re.I) and not re.search(rf"\b{other}\b", text, re.I):
            hs = [h for h in hs if h["source"] == site]
    return hs, " ".join(words)


def _line(h: dict) -> str:
    left = h["days_left"]
    when = ("today" if left == 0 else "tomorrow" if left == 1
            else _day(date.fromisoformat(h["deadline"])))
    name, url = _clean(h["name"]), _safe_url(h["url"])
    mode = "in person" if h["mode"] == "offline" else h["mode"]
    bits = [mode, h["prize"], f"{h['registrations']:,} joined" if h["registrations"] else "",
            h["source"].capitalize()]
    return f"- [{name}]({url}): closes **{when}** · " + " · ".join(b for b in bits if b)


def answer(text: str, items: list[dict], failed: list[str], today: date) -> str | None:
    """The reply, the answer in its first line. None when there is no data to answer from."""
    if not items:
        return None
    w = window(text, today)
    hs, words = pick(text, items, w, today)
    kind = f"{words} hackathon".strip()
    if hs:
        n = len(hs)
        head = (f"**{n} {kind}{'s' if n > 1 else ''} close{'' if n > 1 else 's'} {w.label}.**" if w
                else f"**{n} {kind}{'s are' if n > 1 else ' is'} open right now.**")
        shown = hs[:SHOWN]
        if n > SHOWN:
            head += f" Here are the {SHOWN} best by sign-ups and prize, soonest first."
    else:
        head = f"**No {kind} closes {w.label}.**" if w else f"**I found no open {kind}.**"
        after = Window((w.end if w else today) + timedelta(days=1), today + timedelta(days=75), "")
        later, _ = pick(text, items, after, today) if w and after.start <= after.end else ([], "")
        shown = sorted(later, key=lambda h: h["days_left"])[:5]
        if shown:
            head += " The next ones to close:"
    out = [head]
    if shown:
        out.append("\n".join(_line(h) for h in sorted(shown, key=lambda h: h["days_left"])))
        sources = {h["source"] for h in shown}
        notes = []
        if "devpost" in sources:
            notes.append("Devpost dates are submission deadlines; you can usually join until then.")
        if "unstop" in sources:
            notes.append("Unstop dates are when registration closes.")
        out.append(" ".join(notes))
    if failed:
        out.append(f"{' and '.join(failed)} did not respond, so this list may be missing some.")
    return "\n\n".join(out)
