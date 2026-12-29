# First light

The camera descends into the valley for 20 seconds. At tick 1200 you take over on a hill above the old kiln. Follow the cart road through the split rail fence to the 60 × 60 m mill site at the origin. The yard is empty. Walk with W A S D or the left stick and look around with the mouse or the right stick.

From the checkout, these commands need no display.

```sh
python3 examples/valley/make_ground.py
python3 examples/valley/build.py build/cabal_cli
build/cabal_cli test --project examples/valley
python3 examples/valley/play.py build/cabal_cli
python3 examples/valley/stills.py build/cabal_cli build/valley
```

The textures are checked in. Run the first command only to recreate them. The second command regenerates the six glTF models and the game. Use Python 3 and a release build of the CLI. All geometry, colours and textures come from the formulas and seeds here. The PNG writer and noise helpers come from the mill example.

The ground recipe covers one square kilometre at one metre per cell. It cuts a dry river bed, smooths the road and levels the yard after raising the hills. The builder asks the engine for the height at every planting site and both ends of each fence span. Instance transforms stay in the game file, so replant after editing the terrain.

Every prefab has a box collider. Trees stand as kinematic trunks until a contact begins with at least 480 N·s of normal impulse. The rule releases the trunk with an initial spin, then gravity and contacts take over. The crowns have no separate collision. Wind bends the picture around the mesh origin. Sparks and leaves are small lit meshes, smoke uses the dust pass. The three particle sources stay where the builder put them.

The two game tests cover walking and repeatability. The Python play test checks the pad, the handoff, foot clearance, two impacts on one tree and 98 more throws, including objects that land outside the yard. It changes only the running game. The stills script captures the flight, the handoff, two close views and the road down into the yard.

To measure the terrain alone, run the following commands from the checkout.

```sh
build/cabal_bench grounds --only storm --threads 8 --json
build/cabal_bench grounds --only view --threads 8 --runs 7
python3 scripts/check_ground_shader.py build/cabal_bench
python3 examples/valley/cost.py build/cabal_cli > build/valley-cost.json
```

The view benchmark compares a camera and a sun in an empty scene with the same scene over hills. It times the software renderer and separately builds a command list on the CPU. No graphics driver receives the list. For the player cost, `cost.py` alternates the full flight with the same project over an invisible plane. It compares the medians of four runs per scene in `--no-gpu` mode. The temporary projects leave the example untouched.
