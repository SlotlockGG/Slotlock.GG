{{Infobox game
|boxart = [[File:Super mario 64.png]]
|series = {{series|Super Mario}}
|platform = {{wp|Personal computer|PC}}<ref>''SM64: Spicy Mycena 64'' uses a modified SM64EX build. SM64EX is a PC port of ''Super Mario 64''.</ref>
|genre = {{genre|Platformer}}, {{genre|Action-adventure game|action-adventure}}
|developer = {{wp|Nintendo Entertainment Analysis & Development|Nintendo EAD}}
|publisher = {{wp|Nintendo}}
|ap-maintainer = Alchav
|ap-status = Custom
|ap-repolink = [https://github.com/Alchav/Archipelago/tree/spicy-mycena-64 GitHub]
|ap-setuplink = [https://github.com/Alchav/Archipelago/blob/spicy-mycena-64/worlds/sm64ex_spicy/docs/setup_en.md GitHub]
|ap-download = [https://github.com/Alchav/Archipelago/releases?q=%22Spicy%20Mycena%2064%22&expanded=true GitHub]
}}
{{hatnote|This page is about the custom implementation. For the core-verified implementation, see [[Super Mario 64]].}}
{{asbox|subject=game|category=Game stubs}}

'''{{PAGENAME}}''' is a [[Custom]] game for [[Archipelago]]. It is a fork of the [[Super Mario 64|core-verified ''Super Mario 64'' implementation]] built for a modified SM64EX build.

The fork keeps ''Super Mario 64'''s star locations as Archipelago checks, but changes progression to focus on castle unlocks, level objects, movement abilities, caps, cannons, paintings instead of placing Power Stars in the item pool.

== Features ==
Since ''Spicy Mycena 64'' is a fork of an existing [[APWorld]], most basic play and setup expectations come from [[Super Mario 64]]. The sections below focus on the major gameplay and randomizer differences.

=== No Power Star item pool ===
Power Stars are still checks. Collecting a star sends the item placed at that star's Archipelago location.

Unlike the core implementation, Power Stars are not generated as progression items. Castle access, MIPS, Toads, Yoshi, the outside castle cannon, and other star-count gates are handled by dedicated progression items instead.

The old 1-star and 3-star castle doors require no stars in this fork, so the first floor is more open from the start.

=== Castle progression ===
The old star-count castle progression is replaced with key and feature items.

Key progression may be grouped by door type or combined into one progressive item:
* {{item|p|Dark World Key}} unlocks the old 8-star door.
* {{item|p|Progressive Basement Key}} unlocks the basement key door, then the old 30-star door.
* {{item|p|Progressive Upstairs Key}} unlocks the second floor key door, then the old 50-star door, then the old 70-star door and endless stairs.
* {{item|p|Progressive Key}} can be used instead, giving all six castle key tiers in one combined progression line.

Additional castle features are also item-gated:
* {{item|p|Castle - Progressive MIPS}} controls the two MIPS checks.
* {{item|p|Unlock Tower of the Wing Cap}} enables the lobby light and Tower of the Wing Cap warp.
* {{item|p|Unlock Big Boo's Haunt}} enables the courtyard Boo flow needed for Big Boo's Haunt.
* {{item|p|Castle - Toads}} enables the three castle Toad checks.
* {{item|p|Castle - Cannon Unlock}} opens the cannon outside the castle.
* {{item|p|Castle - Yoshi}} enables the Yoshi check on the castle roof. Logic also expects access to the roof cannon.
* {{item|p|Unlock Bowser in the Fire Sea}} enables the Bowser in the Fire Sea entrance after the relevant key progression has been found.

=== Level feature items ===
The modified game no longer relies on the star-select menu to decide which level objects are present. Depending on your option choices, objects that were previously tied to acts or selected stars are all present together or unlocked with Archipelago items.

Examples include:
* Bosses and races, such as {{item|p|Bob-omb Battlefield - King Bob-omb}}, {{item|p|Whomp's Fortress - Whomp King}}, {{item|p|Cool, Cool Mountain - Big Penguin}}, {{item|p|Shifting Sand Land - Klepto Star}}, and {{item|p|Tiny-Huge Island - Koopa the Quick}}.
* Bob-omb Buddies and cannon unlock flow for courses with cannons.
* Jolly Roger Bay objects such as the sunken ship, raised ship, Unagi, the jet stream, and its Bob-omb Buddy.
* Dire, Dire Docks objects such as the manta ray, Bowser's submarine, and poles.
* Big Boo's Haunt objects such as the staircase and merry-go-round.

Whomp King and the Jolly Roger Bay Jet Stream have been moved to make room for them to coexist with the Whomp Fortress and Sunken Ship, respectively. The Go on a Ghost Hunt star was moved so you don't need the stairs to reach it.

The '''Level Features''' option controls the original act-specific feature items, one-off level features, Checkerboard Platforms, Rolling Logs, Purple Switches, and Treasure Chests. One-off features include {{item|p|Hazy Maze Cave - Swimming Beast}}, {{item|p|Rainbow Ride - Carpets}}, {{item|p|Tiny-Huge Island - Warp Pipes}}, {{item|p|Cool, Cool Mountain - Baby Penguins}}, {{item|p|Snowman's Land - Penguin}}, {{item|p|Shifting Sand Land - Pyramid Elevator}}, {{item|p|Wet-Dry World - Water Level Diamond}}, and {{item|p|Tick Tock Clock - Spinners}}.

It has four modes:
* '''Not Shuffled''': every level feature starts unlocked.
* '''Per Act Only''': only features originally tied to selected Stars are shuffled. One-off features, Checkerboard Platforms, Rolling Logs, Purple Switches, and Treasure Chests start unlocked.
* '''Global''': all level features are shuffled. Checkerboard Platforms, Rolling Logs, Purple Switches, and Treasure Chests use one global item for each family.
* '''Per Level''': all level features are shuffled, using separate level-specific Checkerboard Platform, Rolling Log, Purple Switch, and Treasure Chest items where applicable.

Bob-omb Buddies have four modes:
* '''Not Shuffled''': every Buddy starts available.
* '''Per Act Only''': only the original Bob-omb Battlefield, Whomp's Fortress, and Jolly Roger Bay Buddy items are shuffled.
* '''Global''': one {{item|p|Bob-omb Buddies}} item enables every Buddy.
* '''Per Level''': every level's Buddy receives a separate unlock item.

If a feature or optional item is not shuffled, it is not added to the Archipelago item pool and is not AP precollected. Instead, it is listed in the slot data <code>StartInventory</code> field so the game knows the feature should begin unlocked.

=== Cap items ===
Special caps can be generated in either global or per-level mode.

Global cap mode uses the familiar {{item|p|Wing Cap}}, {{item|p|Metal Cap}}, and {{item|p|Vanish Cap}} items.

Per-level cap mode replaces those with separate cap items for each relevant course or secret stage, such as {{item|p|Lethal Lava Land - Wing Cap}}, {{item|p|Jolly Roger Bay - Metal Cap}}, or {{item|p|Vanish Cap Under the Moat - Vanish Cap}}.

=== Move items ===
Move randomizer is split into ten separate options, one for each randomized move: Triple Jump, Long Jump, Backflip, Side Flip, Wall Kick, Dive, Ground Pound, Kick, Climb, and Ledge Grab.

Each move can be configured independently:
* '''Not Shuffled''': the game starts with that move unlocked.
* '''Global''': one item unlocks that move everywhere, such as {{item|p|Triple Jump}}.
* '''Per Level''': separate level-specific items unlock that move in matching main courses, such as {{item|p|Whomp's Fortress - Wall Kick}}. Castle, castle grounds, secret courses, cap stages, and Bowser stages use Castle move items such as {{item|p|Castle - Side Flip}}.

=== Coin Stars ===
Coin Stars are always included as checks. Unlike the core implementation's old 100-coin behavior, this fork lets each course choose its own coin requirement.

Each of the 15 main courses has its own Coin Star Requirement option. The value can be set from 1 up to that course's maximum coin total.

The optional '''Permanent Coin Collection''' setting saves each collected coin for that course. Collected coins remain collected across deaths and level exits, and returning to the course restores the accumulated coin count. This also allows coins from different entrances, routes, or one-way paths to contribute to the same Coin Star over multiple visits.

=== Coinsanity ===
Coinsanity adds extra checks for collecting coins.

Coinsanity locations may also be added automatically if the selected item options create more items than the standard location pool can hold.

=== Entrance randomizer differences ===
''Spicy Mycena 64'' supports the same broad entrance randomizer categories as the core implementation: courses only, courses and secrets in separate pools, or courses and secrets in the same pool.

Wet-Dry World and Tick Tock Clock have extra entrance behavior in this fork.

Wet-Dry World is shuffled as three independent variants:
* Low water entry.
* Middle water entry.
* High water entry.

Tick Tock Clock is shuffled as four independent variants:
* Stopped time.
* Slow time.
* Random time.
* Fast time.

Each variant can receive a different shuffled destination, and other castle entrances can lead directly to a specific Wet-Dry World water height or Tick Tock Clock speed.

Unlike the core implementation, the visible Tick Tock Clock hands stay at the real Tick Tock Clock entrance. The real TTC entrance still uses the clock hands to choose which TTC source variant is entered, even if those variants have different shuffled destinations.

=== Other options ===
Notable options include:
* '''Per-Level Cap Items''': switches from global cap items to per-level cap items.
* '''Move options''': choose whether each movement ability is not shuffled, shuffled globally, or shuffled as per-level items.
* '''Combined Progressive Castle Keys''': uses one six-step {{item|p|Progressive Key}} instead of separate castle key groups.
* '''Bob-omb Buddy Items''': leaves all Buddies unlocked, shuffles only the original three act-specific Buddies, uses one global item, or uses separate level items.
* '''Progressive Bowser Arena Bomb Items''': leaves arena bombs available, shuffles five global progressive bombs, or shuffles separate bombs for each Bowser arena. The fifth global bomb only affects Bowser in the Sky.
* '''Bowser Stage Extra 1-Ups''': chooses how the special extra 1-Ups in Bowser in the Dark World and Bowser in the Fire Sea are unlocked.
* '''1-Up Checks''': adds freestanding, triggered, sliding, butterfly, and block-spawned 1-Ups as location checks.
* '''Include Mario's Hat''': adds {{item|u|Mario's Hat}} as a useful item. If disabled, the game starts with it unlocked through <code>StartInventory</code>.
* '''Mario Colors''': a cosmetic option that recolors Mario's shirt, overalls, gloves, shoes, skin, and hair.
* '''Music Shuffle''': can use vanilla music, shuffle a deterministic music map, or randomize music when areas load.
* '''Easy Butterflies''': makes butterfly 1-Ups easier to obtain.
* '''No Despawns''': prevents coins and 1-Ups from disappearing over time, and grants them if they fall into a void or lava.
* '''Permanent Coin Collection''': permanently records collected coins within each course, allowing Coin Star progress to continue across deaths and level exits.

== Resources ==
* SM64EX fork (use this link in sm64ap-launcher as the repository for a custom build): [https://github.com/Alchav/sm64ex GitHub]
* APWorld fork: [https://github.com/Alchav/Archipelago/tree/spicy-mycena-64 GitHub]

== Notes ==
<references />

{{navbox Mario}}
[[Category:Games with Death Link]]
[[Category:Games with Entrance Randomizer]]
[[Category:Mario games]]
[[Category:PC games]]
[[Category:Nintendo 64 games]]
[[Category:Implementations of Super Mario 64]]
