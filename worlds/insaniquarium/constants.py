GAME_NAME = "Insaniquarium Deluxe"

TANKS = range(1, 5)
LEVELS = range(1, 6)
EGG_PIECES = range(1, 4)

# Vanilla price of one egg piece, by tank and level.
EGG_PRICES = [
    [150, 500, 2000, 3000, 5000],
    [750, 3000, 5000, 7500, 10000],
    [1000, 5000, 7500, 10000, 15000],
    [3000, 25000, 50000, 75000, 99999],
]
# Client SlotTypes order. Only fish and potions get random prices, food and weapons are often free anyway.
SHOP_SLOTS = ["guppy", "breeder", "food quality", "food quantity", "carnivore", "star potion", "starcatcher",
              "guppycruncher", "beetlemuncher", "ultravore", "weapon", "egg"]
RANDOM_PRICE_SLOTS = {0, 1, 4, 5, 6, 7, 8, 9}

MAX_MONEY_CHECKS = 10  # per level
MAX_ALIEN_CHECKS = 10  # per alien

# The client's AlienStringToType() matches these by substring.
SYLVESTER = "Sylvester"
BALROG = "Balrog"
GUS = "Gus"
DESTRUCTOR = "Destructor"
PSYCHOSQUID = "Psychosquid"
ULYSSES = "Ulysses"
BILATERUS = "Bilaterus"
WEAK_SYLVESTER = "Weak Sylvester"  # not a check, only used to pad out gentle alien lists

ALIENS = [SYLVESTER, BALROG, GUS, DESTRUCTOR, PSYCHOSQUID, ULYSSES, BILATERUS]
HARD_ALIENS = [DESTRUCTOR, PSYCHOSQUID, ULYSSES, BILATERUS]

# Guaranteed vanilla appearances as (tank, level), from the client's LevelSettings.cpp and Board.cpp.
VANILLA_ALIENS: dict[str, list[tuple[int, int]]] = {
    SYLVESTER: [(1, 3), (2, 1)],
    BALROG: [(1, 4), (1, 5), (2, 2), (3, 1), (4, 1)],
    GUS: [(2, 3), (2, 5), (3, 2), (4, 3)],
    DESTRUCTOR: [(2, 4), (2, 5)],
    PSYCHOSQUID: [(3, 3), (3, 5)],
    ULYSSES: [(3, 4), (3, 5)],
    BILATERUS: [(4, 2), (4, 4), (4, 5)],
}


def has_weapon_shop(tank: int, level: int) -> bool:
    """1-1, 1-2, 2-1, 3-1 and 4-1 have no weapon button, so received weapon levels cannot be bought there."""
    return level >= 3 if tank == 1 else level >= 2


def has_food_shop(tank: int, level: int) -> bool:
    """1-1 is the only level without food upgrades."""
    return (tank, level) != (1, 1)
