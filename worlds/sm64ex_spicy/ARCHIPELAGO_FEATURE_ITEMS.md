# Archipelago-side work for Spicy Mycena 64 feature items

This Spicy Mycena 64 game branch removes the star-select menu as the source of level feature state. The game now ignores object act masks and decides whether star/act-based level elements exist from received Archipelago items, plus a few already-collected star checks.

The Archipelago project needs to define and place the feature items below, then send them to the game as normal received items.

## Game assumptions

- The choose-a-star menu is skipped. The game sets `gCurrActNum` to `1` only as a harmless fallback value.
- `OBJECT_WITH_ACTS` act masks are ignored by the level script loader.
- Level feature item IDs are consecutive:
  - `SM64AP_ID_OFFSET = 3626000`
  - `SM64AP_NUM_LOCS = 244`
  - `SM64AP_FEATURE_OFFSET = 3626245`
  - item ID = `3626245 + feature index`
- The game sends `Spicy Mycena 64` as the AP game name.
- The game accepts the feature, castle progression, per-level cap, and arbitrary level element item IDs listed below and marks the corresponding feature as obtained.
- These items should be progression items if any location can require the corresponding feature.
- Archipelago logic should stop relying on selected act/star to decide what can exist in a level.
- The old 1-star and 3-star castle doors are now 0-star doors, like the BoB lobby door.
- This fork should not require or generate AP `Power Star` items for progression. The game still tolerates the old star item ID for compatibility, but the gates below replace the progression uses of AP star count.

## Entrance shuffle slot data

The `AreaRando` slot data remains an integer-to-integer map, but WDW and TTC now have multiple entrance variants that should be shuffled independently.

Use `level_id * 10 + variant` for both source keys and destination values. For ordinary destinations, `variant` is still the destination area number used by the game today. For WDW and TTC, the low digit is an entrance mode instead:

### WDW variants

WDW has three source keys, based on which WDW painting height Mario enters:

| Key variant | Meaning |
| ---: | --- |
| `LEVEL_WDW * 10 + 1` | WDW low water |
| `LEVEL_WDW * 10 + 2` | WDW middle water |
| `LEVEL_WDW * 10 + 3` | WDW high water |

The game uses vanilla's WDW entry-height thresholds to select the source key: Mario Y entry `<= 1382.4` is low, `>= 1600.0` is high, and anything between is middle.

When a destination value points to one of these WDW variants, the game loads WDW area 1 and forces the initial water level to low (`31`), middle (`1024`), or high (`2816`). This means any shuffled entrance can lead directly to "WDW low water", "WDW middle water", or "WDW high water".

### TTC variants

TTC has four source keys, based on the clock face at the real TTC entrance:

| Key variant | Meaning |
| ---: | --- |
| `LEVEL_TTC * 10 + 1` | TTC stopped |
| `LEVEL_TTC * 10 + 2` | TTC slow |
| `LEVEL_TTC * 10 + 3` | TTC random |
| `LEVEL_TTC * 10 + 4` | TTC fast |

When a destination value points to one of these TTC variants, the game loads TTC area 1 and forces `gTTCSpeedSetting` to that variant's speed. This means any shuffled entrance can lead directly to "TTC stopped", "TTC slow", "TTC random", or "TTC fast".

The game no longer moves the castle clock hands to whichever entrance currently maps to TTC. The only active clock hands are the real TTC clock hands, and entering the real TTC entrance uses the current clock face to choose one of the four TTC source keys above.

For compatibility, if a new WDW/TTC variant source key is missing from `AreaRando`, the game falls back to the base variant key (`level_id * 10 + 1`) if present. New Archipelago generation should provide all three WDW keys and all four TTC keys when entrance shuffle is enabled.

## Castle key door options

This game replaces the 8-, 30-, 50-, and 70-star castle doors with key-door objects. Existing basement/upstairs key doors are also controlled by AP key tiers.

