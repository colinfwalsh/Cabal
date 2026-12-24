# Spec: sound

**Status:** games sound, on Macs out of the speakers and everywhere in memory. Linux and browsers have no output yet. How it works is in [the architecture](../ARCHITECTURE.md#sound).

## Decisions

1. **The simulation decides, the mixer plays.** The game state holds which sounds play, since when, where and how loud. A mixer turns that into samples and never feeds anything back.
2. **Sound without a sound card.** The mixer can write to memory. Tests and agents then ask for what was audible instead of listening.
3. **One mixer for both.** Live sound gets the commands that the silent mode gets, each with its tick.
4. **Sounds that follow from the physics are no state.** Hits, slides and breaks are computed from each tick, and only if somebody listens. The one exception are explosions that a call makes between two ticks: up to 8 wait in the state until the next tick is over, so that they are heard, also after a rewind or from a saved game.
5. **Own arithmetic.** Blood's `audio` package decodes files. Its resampling and dynamics use functions whose results may differ between platforms, so the mixer has its own.

## Done

1. `audio_source` got a start tick, group, priority and fade. There is no separate component `sound`. The rule actions are `play_sound` and `stop_sound`.
2. The mixer: 64 voices, distance and panning, groups for effects, music and speech, a limiter, and hits computed from material, size and speed.
3. Output through CoreAudio, used by `cabal play`.
4. `audio.listen`, `project.listen`, which saves a WAV file, and the check `heard`.
5. The bang of an explosion: [below](#the-bang).

## Open

- Output through ALSA or PipeWire, then Web Audio. On Linux `cabal play` keeps the pace and is silent.
- Sound in the Mac demos and in `cabal_studio`.
- A listening test of the computed sounds, against recordings.
- What a `voxel.explode` broke between two ticks isn't heard by `audio.listen`. Its bang is.
- Sounds have no travel time. A bang 340 m away is seen and heard at once.
- Walls that muffle, echo, music in sections, and streaming of long files.

## The bang

It is computed (`blasts.blood`) from one number, the charge in kilograms of TNT. The game takes that from the explosion: `0.00004 · radius³ · power`, because the reach of a charge grows with the cube root of its weight. A charge in [the mill](../../examples/mill/README.md), radius 3 m and power 9,000, is 10 kg.

- **Three parts:** a front that is there at once and gone after a few milliseconds, a thump that begins high and sinks, and a roar of noise that swells and fades.
- **A larger charge** is louder, lower and longer. The thump of 10 kg ends near 40 Hz. None goes below 30 Hz, which hardly any loudspeaker plays.
- **With distance** it gets quieter and duller, and the front goes first.
- **It pushes the rest aside.** During a bang everything else is turned down, to a quarter at most, and comes back within 0.6 s. The mixer can't know that a bang is coming, so nothing gets quieter before the first one.

In the mill, heard from 40 m away, each of the eight charges is 8 to 13 dB louder than the 20 ms before it, and 20 dB louder than what it breaks. Over half a second the falling building is as loud as the charges, −13 dB.

## Checks

| Check | Where |
| --- | --- |
| The same session gives the same samples on every platform | `check_determinism.py` compares hashes of samples; the mixer's test "every computer makes the same samples" |
| The mixer never allocates while playing | a test in `cabal_sound` with an allocation budget of 0 |
| A stall of the simulation causes no click and no gap | tests in `cabal_speakers`; the output counts what it missed |
| The peak stays at or below −1 dB, between the samples too | tests in `cabal_sound` |
| The bang of a call is heard once, the same after a rewind, an undo and a saved game | `sound_blast_tests.blood` |
| 64 voices use less than 5% of one core | `cabal_sound_bench`: 0.7% for recordings, 3% for ringing bodies |
