# Hands-free: say "Touge" and talk

The name follows the character: "Touge", "Akshaya" or "Hey Thor" (`touge character thor`). "Thor" alone is
too short to hear safely, so it needs the "Hey". After a switch, click **Teach my voice** once with the new
name; the voice match itself keeps working. Below, "Touge" stands for whichever is chosen.

Off until switched on. Setup, once:

```powershell
touge wake setup     # downloads 47 MB of models from the sherpa-onnx GitHub releases
```

Then click the robot and choose **Teach my voice** (or `touge wake enroll`). It shows 8 short
lines to read out, listens by itself, and hands-free is on from then: also after a restart, a
sign-in (`touge autostart on`) and sleep. It stays on until you choose **Stop listening**
(or `touge wake off`), and then stays off until you turn it on again.

It can't hear you while the laptop sleeps or is locked. To check the sign-in entry from a Claude
session, use a normal terminal: the desktop app sees a private copy of the registry.

The robot's menu has the same switch (Hands-free / Stop listening). Saying or typing "stop
listening" works too, also from the phone; switching it on only works at the laptop.

## What you see and hear

An animation opens low in the middle of the screen when she hears her name or you hold the talk key:
a sphere of sparks in the character's colours. It opens with your voice, closes and spins while she thinks, and
pulses while she speaks. Your words and the start of her answer show below it. Clicks go through it.
It exists only during a turn, so it costs nothing the rest of the time.

Say only "Touge" and she answers "Yes?" (or "I'm here.") and waits about 4 seconds for the request.
The bare name is short, so it needs a slightly lower voice match (`NAME_SLACK`); the request that
follows still needs the full one. Windows doesn't report how loud its voice is, so the movement while
she speaks is a talking rhythm, not her real loudness.

## What happens to the sound

1. The microphone feeds a two-second buffer in memory. A small keyword spotter searches it, only
   while there is sound.
2. After the name, the request is recorded until about a second of silence (20 s at most).
   The bare name gets a spoken answer first; what the microphone hears of that is dropped.
3. It is compared with `~/.amrit/voiceprint.json`. Another voice is dropped before any text is made.
4. Whisper turns it into text on this laptop. From there it is an ordinary voice question: the text
   goes to the chat model, which can be a cloud model unless local-only mode is on.

While you speak, with the key or hands-free, the robot shows the words as they are heard. That is a
quick rough version from the small spotter model; Whisper's better text replaces it when you stop, and
only that is used.

Nothing is written to disk, logged or uploaded as sound. The voiceprint is a list of numbers;
`touge wake forget` deletes it. It is ignored while the laptop is locked, while the talk key is
held and while Touge speaks (so she can't answer herself, and "stop" can't interrupt her: press
the key for that).

The voice match is a convenience, not a lock: a good recording of you could pass. Yes/No cards can
never be answered by voice.

## Why the spellings look odd

Say it "toh-geh". The spotter's English model has no "Touge", so it writes what it hears: mostly
`TO GA Y`, `TO L GE T` or `TO K A Y`. `callname.Touge.spellings` holds those, and enrolment adds how it hears
you. `TO O K ING` was left out on purpose: it is also "took" and "talking". A voice taught as
"Akshaya" still matches the speaker, but teach it again so her new name is learned the way you say it.

Measured with the two built-in Windows voices, not real people: 79 of 90 spoken names found
("toh-geh" said fast is the weakest), and 2 false alarms in 9 minutes of other speech, half of it
words chosen to sound like the name. "Hey Thor": 40 of 40 found and no false alarm in 9 minutes of
speech, with the same made-up voices. "Akshaya" uses the lists measured before the rename. The voice match and the second name check come after that.

Models: keyword spotter from k2-fsa/sherpa-onnx (Apache 2.0); WeSpeaker CAM++ voice model (trained on
VoxCeleb, CC BY 4.0).

## Two claps, the second name check, and speed

- **Two claps** open the ear without a spoken answer (`amrit/clap.py`, plain arithmetic, about
  0.2% of a core). One clap, three claps, knocks and speech are not a call. Anybody can clap, so
  the request that follows must still be in the owner's voice. Turn it off with `clap = false`
  under `[wake]` in config.toml. It was tuned on made-up claps, not on a real microphone.
- **The name is checked twice.** After the spotter and the voice match, Whisper or the live words
  must have heard something like the name too; otherwise the request is dropped, no chat model
  sees it, and the log says only that it was ignored. Not needed after "Yes?" or after claps.
- **Saved spellings are filtered again on load**, because an early recording stored ordinary
  phrases such as "can I" as the name.
- **The text is begun 0.3 s into a pause** and used if the pause turns out to be the end. The voice
  is matched first: no text is made of another voice.
- **Models stay ready** while hands-free is on and memory allows: they are loaded when
  `keep_ready_free_gb` (2.5) is free, and let go below 1 GB less than that. On a full laptop the
  first request after a break still has to load them.
