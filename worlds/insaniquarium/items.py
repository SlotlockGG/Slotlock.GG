"""Item table. IDs and names must match APDefinitions.h in the game client - do not renumber."""
from __future__ import annotations

from typing import NamedTuple

from BaseClasses import Item, ItemClassification as IC

from .constants import GAME_NAME


class InsaniquariumItem(Item):
    game = GAME_NAME


class ItemData(NamedTuple):
    id: int
    category: str
    classification: IC
    quantity: int = 0  # copies in the default pool; everything with 0 is added by options


FOOD_QUALITY = "Food Quality Upgrade"
FOOD_QUANTITY = "Food Quantity Upgrade"
PET_SLOT = "Pet Slot Upgrade"
WEAPON = "Progressive Weapon Upgrade"
STARTING_MONEY = "Starting Money +100"
BONUS_TICKET = "Bonus Level Ticket"
BONUS_GUPPY = "Bonus Starting Guppy"
TRAP_ALIENS = "Alien Attack Trap"
TRAP_FAMINE = "Famine Trap"
TRAP_INVISIBLE = "Invisible Fish Trap"
TRAP_SPEED = "Speed Trap"
TRAP_WAVY = "Wavy Screen Trap"
TRAP_PRICE_HIKE = "Price Hike Trap"
TRAP_COIN_THIEF = "Coin Thief Trap"
TRAP_WEAPON_DOWNGRADE = "Weapon Downgrade Trap"
TRAP_BOMB_RAIN = "Bomb Rain Trap"

CARNIVORE = "Carnivore License"
STARCATCHER = "Starcatcher License"
GUPPYCRUNCHER = "Guppycruncher License"
BEETLEMUNCHER = "Beetlemuncher License"
ULTRAVORE = "Ultravore License"
LICENSES = [CARNIVORE, STARCATCHER, GUPPYCRUNCHER, BEETLEMUNCHER, ULTRAVORE]  # in client bit order

TANK_LEVELS = {tank: f"Progressive Tank {tank} Level" for tank in range(1, 5)}

SHOP_DISCOUNT = "Shop Discount"
SLOWER_HUNGER = "Slower Hunger"
FISH_REVIVE = "Fish Revive"
ALIEN_REPELLENT = "Alien Repellent"
SHELL_PACK = "Shell Pack +5000"

TANK_UNLOCKS = {tank: f"Tank {tank} Unlock" for tank in range(1, 5)}

# In client order: ids 201-224. The last four are the vanilla shell-shop bonus pets.
PETS = [
    "Stinky the Snail", "Niko the Oyster", "Itchy the Swordfish", "Prego the Mom Fish",
    "Zorf the Seahorse", "Clyde the Jellyfish", "Vert the Skeleton", "Rufus the Crab",
    "Meryl the Mermaid", "Wadsworth the Whale", "Seymour the Turtle", "Shrapnel the Blowfish",
    "Gumbo the Angler", "Blip the Porpoise", "Rhubarb the Hermit Crab", "Nimbus the Manta Ray",
    "Amp the Electric Eel", "Gash the Shark", "Angie the Angelfish", "Presto the Tadpole",
    "Brinkley the Scuba Elephant", "Nostradamus the Nose", "Stanley the Sea Serpent", "Walter the Penguin",
]

# Pets that help survive an alien wave.
COMBAT_PETS = frozenset({
    "Itchy the Swordfish", "Rufus the Crab", "Wadsworth the Whale", "Gash the Shark", "Stanley the Sea Serpent",
})
# Pets that make money, collect coins or keep fish fed and alive.
SUPPORT_PETS = frozenset({
    "Stinky the Snail", "Niko the Oyster", "Prego the Mom Fish", "Zorf the Seahorse", "Clyde the Jellyfish",
    "Vert the Skeleton", "Meryl the Mermaid", "Seymour the Turtle", "Angie the Angelfish",
    "Brinkley the Scuba Elephant",
})
HELPER_PETS = COMBAT_PETS | SUPPORT_PETS

ITEM_TABLE: dict[str, ItemData] = {
    **{name: ItemData(tank, "Unlock", IC.progression, 1) for tank, name in TANK_UNLOCKS.items()},
    FOOD_QUALITY: ItemData(100, "Upgrade", IC.progression, 2),
    FOOD_QUANTITY: ItemData(101, "Upgrade", IC.progression, 8),
    PET_SLOT: ItemData(102, "Upgrade", IC.progression),
    STARTING_MONEY: ItemData(103, "Bonus", IC.filler),
    WEAPON: ItemData(104, "Upgrade", IC.progression, 10),
    BONUS_TICKET: ItemData(105, "Bonus", IC.filler),
    BONUS_GUPPY: ItemData(106, "Bonus", IC.filler),
    **{
        name: ItemData(
            201 + index,
            "Pet" if index < 20 else "Bonus Pet",
            # Any helper pet satisfies a gate, so a single one should not grab a priority location.
            IC.progression_deprioritized_skip_balancing if name in HELPER_PETS else IC.useful,
            1,
        )
        for index, name in enumerate(PETS)
    },
    TRAP_ALIENS: ItemData(301, "Trap", IC.trap),
    TRAP_FAMINE: ItemData(302, "Trap", IC.trap),
    TRAP_INVISIBLE: ItemData(311, "Trap", IC.trap),
    TRAP_SPEED: ItemData(312, "Trap", IC.trap),
    TRAP_WAVY: ItemData(313, "Trap", IC.trap),
    TRAP_PRICE_HIKE: ItemData(314, "Trap", IC.trap),
    TRAP_COIN_THIEF: ItemData(315, "Trap", IC.trap),
    TRAP_WEAPON_DOWNGRADE: ItemData(316, "Trap", IC.trap),
    TRAP_BOMB_RAIN: ItemData(317, "Trap", IC.trap),
    **{name: ItemData(401 + index, "License", IC.progression) for index, name in enumerate(LICENSES)},
    **{name: ItemData(410 + tank, "Level", IC.progression) for tank, name in TANK_LEVELS.items()},
    SHOP_DISCOUNT: ItemData(421, "Helper", IC.useful),
    SLOWER_HUNGER: ItemData(422, "Helper", IC.useful),
    FISH_REVIVE: ItemData(423, "Helper", IC.filler),
    ALIEN_REPELLENT: ItemData(424, "Helper", IC.filler),
    SHELL_PACK: ItemData(425, "Bonus", IC.filler),
}

item_name_to_id = {name: data.id for name, data in ITEM_TABLE.items()}

item_name_groups: dict[str, set[str]] = {}
for _name, _data in ITEM_TABLE.items():
    item_name_groups.setdefault(_data.category, set()).add(_name)
item_name_groups["Any Pet"] = set(PETS)
item_name_groups["Combat Pets"] = set(COMBAT_PETS)
item_name_groups["Support Pets"] = set(SUPPORT_PETS)
