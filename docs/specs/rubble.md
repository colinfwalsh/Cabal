# Spec: rubble that stays, and rests

**Status:** built. How it works is in the architecture, under [Collapse](../ARCHITECTURE.md#voxels); what it doesn't reach is in [STATUS](../STATUS.md). **Why:** a third of the mill's mass vanished when it fell, what lay there was flat, and half of the heaps still moved after 15 seconds.

## Decisions

1. **Nothing vanishes.** What is too small, too light or one too many falls and lies there as voxels of rubble. The amounts are whole numbers, so the mass before and after can be compared to the last voxel.
2. **Loose rubble takes 1.4 times the room.** For broken brickwork, handbooks give 1.3 to 1.5 ([factors for demolition waste](https://minibrechanlage.de/wie-sich-die-bauschuttmenge-bei-rueckbau-und-teilabbruch-realistisch-berechnen-laesst/), section 2.3). With 7/5 a cube of 10 cm is 56 units and a voxel of rubble 40, and nothing has to be rounded.
3. **Rubble makes slopes of 3 to 4.** It goes to the place that is lowest, where a step to the side counts as three quarters of a step up. That is 37°, about what loose broken stone keeps. No measured angle for masonry was found.
4. **Rubble is fixed.** Thousands of loose voxels as bodies would cost more than the whole collapse. So it must not do what only a fixed body can do:
   - It lies only on what stands. Contacts are followed from the ground up, so rubble and a piece can't hold each other in the air.
   - It gives way where a push is too much for a voxel that too little holds together from the sides, because loose rubble has no strength of its own. Otherwise one voxel between a post and a beam carries a building.
   - It is never laid where something moves, so it throws nothing up.
5. **Friction holds what it can hold.** A piece of masonry rests on edges that have crumbled, so its weight is carried by strips and not by lines. Static friction and the width of such a strip take up small pushes from any side: that is why heaps stand at all. A solver that works in steps leaves a small speed instead, and that speed kept whole heaps awake. So a piece with a rough contact that was at rest before the tick stays exactly where it is while all that pushes it gives it no more energy than a push of a twentieth of its weight, both as speed and as a way (`stays` in `solver.blood`). For a piece whose middle is 1 m above its edge, that is as if the edge were 5 cm wider.
   - It isn't asleep. Contacts, loads and pushes are calculated in every tick as before, and the first one that is larger moves it. So nothing hangs in the air: without support, a piece has the speed of a fall after one tick.
   - Clean edges, of steel and timber, get none of this, and neither do balls and boxes. A ball on a gentle slope has to roll.
   - Being held counts five times towards sleep, so a tenth of a second is enough instead of half a second. It still falls asleep only together with all that touches it.
   - What is driven, and all that touches it, is never held. Otherwise a platform that rises by 5 mm a second would leave behind what lies on it.
6. **A contact at one point rubs too.** Where edges are rough, a point stands for a round patch, and friction on it turns with two thirds of its radius. Without that a piece of 292 kg span on one voxel for over a minute.
7. **Two bodies can touch in four directions, with eight points in each.** With fewer, a piece in a shaft lost a foot in every other tick, sank in there and was lifted out again. That gave it energy, so it rocked for ever.
8. **A tick has a budget for rubble.** It counts what costs time: voxels laid (2,048), and questions what is in a cell (8,000). What is left waits in the air, and a lot that finds no room goes behind the others. All of it is counted in the same order for any number of threads. With half as many questions the slowest ticks are cheaper still, but rubble hangs in the air for much longer.
9. **People take a heap as ground.** They walk over what is low enough for a step (0.35 m unless `ai.set_ground` says otherwise) and around what is higher. Pieces from 0.2 m on count once they lie still, rubble once it has landed.
10. **A heap rests under somebody who stands on it.** Their weight presses on a piece without waking it, as the weight of a box would. When they leave, the piece wakes once, because it may have been their weight that held it.

## What the heap looks like

A loose volume shows the mean colour of the broken material, including any interior texture. Its cells vary in brightness and the light falls on two facets per face with bevelled edges. Vertical sides catch some light from above. This leaves the collision surface, depth and silhouette of the merged faces intact.

The renderer scatters up to 4,096 pieces across exposed top cells. A hash of the cell and volume chooses the pieces independently of camera and tick. There are short bricks, thin timber splinters, plaster flakes and other stones. Each takes its colour from the cell beneath. Even at the edge of a step their corners stay within 4 cm of the supporting cell. They have no mass or contacts.

Up to 1,024 chips show loose material in flight. The renderer estimates the path from velocity, release height, arrival tick and the support now below the destination. A support that moves or crumbles can change this estimate. Chips stop at arrival even if the simulation has to wait for space. The separate spray from a break is an effect of its own.

## Checks

- `heap:` tests in `voxel_heap_tests.blood` of `cabal_runtime`: no unit is lost in a collapse and in explosions, no voxel hangs, one voxel bears nothing and a layer does, and undo, rewinding and loading go on in the same bits.
- `rest:` tests in `voxel_rest_tests.blood` of `cabal_physics`: ground is taken away under a heap and under a leaning block in every tick in which something is held, and everything falls as fast as anything falls.
- `cabal_bench checks`: stacks and pyramids stand as well as before.
- Collapses of the mill, 128 for each side: the mass at rest, the time until rest, and post A1 of [Load-bearing](../../examples/load_bearing/README.md).
