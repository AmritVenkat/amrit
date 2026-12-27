# Hands-free: say "Akshaya" and talk

Off until switched on. Setup, once:

```powershell
akshaya wake setup     # downloads 47 MB of models from the sherpa-onnx GitHub releases
```

Then click the robot and choose **Teach my voice** (or `akshaya wake enroll`). It shows 8 short
lines to read out, listens by itself, and hands-free is on from then: also after a restart, a
sign-in (`akshaya autostart on`) and sleep. It stays on until you choose **Stop listening**
(or `akshaya wake off`), and then stays off until you turn it on again.

It can't hear you while the laptop sleeps or is locked. To check the sign-in entry from a Claude
session, use a normal terminal: the desktop app sees a private copy of the registry.

The robot's menu has the same switch (Hands-free / Stop listening). Saying or typing "stop
listening" works too, also from the phone; switching it on only works at the laptop.

## What you see and hear

An animation opens low in the middle of the screen when she hears her name or you hold the talk key:
a red crystal in a dark lattice. It opens with your voice, closes and spins while she thinks, and
pulses while she speaks. Your words and the start of her answer show below it. Clicks go through it.
It exists only during a turn, so it costs nothing the rest of the time.

Say only "Akshaya" and she answers "Yes?" (or "I'm here.") and waits about 4 seconds for the request.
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
`akshaya wake forget` deletes it. It is ignored while the laptop is locked, while the talk key is
held and while Akshaya speaks (so she can't answer herself, and "stop" can't interrupt her: press
the key for that).

The voice match is a convenience, not a lock: a good recording of you could pass. Yes/No cards can
never be answered by voice.

## Why the spellings look odd

The spotter's English model has no "Akshaya", so it writes what it hears: mostly `O X IA`, `A U X IA`
or `A CH IA`. `wake.SPELLINGS` holds those, and enrolment adds how it hears you. Said as "uk-shuh-yuh"
it can come out as "actually", which is left out on purpose.

Measured with the two built-in Windows voices, not real people: 40 of 48 spoken names found, no
false alarm in 17 minutes of other speech, same voice 0.73 to 0.92, other voice 0.20 or less.

Models: keyword spotter from k2-fsa/sherpa-onnx (Apache 2.0); WeSpeaker CAM++ voice model (trained on
VoxCeleb, CC BY 4.0).