The old star-cost slot data for `FirstBowserDoorCost`, `BasementDoorCost`, `SecondFloorDoorCost`, and `StarsToFinish` no longer controls castle progression in this fork. Use the key items below instead.

Archipelago should support two key modes:

1. Grouped castle keys:
   - `3626268` / `First Floor Key`: unlocks the old 8-star door.
   - `3626269` / `Progressive Basement Key`, two copies:
     - first copy unlocks the normal basement key door.
     - second copy unlocks the old 30-star door.
   - `3626270` / `Progressive Upstairs Key`, three copies:
     - first copy unlocks the normal second-floor key door.
     - second copy unlocks the old 50-star door.
     - third copy unlocks the old 70-star door and disables endless stairs.
   - `3626304` / `Unlock Bowser in the Fire Sea`: unlocks the Bowser in the Fire Sea entrance after the required basement key tier is available.
2. Single progressive key:
   - `3626180` / `Progressive Key`, six copies, unlock order:
     1. old 8-star door.
     2. normal basement key door.
     3. old 30-star door.
     4. normal second-floor key door.
     5. old 50-star door.
     6. old 70-star door and endless stairs.

Compatibility note: `3626178` / Basement Key is still accepted as the first basement tier, and `3626179` / Second Floor Key is still accepted as the first upstairs tier. New generation should prefer one of the two modes above instead of mixing key schemes.

The old 70-star door can be walked through without its key, matching vanilla's "walk through after dialog" behavior. However, endless stairs and infinite-stairs music remain active until the 70-star key tier has been received. If the key is present, Mario uses the key unlock animation on that door.

## Castle progression items

These item IDs immediately follow the castle key items:

| ID | Suggested item name | Copies | Game behavior |
| --- | --- | ---: | --- |
| 3626271 | Castle - Progressive MIPS | 2 | First copy spawns the first MIPS rabbit if MIPS 1 is unchecked. Second copy spawns the second MIPS rabbit after MIPS 1 is checked and while MIPS 2 is unchecked. |
| 3626272 | Unlock Tower of the Wing Cap | 1 | Enables the castle lobby light and the look-up warp to Tower of the Wing Cap. The light still hides after the Wing Cap switch location is checked. |
| 3626273 | Unlock Big Boo's Haunt | 1 | Enables the castle Boo, courtyard Boo triplet, and cage Boo needed to enter Big Boo's Haunt. |
| 3626274 | Castle - Toads | 1 | Spawns all three star-giving castle Toads. Each Toad still switches to its already-collected dialog after its own location is checked. |
| 3626275 | Castle - Cannon Unlock | 1 | Removes the cannon grill outside the castle, making the already-present castle grounds cannon usable. |
| 3626276 | Castle - Yoshi | 1 | Enables the Yoshi check on the castle roof. |
| 3626555 | Unlock Vanish Cap Under the Moat | 1 | Enables the Vanish Cap Under the Moat entrance. |

The old `MIPS1Cost` and `MIPS2Cost` slot data no longer controls MIPS availability in this fork. Use the two `Castle - Progressive MIPS` items instead.

`3626245` / `Castle - Drain the Moat` is a Basement location check using the old Vanish Cap Under the Moat entrance logic.

`3626525` / `Wing Mario Over the Rainbow - Bob-omb Buddy` is a Wing Mario Over the Rainbow location check.
The matching `3626525` item is `Wing Mario Over the Rainbow - Cannon Unlock`, which unlocks the WMotR cannon.

## Cap item modes

Archipelago generation can use either the old global `Wing Cap`, `Metal Cap`, and `Vanish Cap` progression
items or the per-level cap items below. The `Per-Level Cap Items` option enables the per-level item mode.
Global caps keep their legacy IDs:

| ID | Item name |
| --- | --- |
| 3626181 | Wing Cap |
| 3626182 | Metal Cap |
| 3626183 | Vanish Cap |

Per-level cap mode uses these item IDs:

