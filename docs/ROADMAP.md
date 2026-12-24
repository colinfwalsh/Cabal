# Roadmap

The aim: an agent builds, proves and ships a game with Cabal that people want to play. [STATUS.md](STATUS.md) lists what is missing for that. The order below puts first what blocks the most games.

An item is done when its checks pass in CI, its methods are described in `engine.describe`, and its state survives undo, saving and replay.

## 1. A game you can see and hear

| | Outcome | Spec |
| --- | --- | --- |
| 1.1 | **GPU renderer.** Metal first, then Vulkan or WebGPU. The same scene as the software renderer, at 60 frames per second. A Metal driver exists, but its shadows lock up the GPU | [gpu-renderer](specs/gpu-renderer.md) |
| 1.2 | **Player.** `cabal play GAME.json` opens a window with keyboard, mouse and gamepad | [gpu-renderer](specs/gpu-renderer.md#the-player) |
| 1.3 | **Textures and characters.** `.glb` files with images, skins and animations | [models-and-animation](specs/models-and-animation.md) |
| 1.4 | **Sound.** Effects and music in the world, with a silent mode that tests can check | [sound](specs/sound.md) |
| 1.5 | **Interface.** Text, bars, buttons and menus as entities | [interface](specs/interface.md) |

## 2. A game with more in it

| | Outcome | Spec |
| --- | --- | --- |
| 2.1 | **Collision shapes.** Compound, convex hull, triangle mesh, height field; a character controller | [collision](specs/collision.md) |
| 2.2 | **Terrain that counts.** Drawn, walked on and navigated | [collision](specs/collision.md) |
| 2.3 | **Multiplayer.** Rollback matches through the API, then over UDP | [multiplayer](specs/multiplayer.md) |
| 2.4 | **Navigation** on several levels, with links and updates by tile | to be written |

## 3. A game you can ship

| | Outcome |
| --- | --- |
| 3.1 | `cabal export` makes a signed macOS app and a Linux build in CI |
| 3.2 | The engine and the renderer run in browsers |
| 3.3 | Windows, as soon as Blood has a toolchain for it |
| 3.4 | Crash reports with the recording that led there |
| 3.5 | iOS and Android. Consoles need licensed hardware and partners |

## 4. Better for agents

| | Outcome |
| --- | --- |
| 4.1 | A token per agent, with rights; leases on files |
| 4.2 | Short clips from `play`, for motion that one picture can't show |
| 4.3 | A public benchmark run, to find out whether the interface really helps |
| 4.4 | Profiling through the API: time per system and per tick |

## Not planned

- **A visual editor to rival Unity's.** The interface for people is the player, the viewer and their agent.
- **Matching Nanite or Lumen.** Good direct light, shadows and image-based light cover the games that agents build now.
- **An asset store.**

## Decisions for the owner

1. **A license.** Nobody can use or contribute to the code without one.
2. **A public repository,** so that CI runs and releases have a home.
3. **Blood as a dependency.** It is pre-release and has no Windows toolchain. The plan accepts this risk and pins the version.
