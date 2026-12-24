# Third-party notices

Cabal is under the [MIT license](LICENSE). Parts of it come from other projects, whose notices follow.

## Box3D

<https://github.com/erincatto/box3d>, version of commit 804557e. Translated from C to Blood and changed:

- `pkg/cabal_physics/src/solver.blood`, `blocks.blood`, `joint_solver.blood`: the order of the work in a step, the soft constraints, and the formulas for contacts and joints
- `pkg/cabal_physics/src/coloring.blood`: how contacts and joints are divided into colors
- `pkg/cabal_physics/src/contacts.blood`: when the contact points of the last step can be used again
- `pkg/cabal_physics_scenes/src/box3d_scenes.blood`: three benchmark scenes

```
MIT License

Copyright (c) 2026 Erin Catto

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Blood

The language reference in `.agents/skills/blood` comes from the Blood project and has [its own MIT notice](.agents/skills/blood/LICENSE).
