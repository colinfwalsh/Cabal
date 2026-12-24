# Contributing

Bug reports and pull requests are welcome. The project is under the [MIT license](LICENSE), and what you contribute is too.

## Report a bug

The best report is a recording. It replays your session exactly:

1. `sim.start_recording`, then do what goes wrong, then `sim.stop_recording`. It returns the recording.
   `project.save_recording {"path": "bug.json", "recording": ...}` writes it to a file.
2. `build/cabal_cli replay bug.json`, run in the project folder, confirms that it replays.
3. [Open an issue](https://github.com/colinfwalsh/Cabal/issues/new) with the file and one sentence on what you expected.

For a security problem, follow [SECURITY.md](SECURITY.md) instead.

## Change the code

1. Read [AGENTS.md](AGENTS.md): commands, rules and traps.
2. Write a test that fails without your change.
3. Run `scripts/check.sh`.
4. Add a line to [CHANGELOG.md](CHANGELOG.md) if users will notice.

Keep a pull request to one subject. For anything that adds methods or state, open an issue first and compare it with the [roadmap](docs/ROADMAP.md).