| ID | Suggested item name |
| --- | --- |
| 3626277 | Bob-omb Battlefield - Wing Cap |
| 3626278 | Castle - Wing Cap |
| 3626279 | Lethal Lava Land - Wing Cap |
| 3626280 | Shifting Sand Land - Wing Cap |
| 3626281 | Tower of the Wing Cap - Wing Cap |
| 3626282 | Wing Mario Over the Rainbow - Wing Cap |
| 3626283 | Whomp's Fortress - Metal Cap |
| 3626284 | Jolly Roger Bay - Metal Cap |
| 3626285 | Hazy Maze Cave - Metal Cap |
| 3626286 | Dire, Dire Docks - Metal Cap |
| 3626287 | Wet-Dry World - Metal Cap |
| 3626288 | Cavern of the Metal Cap - Metal Cap |
| 3626289 | Bowser in the Dark World - Metal Cap |
| 3626290 | Big Boo's Haunt - Vanish Cap |
| 3626291 | Dire, Dire Docks - Vanish Cap |
| 3626292 | Snowman's Land - Vanish Cap |
| 3626293 | Vanish Cap Under the Moat - Vanish Cap |
| 3626294 | Wet-Dry World - Vanish Cap |

## Move item modes

Archipelago generation can now choose, independently for each randomized move, whether that move is not shuffled,
uses its existing global item, or uses per-level move items.

Global move items keep their legacy IDs:

| ID | Item name |
| --- | --- |
| 3626186 | Triple Jump |
| 3626187 | Long Jump |
| 3626188 | Backflip |
| 3626189 | Side Flip |
| 3626190 | Wall Kick |
| 3626191 | Dive |
| 3626192 | Ground Pound |
| 3626193 | Kick |
| 3626194 | Climb |
| 3626195 | Ledge Grab |

Per-level move item IDs use this formula:

```text
item_id = 3626325 + area_index * 10 + move_index
```

Area order:

```text
BOB, WF, JRB, CCM, BBH, HMC, LLL, SSL, DDD, SL, WDW, TTM, THI, TTC, RR, CASTLE
```

Move order:

```text
TRIPLE, LONG, BACKFLIP, SIDE, WALL, DIVE, GROUND, KICK, CLIMB, LEDGE
```

The first per-level move item is `3626325` / `Bob-omb Battlefield - Triple Jump`.
The last per-level move item is `3626484` / `Castle - Ledge Grab`.
Castle move items also apply in Castle Grounds, Courtyard, the Princess's Secret Slide, the Secret Aquarium, and
Wing Mario Over the Rainbow. Castle move items also apply in Tower of the Wing Cap, Cavern of the Metal Cap,
Vanish Cap Under the Moat, and Bowser stages.

## Arbitrary level element items

These item IDs control level elements that were not specifically tied to the old star-select act masks.

| ID | Suggested item name |
| --- | --- |
| 3626295 | Hazy Maze Cave - Swimming Beast |
| 3626296 | Rainbow Ride - Carpets |
| 3626297 | Checkerboard Platforms |
| 3626298 | Tiny-Huge Island - Warp Pipes |
| 3626299 | Cool, Cool Mountain - Baby Penguins |
| 3626300 | Snowman's Land - Penguin |
| 3626301 | Shifting Sand Land - Pyramid Elevator |
| 3626302 | Rolling Logs |
| 3626303 | Purple Switches |
| 3626305 | Wet-Dry World - Water Level Diamond |
| 3626306 | Bob-omb Battlefield - Checkerboard Platform |
| 3626307 | Whomp's Fortress - Checkerboard Platform |
| 3626308 | Lethal Lava Land - Checkerboard Platforms |
| 3626309 | Hazy Maze Cave - Checkerboard Platform |
| 3626310 | Vanish Cap Under the Moat - Checkerboard Platforms |
| 3626311 | Lethal Lava Land - Rolling Log |
| 3626312 | Tall, Tall Mountain - Rolling Log |
| 3626313 | Bob-omb Battlefield - Purple Switch |
| 3626314 | Hazy Maze Cave - Purple Switch |
| 3626315 | Wet-Dry World - Purple Switch |
| 3626316 | Rainbow Ride - Purple Switch |
| 3626317 | Bowser in the Dark World - Purple Switch |
| 3626318 | Bowser in the Sky - Purple Switch |
| 3626319 | Tick Tock Clock - Spinners |
| 3626321 | Jolly Roger Bay - Purple Switch |
| 3626322 | Dire, Dire Docks - Purple Switch |
| 3626323 | Tall, Tall Mountain - Purple Switch |
| 3626324 | Tiny-Huge Island - Purple Switch |

