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
6. A collapse without gaps: [below](#a-collapse).
7. Walls that muffle, rooms that echo, and the time that sound takes: [below](#walls-and-rooms).

## Open

- Output through ALSA or PipeWire, then Web Audio. On Linux `cabal play` keeps the pace and is silent.
- Sound in the Mac demos and in `cabal_studio`.
- A listening test of the computed sounds, against recordings.
- What a `voxel.explode` broke between two ticks isn't heard by `audio.listen`. Its bang is.
- Music in sections, and streaming of long files.
- What walls and rooms still lack: [below](#what-is-estimated-and-what-is-missing).

## The bang

It is computed (`blasts.blood`) from one number, the charge in kilograms of TNT. The game takes that from the explosion: `0.00004 · radius³ · power`, because the reach of a charge grows with the cube root of its weight. A charge in [the mill](../../examples/mill/README.md), radius 3 m and power 9,000, is 10 kg.

- **Three parts:** a front that is there at once and gone after a few milliseconds, a thump that begins high and sinks, and a roar of noise that swells and fades.
- **A larger charge** is louder, lower and longer. The thump of 10 kg ends near 40 Hz. None goes below 30 Hz, which hardly any loudspeaker plays.
- **With distance** it gets quieter and duller, and the front goes first.
- **It pushes the rest aside.** During a bang everything else is turned down, to a quarter at most, and comes back within 0.6 s. The mixer can't know that a bang is coming, so nothing gets quieter before the first one.

In the mill, heard from the yard 40 m away, each charge after the first is 8 to 15 dB louder than the 20 ms before it, and each is 17 to 30 dB louder than what it breaks. The falling building is louder than the charges over half a second, −7.5 dB against −9.7 dB, because they are over in an instant and it isn't. From 14 m away a charge stands 7 to 11 dB above what came before it. Inside the hall it is 3 to 8 dB, because the hall still rings from the charge before and the first floors are already landing.

## A collapse

A falling building used to have holes, five of 50 to 130 ms in the worst recording. No limit was to blame: no hit was left out and no voice was missing. The hits that the physics finds hold only 35 to 73 % of the energy that the pieces lose, because two bodies that meet are stopped with a few impulses, and the thousands of small breaks and scrapes in between have no contact of their own.

So the ears count energy. What bodies and loose rubble lose in a tick by landing, breaking and rubbing, less what was told as hits, less what damping took, is told as **rubble**, by place, material and size of the pieces. The mixer pours it into a bed of noise that sounds like that material and runs dry within the time that such a heap takes to settle. A bed is as loud as the same energy would be in single hits. So a small collapse sounds small, brick sounds like brick and steel like steel, and nothing runs beside the physics. [Zheng and James, 2010](https://www.cs.cornell.edu/projects/FractureSound/) also get the sound of a fracture from its energy. They then let every piece vibrate by itself, which suits a plate that breaks and is too much work for a building.

`scripts/check_collapse_sound.py` plays the mill from two sides, the three collapses of Load-bearing and ten random ones. From the first piece that falls to the last large hit, no 50 ms may be more than 12 dB quieter than the half second around them. **What counts as silence and not as a hole** is a decision: moments in which what falls loses less than a hundredth of the energy that it loses in the half second around, or less than 1 J a tick, or in which a single brick is all that lands. A floor that has come loose and hits nothing yet is quiet. The check prints such moments all the same.

## Walls and rooms

They belong to the listener, not to the game: a camera that looks at the same moment from elsewhere hears other walls, and the state knows nothing of it.

| Taken from | What | Why, or why not |
| --- | --- | --- |
| Building acoustics: EN 12354-1 annex B, Cremer | what a wall takes away, from its mass, its stiffness and what its material turns into heat | A voxel wall says its thickness and material itself, so nobody has to set a number |
| [Steam Audio](https://valvesoftware.github.io/steam-audio/doc/capi/reflections-effect.html) | three parts of the spectrum instead of a full one, rays at run time, and an echo from a few numbers where a convolution would be too dear | It works while a building falls. Its rays are followed through a scene that is given to it; ours use the voxels that are there anyway |
| [Project Acoustics](https://www.microsoft.com/en-us/research/publication/parametric-wave-field-coding-precomputed-sound-propagation/) | nothing but the aim: a loudness, a direction and a fading time for each sound | It solves the wave equation beforehand for a scene that stands still. Here the walls fall |
| Maekawa, 1968, and [ISO 9613-2](https://puc.sd.gov/commission/dockets/electric/2019/el19-003/KMExhibit9.pdf) | what comes around an edge, and that an obstacle in the open takes away 25 dB at most | Rays alone make a shadow as sharp as that of light |
| [Jot and Chaigne, 1991](https://www.dsprelated.com/freebooks/pasp/FDN_Reverberation.html) | the echo, a network of 16 delay lines whose losses give the fading time that is asked for | Its cost doesn't depend on the number of sounds or the length of the echo, and it can change while it sounds. A convolution can't without fading between two of them |
| Sabine and Eyring | how long and how loud the echo is | From the way between two walls, what they swallow and how much is open. Rays find all three in a few ticks |
| Path tracing | what gets out of a hall: rays from the sound go from wall to wall, and each wall that the listener sees sends some of it | The same as for light through a window. Without it, a charge in the hall is far too quiet in the yard |

**How well it agrees with the books:**

| | Asked | Got |
| --- | --- | --- |
| 25 cm of brick, low, middle and high tones | 43, 52 and 67 dB (Bies and Hansen, table 7.6) | 44, 53 and 62 dB |
| 12 cm of brick, 6 to 16 mm of glass, 10 and 20 cm of concrete | the same table | within 5 dB, 9 dB in the high tones of 20 cm |
| 30 cm of concrete, 36 cm of brick | the same table | up to 10 dB off, mostly too much taken away. In a real building sound also gets past such walls through the floors |
| How long a closed box of wood or brick echoes, in the samples | Eyring's formula | within 20 % |
| From flash to bang | 343 m/s | within 1 ms |

The hall of the mill echoes, the yard hardly does, and when the hall loses its roof the echo goes within half a second.

### What is estimated, and what is missing

- **The way around walls is an estimate.** A few rays a tick look for it, and how good it is depends on how long somebody has listened from there and on what else sounds. While the mill falls, a single sound behind walls is wrong by 6 dB (root mean square, against fifty times as many rays), and about 9 % of them by more than 10 dB. All sounds together are right within 0.3 dB.
- **Sixty-four places** have ways of their own at the same time. While a building falls the quietest hits share the way of the place next to them. Sixteen places are kept for recordings, so the wind doesn't vanish behind the walls of the house that comes down.
- **Only the best opening counts** for the way around, and at most three corners. Where the straight line goes through a hole, however small, the sound comes as if there were no wall.
- **No single echo** comes back from a far wall. An echo that is shorter than the 1.7 s in which rubble dies away changes nothing about it.
- **From outside a hall,** hits, breaks and rubble in it are heard ringing on, but bangs and recordings only get quieter and duller.
- **Rubble has eight beds.** What finds none free goes into the most similar one and takes on its colour, with its energy right within 3 to 5 dB.
- **What sounds in the middle of a heap** comes out of it on top, if that is at most 2 m up.
- **Air swallows high tones** in an echo and in bangs, but not in other direct sounds.
- **Ringing bodies, slides and rubble** keep their pitch when they move past.
- **Chosen, and not measured:** steel and soil swallow what seemed right, because no table was found; loose rubble leaves 1 % of its energy to the ground; a heap sounds like soil when it is struck.

## Checks

| Check | Where |
| --- | --- |
| The same session gives the same samples on every platform | `check_determinism.py` compares hashes of samples; the mixer's test "every computer makes the same samples" |
| The mixer never allocates while playing | a test in `cabal_sound` with an allocation budget of 0 |
| A stall of the simulation causes no click and no gap | tests in `cabal_speakers`; the output counts what it missed |
| The peak stays at or below −1 dB, between the samples too | tests in `cabal_sound` |
| The bang of a call is heard once, the same after a rewind, an undo and a saved game | `sound_blast_tests.blood` |
| 64 voices use less than 5% of one core, also with 64 ways through walls and the echo of a hall | `cabal_sound_bench`: 0.7% and 1.1% for recordings, 3.5% and 4.2% for ringing bodies |
| Walls and rooms cost at most 0.3 ms of a tick | `cabal_voxel_bench around`: 0.16 ms in the hall of the falling mill, and in single ticks up to 0.3 ms. The first listener after a jump costs 0.2 ms, and in single ticks up to 0.9 ms |
| A collapse has no holes | `check_collapse_sound.py`, fifteen collapses |
| Walls take away what the tables say, a closed box echoes as Eyring says, also in the samples | `wall_tests.blood`, `room_tests.blood`, `sound_walls_tests.blood`, `sound_halls_tests.blood` |
| A bang 100 m away comes 0.29 s later, and a camera that jumps hears no squeal | `travel_tests.blood` |
| What walls and rooms say is the same after a rewind and with any number of threads | `sound_halls_tests.blood`, `check_determinism.py` |
