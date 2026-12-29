"""The helmet is drawn in four places from one list of plates: none of them may be out of date."""

import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_written_helmet_files_match_the_plates():
    tool = runpy.run_path(str(ROOT / "scripts/make_helmet.py"))
    for path, text in tool["files"]().items():
        assert path.read_text(encoding="utf-8") == text, f"run scripts/make_helmet.py ({path.name})"


def test_pages_that_draw_the_helmet_load_it_first():
    for page, user in (("amrit/robot/ui/splash.html", "splash.js"), ("amrit/robot/ui/panel.html", "panel.css"),
                       ("amrit/robot/ui/note.html", "<style>"),
                       ("android/app/src/main/assets/www/index.html", "robot.js")):
        html = (ROOT / page).read_text(encoding="utf-8")
        assert 0 < html.index("helmet.js") < html.index(user)
