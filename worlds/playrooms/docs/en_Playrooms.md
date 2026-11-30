# Playrooms

## What does randomization do to this game?

Every purchase and milestone sends a check instead of giving its vanilla reward:

- **Rooms:** collecting each *Room Percent Step* % of a room's balls (Playroom, Waiting Area, Backroom, Poolroom, School, Office, Hotel).
- **Ball pits:** filling each of the 8 ball pits. The vanilla pit rewards (Sprint, Coffee Machine, Crouch, Fruit Basket) are items.
- **shop.exe:** every tool purchase (Flashlight, Push Broom, 3 Ball Vacuums, Hand Vacuum, Scanner, 3 Charging Stations, 8 Robot Vacuums).
- **skills.exe:** every level of every skill (214 levels). Skills come back as *Progressive* items.
- **Key board:** each of the 6 door keys. The keys themselves are items, and every key board slot can be bought at any time (you only need the money).
- **Ball vents and day clocks:** unlocking each of the 9 vents and 9 clocks. Each is its own item.
- **Finds:** picking up each of the 14 furniture collectables (furniture becomes filler). Optional: the 20 sparrows.

Buying something in game never gives you the vanilla item; it only comes from the multiworld.

Filler items are Cash Bundles, Bonus Balls, Coffee Breaks, Fruit Snacks and **Ball Pick Ups**. A Ball Pick Up
takes 20 balls from a random room and drops them into the ball pit the game would fill next; they pay out and
count toward room % and pit checks like balls you deposited yourself.

## What is the goal?

Configurable: fill the final pit, fill all pits, fill X pits, or collect X% of all balls.

## Logic notes

- Money is one per ball. Purchases are in logic once the rooms you can open hold enough balls to pay for that purchase and every cheaper one.
- Shop and skill slots keep their vanilla unlock rules (door keys, tools, full pits).
- No ball pit is in logic until you have level 1 of each hand upgrade (Quick Hands, Big Pockets, Quick Grab,
  Vacuum Collect, Long Arms, Ball Magnet). The *Start With Hand Upgrades* option gives you those six levels
  at the start instead.
