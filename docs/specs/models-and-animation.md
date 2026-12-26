# Spec: characters and animation

**Status:** done in the simulation and in the software renderers. On a GPU [one figure was drawn](gpu-renderer.md#figures), as in software; many at once haven't been tried there. **Why:** without people and animals most games can't be made.

Make a game? Go to [the chapter for you](#using-characters). [Walker](../../examples/walker/README.md) shows a person who climbs, waves, is hit, falls and gets up. Pictures on models are in [textures and materials](textures.md).

## Decisions

1. **glTF 2.0 only.** Every modeling tool exports it, and one importer can be tested well.
2. **The inputs of a pose are state, the pose is computed from them.** State, clip, time, what still fades, where each foot stands: all of that is in the component `animator`, in the hash, in undo and in saved games. The pose follows from it with sums, products and square roots, so it has the same bits on every computer.
3. **The body leads, the animation follows.** Physics decides where a character is. Its clips play as fast as the body really moves, and its feet stay where they stand.
4. **A machine of states is data,** like rules, and asks the same checks as rules.
5. **A pose costs nothing until somebody needs it:** a picture, something that hangs on a joint, or a fall.
6. **What the model tells isn't asked for.** Legs, the moments at which a foot is down, and the limbs for a fall are found when the file is read.

## Using characters

### Bring a model in

Put a `.glb` into the project's folder and call `project.import_mesh {"path": "figure.glb"}`. `animator.list_models` shows its joints, its clips with their lengths and walking speeds, and which joints the engine takes for feet.

- **A foot is found by its name:** a joint called foot, ankle, paw or hoof, in any spelling, with at least two joints above it. A model without such names can do everything else, but its feet do what the clip says.
- **An entity looks along −z,** a glTF model along +z. The machine turns the model around. If yours was made the other way, write `"looks_along": "-z"`.
- **Clips walk on the spot.** Movement of the root in a clip moves the picture and not the body.
- To play one clip without a machine, give the component `animator` its name and start it: `{"clip_name": "walk", "playing": true}`. A machine plays by itself.

### A body that walks

This goes to `world.spawn`. The machine `person` has to be there first; it comes in [the next part](#what-it-does).

```json
{"name": "Walker", "position": {"x": 0, "y": 0, "z": 0}, "components": {
  "mesh_renderer": {"mesh_asset": "figure"},
  "collider": {"shape": {"Capsule": {"radius": 0.25, "half_height": 0.65}}, "offset": {"x": 0, "y": 0.9, "z": 0}},
  "rigid_body": {"mass": 70, "fixed_rotation": true, "step_height": 0.35},
  "animator": {"machine": "person"}}}
```

Most figures have their origin between the soles, a capsule has it in its middle. So the entity stands on the ground, and `offset` lifts the capsule by its radius and half its height. Without it the figure floats, and `animator.look` calls its feet `free`.

`step_height` makes legs of the lower part of a capsule: it is held above the ground and goes over whatever is lower than that, up slopes of 50° and across rubble. It needs a capsule and `fixed_rotation`. The legs push and never pull, and what they stand on feels the weight. A loose thing comes to rest under somebody who stands still, and wakes when they leave.

Move it with a rule: `drive` takes `speed`, and `acceleration` and `turn_speed` make it start, stop and turn like somebody with a weight. The check `grounded` works with legs. Rays and touches meet the capsule only, not the legs, so a thing that lies on the floor and wants to be picked up needs a trigger that is high enough.

### What it does

```json
{"name": "person", "model": "figure", "start": "ground",
 "states": [
   {"name": "ground", "by": "speed", "blend": [{"clip": "idle", "at": 0}, {"clip": "walk", "at": 1.2}, {"clip": "run", "at": 3}]},
   {"name": "air", "clip": "fall"}],
 "transitions": [
   {"from": "ground", "to": "air", "when": [{"check": "grounded", "negate": true}], "seconds": 0.15},
   {"from": "air", "to": "ground", "when": [{"check": "grounded"}], "seconds": 0.15}],
 "layers": [{"name": "arm", "joints": ["upper_arm_r"], "start": "rest",
   "states": [{"name": "rest"}, {"name": "wave", "clip": "wave"}],
   "transitions": [{"from": "rest", "to": "wave", "when": [{"check": "input", "name": "wave", "op": ">", "value": 0}]},
                   {"from": "wave", "to": "rest", "when": [{"check": "input", "name": "wave", "value": 0}]}]}],
 "markers": [{"clip": "walk", "at": 0, "raise": "step"}]}
```

`animator.set_machine` takes this, checks it whole and names the likely right word for a wrong one.

| Part | Means |
| --- | --- |
| `clip`, `once`, `speed` | one clip, round and round or once, faster or slower |
| `blend`, `by` | a mix along a number. `speed`, `forward`, `sideways` and `rise` are the body's real movement in m/s over the ground that it stands on; the clips then keep step with the ground. `data.KEY` is a number of the entity |
| a transition | happens when all checks in `when` hold, the first in the list first. Without `when`: when the clip has been played once. Without `from`: from every other state. The new pose takes over from where the old one was and how fast it moved, within `seconds` |
| a layer | states of its own for some joints and all below them. A state without a clip leaves them to the body |
| a marker | raises a topic when its clip gets there, if the clip has at least half of the mix. A rule with `{"event": "topic", …}` hears it |
| `feet` | `false` leaves the feet to the clip |

Rules have the actions `set_state` and `play_clip` and the checks `animating` and `clip_over`. Play tests have the same checks.

### When it doesn't do what you expect

`animator.look` tells the state of a figure, the clips that show, what still fades, where its feet stand and, for each transition out of the state, what each check finds. With `joints` it tells where these are in the world. A model that is missing and a figure that can't fall are named in its answer too, and a play test fails because of them.

### Falling and getting up

A state with `"limp": true` has no clip. Entering it turns the limbs into bodies on joints that start with the pose and the speed that the figure had.

```json
{"to": "down", "when": [{"check": "hit", "op": ">", "value": 2}]},
{"from": "down", "to": "up", "seconds": 1.2},
{"from": "up", "to": "ground"}
```

- `hit` is how much faster a blow would make the body in this tick, in m/s. Only what comes at the figure counts, not what it runs into or lands on. 2 to 3 knock a person over.
- For ground that goes away, ask for `grounded` with `negate` together with `speed` above 6 or 7.
- A limp state is over when every limb lies still. The next state gets the figure up, joint by joint, from however it lies. Give it a state of its own, here `up` with the clip `idle` once: rules that drive the figure only in `ground` then wait until it stands.
- While it lies, its entity goes along with its hips, so a camera finds it. Its own capsule is out of the physics: `grounded` is false and touches don't see it. The limbs are entities with the tag `limb`.
- The limbs of one figure go through each other.

### A lamp in a hand

A child with the component `follow`, such as `{"joint": "hand_l", "offset": {"x": 0, "y": -0.15, "z": 0.03}}`, goes along with that joint of its parent. With `entity` it follows another entity. Something that physics moves can't follow.

### Hands that hold something

Hands are found by the names of their joints, such as `hand_l`, `LeftHand` or `wrist.R`, if two joints lie above them. Then three actions of rules and behavior trees use them:

| Action | What happens |
| --- | --- |
| `take` | Lifts the nearest loose body of `to` that is in reach, 1.5 m from the shoulders unless `within` says otherwise, and carries it before the chest with a hand on each side. A crate stays level with its sides straight, whatever way it lay. |
| `hold` | Puts one hand on the nearest of `to`, or on the place `at` as seen from it, and keeps it there while the thing moves: a lever, a crank, the other end of a broom. |
| `let_go` | Opens the hands, or the one that is `joint`. What is carried goes to the entity `to` or the place `at`, or falls if there is neither. |

- The check `holding` tells whether somebody holds anything, or one of `to`. A `take` that finds nothing in reach does nothing, so a rule may ask in every tick.
- The clip still says what the body does. Only the arms bend, so somebody walks, turns and looks about with a crate as without one.
- What is carried is kinematic and a trigger: it stops nobody, isn't in the way of others, and weighs nothing on whoever carries it. Let go, it is what it was before.
- Whoever falls, or is gone, drops everything. A hand lets go by itself of what is more than two lengths of its arm away.
- A pose bends the arms after the legs. Something that hangs on a hand which itself holds something is therefore a tick behind.

`my:KEY` as a selector means the entity that the own data name under KEY, by number or by selector. So one rule can send forty people to forty places and let each take the thing in front of them.

## How it works

| Where | What |
| --- | --- |
| `cabal_render/glb_skin.blood`, `glb_import.blood` | read skins and clips |
| `cabal_anim` | poses, mixes, changes, bending of legs and arms; finds legs, arms, steps and limbs in a model |
| `cabal_runtime/figure_state.blood`, `figure_run.blood` | machines and what they do in a tick |
| `figure_feet.blood`, `figure_hands.blood`, `figure_fall.blood`, `figure_pose.blood` | feet, hands, falls, and the pose from all of it |
| `stance.blood` | the capsule on legs |
| `soft_posed.blood`, `gpu_skins.blood` | bend the vertices |

**A change is inertialized:** the difference to the old pose and its speed fade out on top of the new state, so the old clips needn't go on. At most four changes run at once.

**A step.** The import finds the times at which a clip has a foot on the ground, and how fast it would walk there. A foot that comes down looks for ground near the place where the body will need it, stays on it, and goes along if it moves. It feels its ground with four rays in every tick and takes a step when the ground is gone or the body has got too far. The hips come down when a leg is too short.

**The file.** The game remembers the SHA-256 of the file that a figure was first moved with. If that file is missing or another one has its name, figures stand still and say so, because every other pose would give another game. `project.import_mesh` takes the new file over. A recording that goes on over such a change can't be played back before it: a fresh engine has the new file only.

**Patterns stay on the skin.** Procedural materials and pictures in metres are looked up where the triangle lies in the file.

## Limits

| | |
| --- | --- |
| Joints in a model, for a vertex | 256, 4 |
| Clips in a model | 1,024 |
| Vertices that joints move in a picture | 1,000,000 |
| Machines; states, transitions, layers, markers of one | 256; 64, 256, 3, 256 |
| Clips in a mix, checks in a transition | 16, 16 |
| Figures that lie at the same time, limbs of one | 64, 24 |

`engine.describe` lists them all. The import refuses morph targets, more than four joints for a vertex, joints in a circle, keys that aren't in order and weights that aren't numbers, and says what to change in the modeling tool. A clip begins at its first key, not at zero.

## Checks

- A tube of two joints bent by 90° is where a calculation puts it, within 0.1 mm.
- Five of Khronos's sample models (RiggedSimple, RiggedFigure, CesiumMan, BrainStem and SimpleSkin) were compared by eye with the moving pictures that come with them, at several moments of their clips.
- Undo, `sim.rewind` and saved games in the middle of a change, a step and a fall go on with the same hash. Threads change nothing.
- **A foot that stands** moves less than 3 cm per second, is at most 3 cm in the ground or above it, and no knee bends backwards: on level ground, stairs, a slope, loose stones, rubble, a raft that turns, after a jump, and in a minute of random keys. At the edge of a stone the distance counts by which the foot would have to be moved.
  Over 43 minutes of random keys, 64 walks with 114,262 ticks of a standing foot, the fastest moved 0.2 cm per second and none was more than 3 cm off. Straight up and down, a corner of a loose stone or slab reached more than 3 cm into a foot in 27 of these ticks, at most 13 in a row. The hips never moved faster than 1.9 m/s up or down. `cabal_bench walks` measures this again in half a minute, and `--only 18` tells where one walk was worst.
- `scripts/check_skin_shader.py` runs the shaders on the processor and compares them with the software renderer.
- `scripts/fuzz_files.py` damages models with joints and clips. What is accepted walks, falls, is drawn, saved and loaded.

## Cost

Release build, best of 5 runs on a 14-core Mac at a load of 14 to 20; the rows about something in the hand and 20 joints best of 8, at 10 to 13, from an earlier build. The figure has 2,808 triangles and 64 joints, 63 of them moved by its clips. `cabal_bench figures` measures ticks and pictures again.

| | |
| --- | --- |
| A tick of 100 figures that walk, one thread | 0.86 ms. 0.16 ms of it are bodies on legs, 0.7 ms states, clips and feet |
| The same with 20 joints | as much: a tick needs no poses |
| Something in the hand of each | 0.6 ms more with 64 joints, 0.3 ms with 20: this takes a pose |
| 100 of them in a picture of 960 × 540, one thread | 35 ms more than without them |
| The same with 8 threads | 6.5 ms more |
| 100 of them behind the camera | 4.7 ms more with one thread, 1.1 ms with 8. They are posed although the camera doesn't see them, because mirrors and the light that bounces off them show them |
| One figure in a state kept for `sim.rewind` | 3.8 KB, 0.7 KB of it the animator |
| One figure in a saved game | 2.3 KB |

## What is missing

Matching of captured movement, faces, cloth, hair, swimming, additive clips, root movement that moves the body, fingers that close around things, and limits of limbs that a game can set. A figure doesn't stumble: it stands or it falls.
