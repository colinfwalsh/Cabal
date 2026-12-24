# Spec: sound

**Status:** proposed. **Why:** there is no sound output at all.

## Decisions

1. **The simulation decides, the mixer plays.** The game state holds which sounds play, since when, where and how loud. A mixer turns that into samples and never feeds anything back.
2. **Sound without a sound card.** The mixer can write to memory. Tests and agents then ask for what was audible instead of listening.
3. **Built on Blood's `audio` package** for decoding, resampling and loudness.

## Work

1. Component `sound`: clip, volume, pitch, loop, range; rule action `play_sound`.
2. Mixer: 64 voices, distance and panning, groups for effects, music and speech, limiter.
3. Output: CoreAudio first, then ALSA or PipeWire, then Web Audio.
4. For agents: `audio.listen {ticks}` runs the game and reports each sound with its start tick, loudness and position, and can save a WAV file.

## Checks

- The same session gives the same samples in memory on every platform.
- The mixer never allocates or blocks while playing. A stall of the simulation causes no click.
- 64 voices use less than 5% of one core.
