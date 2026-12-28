# Spec: collision shapes and terrain

**Status:** proposed, except for the heights: they are [the ground](../ARCHITECTURE.md#ground). The trees that the broad phase keeps between ticks are done, and so are bodies made of voxels, which stand still or move: see [Bodies](../ARCHITECTURE.md#voxels). **Why:** levels made of single boxes, spheres and capsules limit what agents can build.

## Decisions

1. **Convex shapes meet in one routine:** GJK for distance and EPA or face clipping for depth. The special cases for boxes and spheres stay, because they are faster.
2. **Meshes and height fields are static.** Moving objects use compounds of convex shapes.
3. **Order is part of the result.** Contacts are sorted by entities and parts before solving, and this order decides which color of the solver each one gets. Compounds put the child into the part, as voxels do with the brick.

## Work

1. `Compound`: up to 64 children with own offsets and one mass.
2. `ConvexHull`: up to 64 points, hull built at import.
3. `TriangleMesh`: static, with a tree over its triangles. Contacts on inner edges are removed, so a ball rolls smoothly over a flat mesh.
4. `HeightField`: done as `Shape.Ground`. Still open: a source for the navigation mesh.
5. Character controller: slides, steps, stays on slopes, follows moving ground.

## Checks

- A sphere rolling over a mesh of coplanar triangles follows the same path as on a plane, within 1 mm over 10 m.
- Stacks of 10 hulls stay up for 60 seconds. Nothing falls through a mesh at 100 m/s.
- 1,000 bodies on a mesh of 100,000 triangles take less than 4 ms per tick.
- `check_determinism.py` covers each new shape.