## Optional items

| ID | Suggested item name |
| --- | --- |
| 3626320 | Mario's Hat |

## Start inventory slot data

When an arbitrary level element or optional item is not shuffled, Archipelago sends it in `StartInventory` instead
of placing it in the item pool or adding it to AP precollected items. This tells the game that the feature is
intentionally available from the start.

Use a JSON object keyed by item ID with counts as values:

```json
{
  "StartInventory": {
    "3626302": 1
  }
}
```

## Cosmetic slot data

The game accepts optional `MarioColors` slot data to recolor Mario's material-lit clothes/body colors. This is cosmetic only and should not be represented as an item or location.

Use a JSON object with optional RGB arrays. Each channel should be an integer from `0` through `255`.

```json
{
  "shirt": [255, 0, 0],
  "overalls": [0, 0, 255],
  "gloves": [255, 255, 255],
  "shoes": [114, 28, 14],
  "skin": [254, 193, 121],
  "hair": [115, 6, 0]
}
```

Omitted or invalid entries fall back to vanilla colors. The game-side implementation only updates the solid material light colors used for Mario's shirt/cap/arms, overalls, gloves, shoes, skin, and hair, plus the sideburn texture for `hair`. It does not recolor eye textures, mustache textures, the M logo texture, or metal-cap textures/effects.

The default values shown above reproduce vanilla Mario exactly.

## Feature item IDs

| ID | Feature index | Suggested item name |
| --- | ---: | --- |
| 3626245 | 0 | Bob-omb Battlefield - King Bob-omb |
| 3626246 | 1 | Bob-omb Battlefield - Koopa the Quick |
| 3626247 | 2 | Bob-omb Battlefield - Bob-omb Buddy |
| 3626248 | 3 | Whomp's Fortress - Whomp King |
| 3626249 | 4 | Whomp's Fortress - Fortress |
| 3626250 | 5 | Whomp's Fortress - Bob-omb Buddy |
| 3626251 | 6 | Whomp's Fortress - Hoot |
| 3626252 | 7 | Cool, Cool Mountain - Snowman's Body |
| 3626253 | 8 | Cool, Cool Mountain - Big Penguin |
| 3626254 | 9 | Jolly Roger Bay - Sunken Ship |
| 3626255 | 10 | Jolly Roger Bay - Raised Ship |
| 3626256 | 11 | Jolly Roger Bay - Bob-omb Buddy |
| 3626257 | 12 | Jolly Roger Bay - Jet Stream |
| 3626258 | 13 | Jolly Roger Bay - Unagi |
| 3626259 | 14 | Lethal Lava Land - Koopa Shell |
| 3626260 | 15 | Shifting Sand Land - Klepto Star |
| 3626261 | 16 | Tiny-Huge Island - Koopa the Quick |
| 3626262 | 17 | Tall, Tall Mountain - Ukiki |
| 3626263 | 18 | Dire, Dire Docks - Manta Ray |
| 3626264 | 19 | Dire, Dire Docks - Bowser's Sub |
| 3626265 | 20 | Dire, Dire Docks - Poles |
| 3626266 | 21 | Big Boo's Haunt - Staircase |
| 3626267 | 22 | Big Boo's Haunt - Merry-go-round |

## Feature behavior in the game

Archipelago logic should gate the relevant locations with the same feature names.

