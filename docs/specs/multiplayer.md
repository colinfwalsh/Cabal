# Spec: multiplayer

**Status:** proposed. **Why:** the parts exist in `cabal_net`, but no game can use them through the API.

## Decisions

1. **Rollback, with inputs only on the wire.** The simulation is bit-identical on all platforms, so each peer computes the whole game.
2. **The engine state is copied in memory per tick,** with the code that transactions use.
3. **The transport stays outside.** The API takes and returns packets. A caller may move them over UDP, WebRTC or a test channel.

## Work

1. `match.start {peers, me, input_delay, max_rollback}`: inputs get a name per peer, such as `p1.move_x`.
2. `match.tick {inputs}` plays one tick with predicted inputs for the others and returns the packets to send.
3. `match.receive {packet}` corrects the past. The next tick recomputes what changed.
4. `match.status`: confirmed tick, rollbacks, delay per peer, and the first tick with different hashes.
5. A UDP transport in the host with keys per match.

## Checks

- Two engines with 100 ms delay, jitter and 10% loss end with the same hash after 3,600 ticks.
- Copying the state and recomputing 8 ticks with 500 entities takes less than 10 ms.
- A changed or repeated packet is refused and changes nothing. The fuzzer sends such packets.
