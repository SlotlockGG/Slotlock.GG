"""Content entitlement policy shared by generation and client metadata export."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


LEGACY_CONTENT_POLICY_ID = "base-and-free-content-v1"
CONTENT_POLICY_ID = "base-free-and-optional-paid-dlc-v2"


@dataclass(frozen=True)
class DlcItemDefinition:
    native_id: str
    category: str

    @property
    def is_shard(self) -> bool:
        return self.category.endswith("SHARD") or self.category == "SKILL"


@dataclass(frozen=True)
class DlcPackDefinition:
    option_name: str
    display_name: str
    dlc_key: str
    items: tuple[DlcItemDefinition, ...]
    enemy_ids: tuple[str, ...] = ()

    @property
    def equipment(self) -> tuple[DlcItemDefinition, ...]:
        return tuple(item for item in self.items if not item.is_shard)

    @property
    def shards(self) -> tuple[DlcItemDefinition, ...]:
        return tuple(item for item in self.items if item.is_shard)


DLC_PACKS = (
    DlcPackDefinition(
        option_name="iga_back_pack",
        display_name="IGA's Back Pack",
        dlc_key="DLC_0002",
        items=(
            DlcItemDefinition("SwordWhip", "WEAPON"),
            DlcItemDefinition("NeverSatisfied", "TRIGGERSHARD"),
        ),
        enemy_ids=("N2013",),
    ),
    DlcPackDefinition(
        option_name="succubus_cosmetic_pack",
        display_name="Succubus Cosmetic Pack",
        dlc_key="DLC_0009",
        items=(
            DlcItemDefinition("Scythe", "WEAPON"),
            DlcItemDefinition("Scythe2", "WEAPON"),
            DlcItemDefinition("Scythe4", "WEAPON"),
            DlcItemDefinition("AlluringHorns", "HEAD"),
            DlcItemDefinition("VampiricSkinsuit", "BODY"),
            DlcItemDefinition("VampiricSkinsuit2", "BODY"),
            DlcItemDefinition("VampiricSkinsuit4", "BODY"),
            DlcItemDefinition("VampiricWings", "ACCESSORY1"),
            DlcItemDefinition("VampiricChoker", "MUFFLER"),
            DlcItemDefinition("Dreamsteal", "TRIGGERSHARD"),
        ),
    ),
    DlcPackDefinition(
        option_name="magical_girl_cosmetic_pack",
        display_name="Magical Girl Cosmetic Pack",
        dlc_key="DLC_0010",
        items=(
            DlcItemDefinition("MagicalScepter", "WEAPON"),
            DlcItemDefinition("MagicalScepter2", "WEAPON"),
            DlcItemDefinition("MagicalScepter4", "WEAPON"),
            DlcItemDefinition("MagicalGirlHead", "HEAD"),
            DlcItemDefinition("MagicalGirlBody", "BODY"),
            DlcItemDefinition("MagicalGirlBody2", "BODY"),
            DlcItemDefinition("MagicalGirlBody4", "BODY"),
            DlcItemDefinition("MagicalGirlAccessory", "ACCESSORY1"),
            DlcItemDefinition("SummonBuChan", "TRIGGERSHARD"),
            DlcItemDefinition("FamiliaBuChan", "FAMILIARSHARD"),
        ),
    ),
    DlcPackDefinition(
        option_name="japanesque_cosmetic_pack",
        display_name="Japanesque Cosmetic Pack",
        dlc_key="DLC_0011",
        items=(
            DlcItemDefinition("Wagasa", "WEAPON"),
            DlcItemDefinition("Wagasa2", "WEAPON"),
            DlcItemDefinition("Wagasa4", "WEAPON"),
            DlcItemDefinition("Kanzashi", "HEAD"),
            DlcItemDefinition("FestivalKimono", "BODY"),
            DlcItemDefinition("FestivalKimono2", "BODY"),
            DlcItemDefinition("FestivalKimono4", "BODY"),
            DlcItemDefinition("Sarashi", "ACCESSORY1"),
            DlcItemDefinition("FestivalMask", "ACCESSORY1"),
            DlcItemDefinition("SakuraRain", "TRIGGERSHARD"),
        ),
    ),
)

DLC_PACKS_BY_OPTION = {pack.option_name: pack for pack in DLC_PACKS}
DLC_PACK_BY_NATIVE_ITEM_ID = {
    item.native_id: pack
    for pack in DLC_PACKS
    for item in pack.items
}
PAID_DLC_NATIVE_ITEM_IDS = frozenset(DLC_PACK_BY_NATIVE_ITEM_ID)
PAID_DLC_SHARDS = tuple(item.native_id for pack in DLC_PACKS for item in pack.shards)
PAID_DLC_ENEMY_IDS = frozenset(enemy_id for pack in DLC_PACKS for enemy_id in pack.enemy_ids)

# The Shantae and Journey crossover equipment was distributed in free updates,
# despite the game's data table marking the rows as DLC.
FREE_DLC_EQUIPMENT = (
    ("Weapon", "PirateGun1"),
    ("Weapon", "PirateGun3"),
    ("Weapon", "PirateGun5"),
    ("Weapon", "PirateSword1"),
    ("Weapon", "PirateSword3"),
    ("Weapon", "PirateSword5"),
    ("Headgear", "ShantaeBandana"),
    ("Armor", "ShantaeOutfit1"),
    ("Armor", "ShantaeOutfit3"),
    ("Armor", "ShantaeOutfit5"),
    ("Accessory", "ShantaeVest"),
    ("Accessory", "ShantaeTiara"),
    ("Scarf", "JourneyScarf"),
)
FREE_DLC_SHARDS = ("Fireball",)
FREE_DLC_NATIVE_ITEM_IDS = frozenset(native_id for _category, native_id in FREE_DLC_EQUIPMENT)
FREE_DLC_NATIVE_ITEM_IDS |= frozenset(FREE_DLC_SHARDS)

# Crown of Creation is a vanilla Bathin shop unlock. ItemMaster marks it as DLC,
# but it does not require a paid entitlement and is present in every installation.
BASE_CONTENT_WITH_DLC_FLAG = frozenset({"MonarchCrown"})


def is_supported_item(native_id: str, item_row: Mapping[str, Any]) -> bool:
    """Return whether an item belongs to the always-available base/free pool."""
    if native_id in PAID_DLC_NATIVE_ITEM_IDS:
        return False
    return (
        not item_row.get("IsDLC", False)
        or native_id in FREE_DLC_NATIVE_ITEM_IDS
        or native_id in BASE_CONTENT_WITH_DLC_FLAG
    )


def is_supported_enemy(enemy_id: str) -> bool:
    """Return whether an enemy belongs to the always-available base/free pool."""
    return enemy_id not in PAID_DLC_ENEMY_IDS


def enabled_dlc_option_names(options: Any) -> frozenset[str]:
    return frozenset(
        pack.option_name
        for pack in DLC_PACKS
        if bool(getattr(options, pack.option_name))
    )


def enabled_dlc_native_item_ids(options: Any, include_shards: bool) -> frozenset[str]:
    enabled_options = enabled_dlc_option_names(options)
    return frozenset(
        item.native_id
        for pack in DLC_PACKS
        if pack.option_name in enabled_options
        for item in pack.items
        if include_shards or not item.is_shard
    )