- `Bob-omb Battlefield - King Bob-omb`: spawns King Bob-omb.
- `Bob-omb Battlefield - Koopa the Quick`: spawns Koopa the Quick and his race endpoint.
- `Bob-omb Battlefield - Bob-omb Buddy`: swaps BoB from water-bomb cannons and early buddies to cannon lids and the cannon-opening buddy.
- `Whomp's Fortress - Whomp King`: spawns King Whomp. WF boss camera is used only while this is present and `Whomp's Fortress - Fortress` is not present.
- `Whomp's Fortress - Fortress`: spawns the kickable board, 1-Up, Bullet Bill, tower, tower platforms, tower door, and fortress star. Also makes WF use the star 2+ camera behavior instead of the act 1 boss camera behavior.
- `Whomp's Fortress - Bob-omb Buddy`: spawns the WF cannon-opening buddy.
- `Whomp's Fortress - Hoot`: spawns Hoot in WF.
- `Cool, Cool Mountain - Snowman's Body`: spawns the snowman body/head flow unless the Snowman's Big Head star is already collected. If that star is collected, the completed snowman is prebuilt regardless of this item.
- `Cool, Cool Mountain - Big Penguin`: spawns the racing penguin.
- `Jolly Roger Bay - Sunken Ship`: spawns the sunken ship pieces/interior.
- `Jolly Roger Bay - Raised Ship`: spawns the raised ship pieces and sliding box.
- `Jolly Roger Bay - Bob-omb Buddy`: spawns the JRB cannon-opening buddy.
- `Jolly Roger Bay - Jet Stream`: spawns the JRB jet stream, jet stream star, and whirlpool.
- `Jolly Roger Bay - Unagi`: spawns the star-holding Unagi in the wall if JRB Star 2 is not collected; after JRB Star 2 is collected, spawns the later Unagi instead.
- `Lethal Lava Land - Koopa Shell`: spawns the shell exclamation box.
- `Shifting Sand Land - Klepto Star`: spawns Klepto with the star while SSL Star 1 is not collected. If the item is missing or the star is already collected, the no-star Klepto spawns instead.
- `Tiny-Huge Island - Koopa the Quick`: spawns Koopa the Quick and his race endpoint.
- `Tall, Tall Mountain - Ukiki`: spawns Ukiki and the Ukiki cage.
- `Dire, Dire Docks - Manta Ray`: spawns the Manta Ray.
- `Dire, Dire Docks - Bowser's Sub`: spawns Bowser's Sub and its door.
- `Dire, Dire Docks - Poles`: spawns DDD poles, the pole whirlpool, the sub door, and the alternate sub object when `Dire, Dire Docks - Bowser's Sub` is not present. The normal sub no longer despawns when poles are present.
- `Big Boo's Haunt - Staircase`: spawns the hidden staircase.
- `Big Boo's Haunt - Merry-go-round`: spawns the merry-go-round, flamethrower, and merry-go-round Boo manager.

## Collected-star conditions still used by the game

These are not new feature items, but Archipelago logic should account for them when deciding reachability:

- BoB Star 1 collected enables the BoB bowling ball spawner and the relevant pit bowling ball.
- BoB Star 2 collected enables the TTM bowling-ball spawner used in BoB.
- CCM Snowman's Big Head collected causes the snowman head to be prebuilt regardless of selected act.
- JRB Star 2 collected changes which Unagi variant can spawn when `Jolly Roger Bay - Unagi` is obtained.
- SSL Star 1 collected changes `Shifting Sand Land - Klepto Star` from star Klepto to no-star Klepto.
- BBH Star 1 collected swaps ghost-hunt boos/big boo out and normal boos in.
- TTM Star 1's standalone star is always present.

MIPS, Wing Cap light/warp, Unlock Big Boo's Haunt, Toad spawns, the outside castle cannon, and castle star doors no longer depend on AP star count. The normal HUD also no longer displays the AP star count.

## Known follow-up

SSL has extra act 4-6 tweesters that were not assigned a feature item. Because act masks are ignored, those currently spawn whenever SSL loads. Either leave this as intended, gate them behind an existing feature, or add another feature item if Archipelago logic needs to model them.
