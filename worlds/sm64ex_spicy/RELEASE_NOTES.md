# SM64: Spicy Mycena 64 Release Notes

Changes since APWorld commit `bbe19e21` and SM64EX commit `21ee09ed`.

This release requires the updated APWorld and SM64EX game build. New items, options, and slot data are not supported by
older builds.

## Major Features

- Save progress is now stored with the Archipelago slot on the server, and the file-select screen is skipped after
  connecting and loading server data. Save prompts are removed.
- Added Permanent Coin Collection. Coins persist across deaths, exits, and separate visits or variants of a course.
Previously collected coins appear as transparent gray coins that can heal Mario without increasing the coin counter.
- Permanent coins synchronize between multiple game instances connected to the same slot.
- Newly received feature, object, enemy, and 1-Up unlocks can take effect without leaving the current level.
- Added Uncollect Random Coin Traps, which remove one previously collected coin when Permanent Coin Collection is
  enabled.
- Collapsed several individual toggles for Level Features into a single option controlling all of them.
- Added configurable Coin Object Unlocks, including individual or global unlocks for coin types and coin blocks.
- Added configurable Enemy Unlocks for coin-yielding enemies.
- Added configurable 1-Up Unlocks for freestanding 1-Ups, triggered 1-Ups, 1-Up Blocks, butterflies, and Monty Mole
  rewards.
- Added option for Bob-omb Buddy items for every level.
- Added Treasure Chest unlocks for Jolly Roger Bay and Dire, Dire Docks.
- Added Warp Pipe unlocks for all three Bowser stages, including a global Warp Pipes item.
- Added Unlock Rainbow Ride and Unlock Wing Mario Over the Rainbow items.
- Expanded Level Unlocks so all levels can optionally begin unlocked.
- Added Progressive Bowser Arena Bombs, globally or per level.
- Added configurable health for all three Bowser fights.
- Added configurable Bowser in the Sky arena-collapse timing.
- Added a separate Mario hat color option.
- Added Skybox Shuffle with fixed shuffled and random-on-load modes.

## Logic and Tracking

- Rebuilt the world logic using Archipelago's Rule Builder.
- Universal Tracker `/explain` now provides detailed explanations of location and Coin Star logic.
- Coin explanations identify individual reachable and unavailable coin sources.
- Replaced Strict Cap Requirements, Strict Cannon Requirements, and Strict Move Requirements with named tricks with
Easy, Medium, and Hard presets.
- Added a separate Universal Tracker Glitched Logic selection for tricks that should appear as glitched checks.

Logic Trick descriptions and available videos can be found in
[LogicTricks.py](https://github.com/Alchav/Archipelago/blob/spicy-mycena-64/worlds/sm64ex_spicy/LogicTricks.py).

## Fixes

- Fixed Snowman's Body disappearing after collecting Snowman's Lost His Head.

This is a large update, please report any bugs!