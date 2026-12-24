# Security

## Report a problem

[Report it privately on GitHub](https://github.com/colinfwalsh/Cabal/security/advisories/new). Please don't open a public issue. The latest version is the only one that gets fixes.

## What Cabal protects

An agent that drives the engine may be wrong or misled, and game files may come from strangers. The engine therefore limits both:

- **Files.** With `--project DIR`, methods read and write only below that folder. Absolute paths, `..` and links that lead outside are refused.
- **No code.** Game files and rules are data. No method runs a program or opens a connection.
- **Sizes.** Every size has a limit, and every input is checked. The fuzzer sends broken and hostile input to each method.
- **Network.** `--http` listens on 127.0.0.1 only. Every request but `/health` needs the token. Requests with a foreign `Host` or `Origin` are refused, which stops web pages from reaching the engine through your browser.

## What it doesn't

- **Agents from each other.** There is one token. Whoever has it can use any agent name, end any transaction and change any file of the project. Leases prevent accidents.
- **Against other programs of the same user.** They can read the token from the terminal or the environment.
- **Against overload.** A caller with the token can keep the engine busy with long simulations.
- **On an open network.** There is no TLS. For remote access use an SSH tunnel.

The token comes from the system's random source unless you set `CABAL_TOKEN`. It is printed once at the start if it was generated, and never if you set it.
