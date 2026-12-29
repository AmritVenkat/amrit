"""How each character's name sounds to the speech models on this laptop.

The models only know English words, so each writes a name in its own wrong ways: "Touge" becomes
"to gay", "Akshaya" becomes "oxia", "Hey Thor" becomes "pay door". Every list here was found by
measuring (docs/WAKE_WORD.md). wake.py and live.py ask `now()`, so they follow the switch.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from amrit.naming import character

PIECE = re.compile(r"[a-z']+")
CALL = {"hey", "hi", "ok", "okay", "hello", "and"}
_AFTER = " ,.!?;:-…"


class CallName:
    """One name. `spellings`: what the keyword spotter's model writes when it hears it. The
    user's own from `touge wake enroll` are added."""

    spellings: tuple[str, ...] = ()
    # for the rough live words, only of sound in which the spotter heard the name
    rough = re.compile(r"(?!)")

    def at(self, words: list[str], i: int) -> int:
        """How many words from here on are the name: 2 ("to gay"), 1 ("touge") or 0."""
        raise NotImplementedError

    def first(self, words: list[str], i: int, after: str) -> int:
        """Like at(), but for something that is the name only in front of a sentence. `after`:
        the text behind the next two words."""
        return 0

    def own(self, pieces: list[str]) -> bool:
        """Is this spelling from enrolment safe to listen for, or full of ordinary words?"""
        raise NotImplementedError

    def strip(self, text: str, anywhere: bool = False) -> tuple[str, bool]:
        """See wake.strip_name."""
        found = list(PIECE.finditer(text.lower()))
        words = [w.group() for w in found]
        for i in range(len(found)):
            called = all(w in CALL for w in words[:i])
            if not (called or anywhere):
                break
            n = self.at(words, i)
            if not n and called:
                n = self.first(words, i, text[found[min(i + 1, len(found) - 1)].end():])
            if n:
                return text[found[i + n - 1].end():].lstrip(_AFTER), True
        return text, False


class Touge(CallName):
    """Said the Japanese way ("toh-geh") or as "toh-gay". Left out on purpose: "TO O K ING" and
    "TO GET", which ordinary talk is full of."""

    spellings = ("▁TO ▁GA Y", "▁TO E ▁GA Y", "▁TO L ▁GA Y", "▁TO O ▁GA Y", "▁TWO ▁GA Y",
                 "▁T I LL ▁GA Y", "▁TO G A Y", "▁TO L G A Y", "▁TO K A Y", "▁TO K Y", "▁TO G E",
                 "▁TO G E Y", "▁TO ▁GE", "▁TO L GE", "▁TO L GE T", "▁TO O GE T", "▁TO G G ING",
                 "▁JO GE")
    rough = re.compile(r"(?:(?:hey|ok|okay|hi|and) )?"
                       r"(?:(?:to[leo]?|two|till?) ?(?:get|gay|gey|geh|ge|ga)|to(?:kay|ky|gging)|joge)\b ?")
    # the way Whisper and the live words write it: "Toge", "To gay", "Tokay", "Tolgay"
    _word = re.compile(r"(?:t(?:ou|oo|oe|oh|ow|wo|o|ill?)|jo)l?(?:g(?:ay|eh|ey|ee|e|a)h?|k(?:ay|ey|y))")
    _one = {"to", "two", "too", "toe", "toh", "tow", "tol", "til", "till"}
    _two = {"gay", "gey", "geh", "ge"}

    def at(self, words, i):
        if i + 1 < len(words) and words[i] in self._one and words[i + 1] in self._two:
            return 2
        return int(bool(self._word.fullmatch(words[i])))

    def first(self, words, i, after):
        # "To get, play a song": the name again, but only first and set apart from the rest
        apart = words[i:i + 2] == ["to", "get"] and re.match(r"\s*(?:[,.!?;:]|$)", after)
        return 2 if apart else 0

    def own(self, pieces):
        word = "".join(pieces).replace("▁", "").lower()
        return bool(self._word.fullmatch(word)) or word in ("tolget", "tooget")


class Akshaya(CallName):
    spellings = ("▁O X IA", "▁O X Y A", "▁O X HA", "▁A U X IA", "▁ X IA", "▁A X IA", "▁A CH IA",
                 "▁A ▁CHI A", "▁A K SH A Y A", "▁A K SH IA", "▁A CK SH IA", "▁O CK SH A")
    rough = re.compile(r"(?:(?:hey|ok|okay|hi) )?(?:[aou]\w{0,2} ?)?(?:x|ksh|cksh|sh|ch)\w{0,4}[aer]\b ?")
    _one = {"ok", "oak", "ak", "ax", "ox", "uk"}        # "ok shaya"

    @staticmethod
    def _like(word: str) -> bool:
        return (word in {"oxia", "oxya", "auxia", "xia", "akshay", "oxea"}
                or word != "actually" and SequenceMatcher(None, word, "akshaya").ratio() >= 0.6)

    def at(self, words, i):
        return int(self._like(words[i]))

    def first(self, words, i, after):
        if i + 1 < len(words) and words[i] in self._one and self._like(words[i] + words[i + 1]):
            return 2
        return int(words[i] == "actually")      # how Whisper often writes it; a real word elsewhere

    def own(self, pieces):
        word = "".join(pieces)
        return (len(word.replace("▁", "")) >= 4 and bool(re.search(r"(X|SH|CH|S|C|K).*AH?$", word))
                and not any(len(p) > 5 for p in pieces))


class Thor(CallName):
    """One short sound that half of English rhymes with, so it is only listened for as "Hey Thor"."""

    spellings = tuple(f"{hey} {thor}" for hey in ("▁HE Y", "▁PA Y", "▁HA Y") for thor in (
        "▁TH OR", "▁TH RE W", "▁THROUGH", "▁DO OR", "HO RE", "D OR E")) + ("▁HA Y TH OR", "▁PA Y OR K")
    _hey = {"hey", "pay", "hay", "hi", "a", "ay"}
    _thor = re.compile(r"th(?:or+|ore|oro|oros|aur|orr|or's)|tor")
    rough = re.compile(r"(?:(?:hey|pay|hay|he) ?(?:th(?:or(?:o|os|ough)?|rew(?:er)?|rough)|door|hore|dore|tore?)"
                       r"|payork?)\b ?")

    def at(self, words, i):
        if words[i] in self._hey and i + 1 < len(words) and self._thor.fullmatch(words[i + 1]):
            return 2
        return int(words[i] in ("thor", "heythor", "haythor", "paythor"))

    def own(self, pieces):
        word = "".join(pieces).replace("▁", "").lower()
        return bool(re.fullmatch(r"(?:hey|pay|hay)(?:th(?:or|ore|orough|rew|rewer|rough)|door|hore|dore)", word))


NAMES: dict[str, CallName] = {"touge": Touge(), "akshaya": Akshaya(), "thor": Thor()}


def now() -> CallName:
    return NAMES[character().id]
