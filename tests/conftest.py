import pytest

from amrit import hackathons


@pytest.fixture(autouse=True)
def amrit_home(tmp_path, monkeypatch):
    """Every test gets its own empty ~/.amrit."""
    monkeypatch.setenv("AMRIT_HOME", str(tmp_path / "home"))
    # no test daemon may look for, or listen on, the real Tailscale address
    monkeypatch.setattr("amrit.remote.tailscale_ip", lambda: None)
    # no test may press a real key, lock, sleep, blank or capture this machine
    monkeypatch.setattr("amrit.deck.Win32", NoMachine)
    # no test may open an app, touch the clipboard, or send anything
    monkeypatch.setattr("amrit.tasks.Machine", NoMachine)
    # no test may open the microphone, load or download Whisper, or speak
    touched: list[str] = []
    for name in ("open_mic", "load_whisper", "make_speaker", "say_now", "list_voices", "_sapi"):
        monkeypatch.setattr(f"amrit.voice_service.{name}", _guard(name, touched))
    for name in ("open_ear", "load_spotter", "load_speaker_model", "heard_as", "_fetch"):
        monkeypatch.setattr(f"amrit.wake.{name}", _guard(name, touched))
    monkeypatch.setattr("amrit.wake.refresh_devices", lambda: None)
    monkeypatch.setattr("amrit.live.load_recognizer", _guard("load_recognizer", touched))
    monkeypatch.setattr("amrit.wake.laptop_locked", lambda: False)
    # no test may read the real hackathon and news feeds
    monkeypatch.setattr("amrit.feeds._get", _offline)
    monkeypatch.setitem(hackathons._cache, "items", [])
    yield tmp_path / "home"
    # checked here too: the voice service turns errors into friendly messages
    assert not touched, f"test reached the real voice hardware/model: {touched}"


def _offline(url, timeout=15):
    raise OSError("tests have no network")


def _guard(name, touched):
    def guard(*args, **kwargs):
        touched.append(name)
        raise AssertionError(f"test reached the real voice layer: {name}")

    return guard


class NoMachine:
    def __getattr__(self, name):
        raise AssertionError(f"test reached the real machine layer: {name}")
