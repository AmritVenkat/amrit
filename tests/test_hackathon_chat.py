"""Chat hackathon answers from the feeds, and the window's markdown."""

import asyncio
import json
import shutil
import subprocess
from datetime import date, datetime
from pathlib import Path

import pytest

from amrit import feeds, hackathons
from amrit.agent import SYSTEM_PROMPT, Agent
from tests.test_phase5 import setup

FRI = date(2026, 12, 25)
ROOT = Path(__file__).resolve().parent.parent


def hack(name, deadline, joined=10, mode="online", theme="", source="devpost", prize=""):
    return {"name": name, "url": f"https://{source}.com/{name.replace(' ', '-').lower()}",
            "deadline": deadline, "mode": mode, "location": "", "prize": prize, "prize_usd": 0,
            "theme": theme, "org": "", "registrations": joined, "source": source}


ITEMS = [hack("Old Hack", "2026-12-20", 9000), hack("Soon Hack", "2026-12-26", 50, prize="$500"),
         hack("Big Hack", "2026-12-31", 5000, "offline", source="unstop"),
         hack("AI Jam", "2027-01-20", 900, theme="Machine Learning/AI"),
         hack("No Date", None, 9999), hack("Robotics Cup", "2026-12-28", 700)]


@pytest.mark.parametrize("text", [
    "check for hackthon , which has deadlinne foro registration this week",
    "find me good hackathons", "any hackathons on unstop closing tomorrow", "upcoming hackathons"])
def test_asks(text):
    assert hackathons.asks(text)


@pytest.mark.parametrize("text", [
    "how do I prepare for a hackathon", "any hackathon mails this week", "web: hackathons this week",
    "list hackathons on devfolio", "which hackathon cards are in my inbox",
    "write a pitch for the hackathon this week", "what's the weather today"])
def test_does_not_ask(text):
    assert not hackathons.asks(text)


@pytest.mark.parametrize("text,start,end", [
    ("closing today", "2026-12-25", "2026-12-25"),
    ("closing tomorrow", "2026-12-26", "2026-12-26"),
    ("deadline this week", "2026-12-25", "2026-12-31"),
    ("this weekend", "2026-12-26", "2026-12-27"),
    ("next week", "2026-12-28", "2027-01-03"),
    ("this month", "2026-12-25", "2026-12-31"),
    ("next month", "2027-01-01", "2027-01-31"),
    ("in the next 10 days", "2026-12-25", "2027-01-04"),
    ("around jan end and feb", "2027-01-01", "2027-02-28"),
    ("by may", "2027-05-01", "2027-05-31")])
def test_window(text, start, end):
    w = hackathons.window(text, FRI)
    assert (w.start.isoformat(), w.end.isoformat()) == (start, end)


def test_no_window_named():
    assert hackathons.window("may I see good hackathons", FRI) is None


def test_answer_leads_and_leaves_out_expired():
    out = hackathons.answer("hackathons with a deadline this week", ITEMS, [], FRI)
    assert out.startswith("**2 hackathons close in the next 7 days (by Thu 31 Dec).**")
    assert out.index("Soon Hack") < out.index("Big Hack")          # soonest first
    assert "[Soon Hack](https://devpost.com/soon-hack): closes **tomorrow**" in out
    for gone in ("Old Hack", "No Date", "AI Jam", "Robotics Cup", "|"):
        assert gone not in out
    assert "Robotics Cup" in hackathons.answer("robotics hackathons this week", ITEMS, [], FRI)


def test_nothing_this_week_shows_the_next_ones():
    out = hackathons.answer("AI hackathons this week", ITEMS, ["Unstop"], FRI)
    assert out.startswith("**No AI hackathon closes in the next 7 days")
    assert "AI Jam" in out and "Unstop did not respond" in out
    assert hackathons.answer("hackathons this week", [], ["Devpost", "Unstop"], FRI) is None


def test_a_site_title_cannot_break_the_link():
    bad = hack("x](http://evil.test) [y", "2026-12-26")
    assert "](http://evil" not in hackathons.answer("hackathons this week", [bad], [], FRI)


