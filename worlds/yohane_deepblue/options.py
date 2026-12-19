"""
Option definitions for YOHANE THE PARHELION -BLAZE in the DEEPBLUE-
"""
import typing
from dataclasses import dataclass

from Options import (
    Choice,
    DeathLinkMixin,
    DefaultOnToggle,
    FreeText,
    OptionError,
    OptionGroup,
    OptionSet,
    PerGameCommonOptions,
    Range,
    Removed,
    StartInventoryPool,
    Toggle,
)


class Deprecated(Removed):
    """
    This Option has been Removed.
    Throws an option error if set to anything but None
    """
    replacement: str = ""

    def __init__(self, value: typing.Any):
        if value:
            if self.replacement:
                raise OptionError(f"Option '{self.__class__.__name__}' is deprecated, use '{self.replacement}' instead.")
        super().__init__(value)


class InfernalAltarAccess(Choice):
    """
    Sets the condition for opening Infernal Altar

    Bosses: defeat all 8 bosses to open Infernal Altar
    Allies: Find all allies in the multiworld to open Infernal Altar
    """
    display_name = "Infernal Altar Access"
    option_bosses = 0
    option_allies = 1
    default = option_bosses

class LogicDifficulty(Choice):
    """
    Sets general logic difficulty. Specific skips can be toggled with other settings.

    Easy: No unintended skips are enabled.
    Hard: Various damage boost and similar strats are enabled.
    """
    display_name = "Logic Difficulty"
    option_easy = 0
    option_hard = 2
    default = option_easy

class EarlyChikaBlockMoved(DefaultOnToggle):
    """
    Moves some early Chika blocks to open up the randomizer.
    """
    display_name = "Move Early Chika Blocks"


class EnableYouSkips(DefaultOnToggle):
    """
    If `true` considers using You to fit through 1 tile gaps while in the air in-logic

    Note: logic_difficulty overrides this setting on hard to always be true.
    """
    display_name = "Enable You Skips"


class ProgressiveCharacterUnlocks(Toggle):
    """
    If `true` places progressive unlocks for characters and upgrades instead of individual ones.

    Example: Two items "Progressive Chika" instead of "Chika" and "Katy's Mask"
    """
    display_name = "Progressive Character Unlocks"


class UpgradeHints(OptionSet):
    """
    The type of hints to create when obtaining a character.

    - Vanilla: Hints what item is at the normal upgrade chest
    - AP: Hints where the upgrade item is located.
    """
    display_name = "Upgrade Hints"
    valid_keys = frozenset({"Vanilla", "AP"})
    default = frozenset({"Vanilla"})

    _option_vanilla = "Vanilla"
    _option_ap = "AP"


class RandomStartingWeapon(Toggle):
    """If `true` replaces the Katar in your starting inventory with a random weapon instead."""
    display_name = "Random Starting Weapon"


class Craftsanity(Toggle):
    """
    If `true` randomizes crafting results and adds their normal results to the item pool.

    WARNING: the logic for this setting is not final yet and may result in unbeatable seed.
    """
    display_name = "Craftsanity"


class RecipeRandomizationType(Choice):
    """
    Sets how recipes will be randomized.

    WARNING: the logic for this setting is not final yet and may result in unbeatable seeds.

    none: use vanilla recipes
    areas: use item groups roughly based on vanilla progress for recipes
    areas_locked: Same as areas, except only items in the given group can be used instead of
        all previous groups
    full: fully random recipes
    """
    display_name = "Recipe Randomization Type"
    option_none = 0
    option_areas = 1
    option_areas_locked = 2
    option_full = 3
    default = option_none


class Recipesanity(Deprecated):
    """
    If `true` randomizes crafting recipes.

    WARNING: the logic for this setting is not final yet and may result in unbeatable seed.
    """
    display_name = "Recipesanity"
    replacement = RecipeRandomizationType.__name__


class MaxConsumableIngredientCount(Range):
    """
    If `recipe_randomization_type` is not none, controls how many of a given consumable can
    be required for a single ingredient.
    """
    range_start = 1
    range_end = 20
    default = 3
    display_name = "Max Consumable Ingredient Count"


class MaxEnemyIngredientCount(Range):
    """
    If `recipe_randomization_type` is not none, controls how many of a given enemy material
    can be required for a single ingredient.
    """
    range_start = 1
    range_end = 20
    default = 3
    display_name = "Max Enemy Material Ingredient Count"


class MaxBreakableIngredientCount(Range):
    """
    If `recipe_randomization_type` is not none, controls how many of a given breakable
    material can be required for a single ingredient.
    """
    range_start = 1
    range_end = 20
    default = 5
    display_name = "Max Breakable Material Ingredient Count"


class DropRateIncrease(Range):
    """
    Increases the drop rates for enemy drops (including money).
    Not supported in the python client.
    """
    range_start = 0
    range_end = 100
    default = 0
    display_name = "Drop Rate Increase"


class DeathLinkGroup(FreeText):
    """Death Link only applies to players with an identical Group name.
    Games that don't support the Group option count as having an empty group name."""
    display_name = "Death Link Group"
    rich_text_doc = True


class DamageLink(Toggle):
    """When you take damage, everyone who enabled damage link also takes damage. Of course, the reverse is true too."""
    display_name = "Damage Link"


class DamageLinkGroup(FreeText):
    """Damage Link only applies to players with an identical Group name.
    Games that don't support the Group option count as having an empty group name."""
    display_name = "Damage Link Group"
    rich_text_doc = True


yohane_deepblue_option_groups = [
    OptionGroup("Logic Customization", [
        LogicDifficulty,
        EarlyChikaBlockMoved,
        EnableYouSkips,
        Craftsanity,
    ]),
    OptionGroup("Recipesanity", [
        Recipesanity,
        RecipeRandomizationType,
        MaxConsumableIngredientCount,
        MaxEnemyIngredientCount,
        MaxBreakableIngredientCount,
    ]),
]


@dataclass
class DeathLinkGroupMixin(DeathLinkMixin):
    death_link_group: DeathLinkGroup


@dataclass
class DamageLinkMixin:
    damage_link: DamageLink


@dataclass
class DamageLinkGroupMixin(DamageLinkMixin):
    damage_link_group: DamageLinkGroup


@dataclass
class YohaneDeepblueOptions(PerGameCommonOptions, DeathLinkGroupMixin, DamageLinkGroupMixin):
    start_inventory_from_pool: StartInventoryPool

    infernal_altar_access: InfernalAltarAccess
    progressive_character_unlocks: ProgressiveCharacterUnlocks
    upgrade_hints: UpgradeHints
    random_starting_weapon: RandomStartingWeapon
    drop_rate_increase: DropRateIncrease
    craftsanity: Craftsanity

    recipesanity: Recipesanity
    recipe_randomization_type: RecipeRandomizationType
    max_consumable_ingredient_count: MaxConsumableIngredientCount
    max_enemy_ingredient_count: MaxEnemyIngredientCount
    max_breakable_ingredient_count: MaxBreakableIngredientCount

    logic_difficulty: LogicDifficulty
    early_chika_blocks_moved: EarlyChikaBlockMoved
    enable_you_skips: EnableYouSkips

