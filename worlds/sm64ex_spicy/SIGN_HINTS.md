# Sign Hint Planning

This file tracks information for a future sign-hint system. It is intentionally
untracked and is not part of the 0.2.x implementation.

## Proposed Archipelago representation

- Create one addressless event location for each physical sign.
- Lock a filler event item at each sign location.
- Give each sign location the same region and access rule as the physical sign.
- Use the sphere in which the event location becomes reachable when selecting
  an appropriate hint for that sign.
- Give every physical sign a stable sign ID before adding hint text to slot data.
  Vanilla dialog IDs are not sufficient because dialog IDs can be reused.

## Sign counts

There are 83 wooden signposts and 8 wall-mounted signs, for 91 readable signs
in total.

| Area | Wooden signposts | Wall-mounted signs | Total |
| --- | ---: | ---: | ---: |
| Castle Grounds | 4 | 0 | 4 |
| Castle Courtyard | 4 | 0 | 4 |
| Castle Interior | 0 | 8 | 8 |
| Bob-omb Battlefield | 13 | 0 | 13 |
| Whomp's Fortress | 8 | 0 | 8 |
| Jolly Roger Bay | 5 | 0 | 5 |
| Cool, Cool Mountain | 7 | 0 | 7 |
| Big Boo's Haunt | 4 | 0 | 4 |
| Hazy Maze Cave | 14 | 0 | 14 |
| Lethal Lava Land | 3 | 0 | 3 |
| Shifting Sand Land | 5 | 0 | 5 |
| Dire, Dire Docks | 1 | 0 | 1 |
| Snowman's Land | 4 | 0 | 4 |
| Wet-Dry World | 2 | 0 | 2 |
| Tall, Tall Mountain | 3 | 0 | 3 |
| Tiny-Huge Island | 3 | 0 | 3 |
| Tick Tock Clock | 0 | 0 | 0 |
| Rainbow Ride | 0 | 0 | 0 |
| The Princess's Secret Slide | 1 | 0 | 1 |
| The Secret Aquarium | 0 | 0 | 0 |
| Tower of the Wing Cap | 0 | 0 | 0 |
| Vanish Cap Under the Moat | 0 | 0 | 0 |
| Cavern of the Metal Cap | 1 | 0 | 1 |
| Wing Mario Over the Rainbow | 0 | 0 | 0 |
| Bowser in the Dark World | 1 | 0 | 1 |
| Bowser in the Fire Sea | 0 | 0 | 0 |
| Bowser in the Sky | 0 | 0 | 0 |
| **Total** | **83** | **8** | **91** |

## Bob-omb Battlefield

Bob-omb Battlefield contains 13 wooden signposts. Two are on the floating
island and belong in `Bob-omb Battlefield - Island`. The other eleven belong in
the main `Bob-omb Battlefield` region and require nothing beyond entering the
course.

| Sign | Source position | Region | Additional rule |
| --- | --- | --- | --- |
| `DIALOG_015` | `(-4000, 0, 6050)` | `Bob-omb Battlefield` | None |
| `DIALOG_008` | `(1230, 768, 3258)` | `Bob-omb Battlefield` | None |
| `DIALOG_095` | `(-4000, 0, 6300)` | `Bob-omb Battlefield` | None |
| `DIALOG_113` | `(66, 0, 6977)` | `Bob-omb Battlefield` | None |
| `DIALOG_064` | `(3394, 3072, 1846)` | `Bob-omb Battlefield - Island` | None beyond Island access |
| `DIALOG_035` | `(-3110, 104, 5064)` | `Bob-omb Battlefield` | None |
| `DIALOG_074` | `(6860, 2041, -6640)` | `Bob-omb Battlefield` | None |
| `DIALOG_104` | `(-6020, 768, 2957)` | `Bob-omb Battlefield` | None |
| `DIALOG_050` | `(-3530, 1415, 430)` | `Bob-omb Battlefield` | None |
| `DIALOG_053` | `(5053, 3073, 2180)` | `Bob-omb Battlefield - Island` | None beyond Island access |
| `DIALOG_039` | `(-2224, 990, -4359)` | `Bob-omb Battlefield` | None |
| `DIALOG_112` | `(3911, 3529, -7081)` | `Bob-omb Battlefield` | None |
| `DIALOG_032` | `(-7000, 1024, -2099)` | `Bob-omb Battlefield` | None |

Source: `levels/bob/areas/1/macro.inc.c` in sm64ap.