def test_a_failed_page_is_skipped_and_a_dead_site_raises(monkeypatch):
    def get(url, timeout=15):
        if url.endswith("page=2"):
            raise OSError("slow page")
        return {"hackathons": [{"title": url[-1], "url": "u",
                                "submission_period_dates": "Dec 06 - 28, 2026"}]}
    monkeypatch.setattr(feeds, "_get", get)
    assert [h["name"] for h in feeds.devpost(3)] == ["1", "3"]
    monkeypatch.setattr(feeds, "_get", lambda *a, **k: (_ for _ in ()).throw(OSError("down")))
    with pytest.raises(OSError):
        feeds.devpost(3)


def chat(agent, text):
    out = []

    async def send(m):
        out.append(m)

    asyncio.run(agent.chat([{"role": "user", "content": text}], "you", send))
    return out


def test_chat_answers_from_the_feeds_without_a_model(monkeypatch):
    cfg, log, ks, router, mem, ap, hub, model = setup({"": "a model wrote this"})
    monkeypatch.setattr(hackathons, "fetch", lambda: (ITEMS, []))
    agent = Agent(log, router, mem, approvals=ap)
    agent.now = lambda: datetime(2026, 12, 25, 12)
    out = chat(agent, "check for hackthon , which has deadlinne foro registration this week")
    assert out[-1]["text"].startswith("**2 hackathons close")
    assert not any(m.get("event", {}).get("type") == "model_call" for m in out)
    assert {h["title"] for h in agent._recent_web} == {"Soon Hack", "Big Hack"}
    log.close()


def test_local_only_never_reads_the_feeds(monkeypatch):
    cfg, log, ks, router, mem, ap, hub, model = setup({"": "local answer"})
    router.set_privacy(True)
    monkeypatch.setattr(hackathons, "fetch", lambda: pytest.fail("went online"))
    chat(Agent(log, router, mem, approvals=ap), "hackathons closing this week")
    log.close()


def test_prompt_asks_for_the_answer_first():
    assert "Put the answer in the first sentence" in SYSTEM_PROMPT


def test_bracket_citations_become_links():
    from amrit.agent import _cite_links

    assert _cite_links("It is 3.14【https://www.x.dev/a?b=1】.") == "It is 3.14 ([x.dev](https://www.x.dev/a?b=1))."
    assert _cite_links("plain 【1】") == "plain 【1】"


# ---- the markdown the window and the phone draw ------------------------------------------

DESKTOP = ROOT / "amrit/robot/ui/md.js"
PHONE = ROOT / "android/app/src/main/assets/www/md.js"


def render(path, text):
    node = shutil.which("node")
    if not node:
        pytest.skip("needs node")
    js = ("const window = globalThis;" + path.read_text(encoding="utf-8")
          + f"\n;process.stdout.write((typeof md === 'function' ? md : window.md)({json.dumps(text)}))")
    return subprocess.run([node, "-e", js], capture_output=True, encoding="utf-8", check=True).stdout


TABLE = "Intro\n| Name | Date |\n|---|:--|\n| **A** | 1 Jan | \n| B | <https://x.dev/a_b*c*?q=1&z=2> |\n\nAfter"


@pytest.mark.parametrize("path", [DESKTOP, PHONE])
def test_tables_and_angle_links(path):
    out = render(path, TABLE)
    assert out.count("<tr>") == 3 and "<th>Name</th>" in out and "|" not in out
    assert "&lt;" not in out and "&gt;" not in out and "<p>After</p>" in out
    assert '="https://x.dev/a_b*c*?q=1&amp;z=2"' in out


@pytest.mark.parametrize("path", [DESKTOP, PHONE])
def test_markdown_stays_safe(path):
    out = render(path, '<img src=x onerror=alert(1)> [a](javascript:alert(1)) '
                       '[b](https://x.dev/"onclick="alert(1)) <https://x.dev/"><script>')
    assert "<img" not in out and "<script" not in out
    assert 'onclick="' not in out and "=\"javascript:" not in out


def test_window_keeps_lists_headings_and_code():
    out = render(DESKTOP, "## Hi\n- one\n- `a*b*c`\n\n3. three\n```py\nx | y\n```\nsee https://a.dev/b).")
    assert "<h3>Hi</h3><ul><li>one</li><li><code>a*b*c</code></li></ul>" in out
    assert '<ol start="3"><li>three</li></ol>' in out and "<pre><code>x | y\n</code></pre>" in out
    assert '<a data-url="https://a.dev/b" title="https://a.dev/b">a.dev/b</a>).' in out
