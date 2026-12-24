# Spec: sound

**Status:** games sound, on Macs out of the speakers and everywhere in memory. Linux and browsers have no output yet. How it works is in [the architecture](../ARCHITECTURE.md#sound).

## Decisions

1. **The simulation decides, the mixer plays.** The game state holds which sounds play, since when, where and how loud. A mixer turns that into samples and never feeds anything back.
2. **Sound without a sound card.** The mixer can write to memory. Tests and agents then ask for what was audible instead of listening.
3. **One mixer for both.** Live sound gets the commands that the silent mode gets, each with its tick.
4. **Sounds that follow from the physics are no state.** Hits, slides and breaks are computed from each tick, and only if somebody listens.
5. **Own arithmetic.** Blood's `audio` package decodes files. Its resampling and dynamics use functions whose results may differ between platforms, so the mixer has its own.

## Done

1. `audio_source` got a start tick, group, priority and fade. There is no separate component `sound`. The rule actions are `play_sound` and `stop_sound`.
2. The mixer: 64 voices, distance and panning, groups for effects, music and speech, a limiter, and hits computed from material, size and speed.
3. Output through CoreAudio, used by `cabal play`.
4. `audio.listen`, `project.listen`, which saves a WAV file, and the check `heard`.

## Open

- Output through ALSA or PipeWire, then Web Audio. On Linux `cabal play` keeps the pace and is silent.
- Sound in the Mac demos and in `cabal_studio`.
- A listening test of the computed sounds, against recordings.
- What falls on a building doesn't break it in a running game yet, so only explosions, collapses and crushed rubble make breaking sounds.
- Walls that muffle, echo, music in sections, and streaming of long files.

## Checks

| Check | Where |
| --- | --- |
| The same session gives the same samples on every platform | `check_determinism.py` compares hashes of samples; the mixer's test "every computer makes the same samples" |
| The mixer never allocates while playing | a test in `cabal_sound` with an allocation budget of 0 |
| A stall of the simulation causes no click and no gap | tests in `cabal_speakers`; the output counts what it missed |
| The peak stays at or below −1 dB, between the samples too | tests in `cabal_sound` |
| 64 voices use less than 5% of one core | `cabal_sound_bench`: 0.7% for recordings, 3% for ringing bodies |
