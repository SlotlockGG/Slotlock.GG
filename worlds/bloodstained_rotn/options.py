from dataclasses import dataclass

from Options import Choice, DefaultOnToggle, OptionGroup, PerGameCommonOptions, Range, Toggle, DeathLink, StartInventory

class StartChestHasWeapon(Toggle):
    """
    Guarantees Starting Chest will have a Weapon
    """

    display_name = "Starting Chest has Weapon"


class ShuffleShards(DefaultOnToggle):
    """
    Adds Shards to be shuffled.

    When disabled, Shards use their vanilla drop behavior.
    """

    display_name = "Shuffle Shards"


class IgaBackPack(Toggle):
    """Adds IGA's Back Pack items. When shards are shuffled, IGA's shard drop is also a location.

    The client requires this DLC to be installed when the IGA shard location is present.
    """

    display_name = "IGA's Back Pack"


class SuccubusCosmeticPack(Toggle):
    """Adds the Succubus Cosmetic Pack equipment and, when shards are shuffled, Dream Steal.

    Items from an unowned pack are skipped by the client.
    """

    display_name = "Succubus Cosmetic Pack"


class MagicalGirlCosmeticPack(Toggle):
    """Adds the Magical Girl Cosmetic Pack equipment and, when shards are shuffled, its two shards.

    Items from an unowned pack are skipped by the client.
    """

    display_name = "Magical Girl Cosmetic Pack"


class JapanesqueCosmeticPack(Toggle):
    """Adds the Japanesque Cosmetic Pack equipment and, when shards are shuffled, Sakura Storm.

    Items from an unowned pack are skipped by the client.
    """

    display_name = "Japanesque Cosmetic Pack"


class Difficulty(Choice):
    """
    The selected difficulty must match the new Bloodstained story save. All difficulties use the same static pak.
    """
    display_name = "Difficulty Choice"
    option_normal = 0
    option_hard = 1
    option_nightmare = 2
    default = 0

    @property
    def enemy_keys(self) -> list[str]:
        mapping = {
            "normal": ["Enemies", "Normal"],
            "hard": ["Enemies", "Hard"],
            "nightmare": ["Enemies", "Hard"],
        }
        return mapping[self.current_key]


class VerticalProgressiveMovement(Choice):
    """
    Use Progressive Vertical Movement, Double Jump -> High Jump -> Dimension Shift

    Dimension Shift is extremely overpowered, so this forces it to appear
    in later spheres.
    """

    display_name = "Vertical Progressive Movement"
    option_progressive = 0
    option_separate = 1
    default = 1

class DropExperienceMultiplier(Range):
    """
    Modifies Drop Experience Multiplier from any Enemies killed.

    When set to 2, the player will recieve double the experience from enemies.
    """

    display_name = "Experience Multiplier"
    range_start = 1
    range_end = 100
    default = 2

class DropMoneyMultiplier(Range):
    """
    Modifies Money Dropped Multiplier from any Enemies killed.

    When set to 2, the player will recieve double the experience from enemies.
    """

    display_name = "Drop Money Multiplier"
    range_start = 1
    range_end = 100
    default = 1

class DropShardMultipler(Range):
    """
    Modifies Shard Dropped Multiplier from any Enemies killed.

    When set to 2, the player will double the drop shard chance from enemies.
    """

    display_name = "Drop Shard Multiplier"
    range_start = 1
    range_end = 100
    default = 2

class DropItemMultiplier(Range):
    """
    Modifies Item Dropped Multiplier from any Enemies killed.

    When set to 2, the player will recieve double the items from enemies.
    """

    display_name = "Drop Item Multiplier"
    range_start = 1
    range_end = 100
    default = 1

class DropShardInitialGrade(Range):
    """
    Since Shards are shuffled a shard can only be obtained once.
    To account for this, the option allows the player to set a default shard level on collection.

    When set to 5, the player will recieve a Grade 5 Sharp anytime a shard is collected.
    """

    display_name = "Drop Shard Initial Grade"
    range_start = 1
    range_end = 9
    default = 5


@dataclass
class RitualOptions(PerGameCommonOptions):
    chest_starts_with_weapon: StartChestHasWeapon
    shuffle_shards: ShuffleShards
    iga_back_pack: IgaBackPack
    succubus_cosmetic_pack: SuccubusCosmeticPack
    magical_girl_cosmetic_pack: MagicalGirlCosmeticPack
    japanesque_cosmetic_pack: JapanesqueCosmeticPack
    death_link: DeathLink
    start_inventory: StartInventory
    drop_experience_multiplier: DropExperienceMultiplier
    drop_money_multiplier: DropMoneyMultiplier
    drop_shard_multiplier: DropShardMultipler
    drop_item_multiplier: DropItemMultiplier
    drop_shard_initial_grade: DropShardInitialGrade
    difficulty: Difficulty
    # vertical_progressive_movement: VerticalProgressiveMovement


ritual_option_groups = [
    OptionGroup(
        "DLC Options",
        [IgaBackPack, SuccubusCosmeticPack, MagicalGirlCosmeticPack, JapanesqueCosmeticPack],
    ),
]
