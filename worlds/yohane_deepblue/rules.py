import dataclasses
from collections.abc import Mapping
from typing import Any, Self

from typing_extensions import override

from BaseClasses import CollectionState
from NetUtils import JSONMessagePart
from Options import Toggle
from rule_builder.rules import (
    CanReachLocation,
    CanReachRegion,
    False_,
    Filtered,
    Has,
    HasAny,
    OptionFilter,
    Or,
    Rule,
    TWorld,
    WrapperRule,
)
from worlds.AutoWorld import World

from .data import ItemNames, LocationNames
from .data.constants import GAME_NAME
from .locations import crafting_locations, location_table, region_groups
from .options import EarlyChikaBlockMoved, EnableYouSkips, InfernalAltarAccess, LogicDifficulty

you_enabled_filter = [OptionFilter(EnableYouSkips, EnableYouSkips.option_true)]
chika_blocks_filter = [OptionFilter(EarlyChikaBlockMoved, EarlyChikaBlockMoved.option_false)]
easy_mode_filter = [OptionFilter(LogicDifficulty, LogicDifficulty.option_easy)]
not_easy_mode_filter = [OptionFilter(LogicDifficulty, LogicDifficulty.option_easy, "ne")]
boss_goal_filter = [OptionFilter(InfernalAltarAccess, InfernalAltarAccess.option_bosses)]
non_boss_goal_filter = [OptionFilter(InfernalAltarAccess, InfernalAltarAccess.option_bosses, "ne")]

soarshoes_rule = Has(ItemNames.fallen_angels_soarshoes)
gloves_rule = Has(ItemNames.gloves_of_might)
sea_charm_rule = Has(ItemNames.sea_deitys_charm)
accessory_slot_rule = Has(ItemNames.extra_accessory_slot)

lailaps_rule = Has(ItemNames.lailaps_unlock)
chika_rule = Has(ItemNames.chika_unlock)
riko_rule = Has(ItemNames.riko_unlock)
kanan_rule = Has(ItemNames.kanan_unlock)
dia_rule = Has(ItemNames.dia_unlock)
you_rule = Has(ItemNames.you_unlock)
mari_rule = Has(ItemNames.mari_unlock)
hanamaru_rule = Has(ItemNames.hanamaru_unlock)
ruby_rule = Has(ItemNames.ruby_unlock)

upgraded_chika_rule = Has(ItemNames.chika_upgrade) & chika_rule
upgraded_riko_rule = Has(ItemNames.riko_upgrade) & riko_rule
upgraded_kanan_rule = Has(ItemNames.kanan_upgrade) & kanan_rule
upgraded_dia_rule = Has(ItemNames.dia_upgrade) & dia_rule
upgraded_you_rule = Has(ItemNames.you_upgrade) & you_rule
upgraded_mari_rule = Has(ItemNames.mari_upgrade) & mari_rule
upgraded_hanamaru_rule = Has(ItemNames.hanamaru_upgrade) & hanamaru_rule
upgraded_ruby_rule = Has(ItemNames.ruby_upgrade) & ruby_rule

chika_block_rule = chika_rule | upgraded_ruby_rule
ignore_projectile_rule = Filtered((ruby_rule | upgraded_you_rule | mari_rule | upgraded_riko_rule |
                                   HasAny(ItemNames.mistilteinn, ItemNames.carnwennan, ItemNames.tres_perfora,
                                          ItemNames.spread_toss)),
                                   options=easy_mode_filter, filtered_resolution=True)
you_skip_rule = Filtered(you_rule, options=you_enabled_filter, filtered_resolution=False)
damage_boost_rule = Filtered(False_(), options=easy_mode_filter, filtered_resolution=True)

whip_weapon_rule = HasAny(ItemNames.threaded_blade, ItemNames.shamrock, ItemNames.demon_slayer, ItemNames.claiomh_solais)
boss_token_rule = Has(ItemNames.boss_token, 8)

macros: dict[str,Rule.Resolved] = {}

@dataclasses.dataclass()
class Macro(WrapperRule[TWorld], game=GAME_NAME):
    name: str
    description: str = ""

    @override
    def _instantiate(self, world: TWorld) -> Rule.Resolved:
        resolved = self.Resolved(
            self.child.resolve(world),
            self.name,
            self.description,
            player=world.player,
            caching_enabled=getattr(world, "rule_caching_enabled", False),
        )
        if self.name not in macros:
            macros[self.name] = resolved
        return resolved

    @override
    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data["args"] = {
            "name": self.name,
            "description": self.description,
        }
        return data

    @override
    @classmethod
    def from_dict(cls, data: Mapping[str, Any], world_cls: "type[World]") -> Self:
        child = data.get("child")
        if child is None:
            raise ValueError("Child rule cannot be None")
        options = OptionFilter.multiple_from_dict(data.get("options", ()))
        return cls(
            child=world_cls.rule_from_dict(child),
            name=data["name"],
            description=data.get("description", ""),
            options=options,
        )

    @override
    def __str__(self) -> str:
        return f"{self.__class__.__name__}[{self.child}]"

    class Resolved(WrapperRule.Resolved):
        name: str
        description: str = ""

        @override
        def explain_json(self, state: CollectionState | None = None) -> list[JSONMessagePart]:
            if state is None:
                return [{"type": "text", "text": str(self)}]
            return [{"type": "color", "color": "green" if self(state) else "salmon", "text": str(self)}]

        @override
        def explain_str(self, state: CollectionState | None = None) -> str:
            suffix = ""
            if state is not None:
                suffix = " ✓" if self(state) else " ✕"
            return f"{self.name}{suffix}"

        @override
        def __str__(self) -> str:
            return self.name

region_group_rules: dict[str, Macro] = {}
for region in region_groups:
    region_group_rules[region] = Macro(Or(*[CanReachRegion(region) for region in region_groups[region]]),
                                f"Can Reach Group '{region}'")

def set_rules(world: World) -> None:
    set_chest_rules(world)
    world.set_rule(world.get_location(LocationNames.grotto_boss_defeated), sea_charm_rule)
    world.set_rule(world.get_location(LocationNames.sunken_volcano_boss_defeated),
                   Filtered(soarshoes_rule & accessory_slot_rule, options=easy_mode_filter, filtered_resolution=True))
    world.set_rule(world.get_location(LocationNames.shipwreck_boss_defeated), ignore_projectile_rule)
    world.set_rule(world.get_location(LocationNames.infernal_altar_boss_defeated),
                   riko_rule & kanan_rule & hanamaru_rule & gloves_rule & soarshoes_rule &
                   Filtered(accessory_slot_rule, options=easy_mode_filter, filtered_resolution=True))
    world.set_rule(world.get_location(LocationNames.chika_rescue),
                   CanReachLocation(LocationNames.sunken_temple_boss_defeated))
    world.set_rule(world.get_location(LocationNames.kanan_rescue),
                   CanReachLocation(LocationNames.ruins_boss_defeated_3))
    world.set_rule(world.get_location(LocationNames.dia_rescue),
                   CanReachLocation(LocationNames.grotto_boss_defeated))
    world.set_rule(world.get_location(LocationNames.ruby_rescue),
                   CanReachLocation(LocationNames.coral_hill_boss_defeated))
    world.set_rule(world.get_location(LocationNames.you_rescue),
                   CanReachLocation(LocationNames.sea_of_trees_boss_defeated))
    world.set_rule(world.get_location(LocationNames.mari_rescue),
                   CanReachLocation(LocationNames.crystalline_grotto_boss_defeated))
    world.set_rule(world.get_location(LocationNames.riko_rescue),
                   CanReachLocation(LocationNames.sunken_volcano_boss_defeated))
    world.set_rule(world.get_location(LocationNames.hanamaru_rescue),
                   CanReachLocation(LocationNames.shipwreck_boss_defeated))
    world.set_rule(world.get_location(LocationNames.chika_upgrade_quest), Has(ItemNames.chika_upgrade))
    world.set_rule(world.get_location(LocationNames.kanan_upgrade_quest), Has(ItemNames.kanan_upgrade))
    world.set_rule(world.get_location(LocationNames.dia_upgrade_quest), Has(ItemNames.dia_upgrade))
    world.set_rule(world.get_location(LocationNames.ruby_upgrade_quest), Has(ItemNames.ruby_upgrade))
    world.set_rule(world.get_location(LocationNames.you_upgrade_quest), Has(ItemNames.you_upgrade))
    world.set_rule(world.get_location(LocationNames.mari_upgrade_quest), Has(ItemNames.mari_upgrade))
    world.set_rule(world.get_location(LocationNames.riko_upgrade_quest), Has(ItemNames.riko_upgrade))
    world.set_rule(world.get_location(LocationNames.hanamaru_upgrade_quest), Has(ItemNames.hanamaru_upgrade))

    re_gen_passthrough = getattr(world.multiworld, "re_gen_passthrough", {})
    if re_gen_passthrough and world.game in re_gen_passthrough:
        if world.options.infernal_altar_access.value == InfernalAltarAccess.option_bosses:
            world.set_completion_rule(
                CanReachLocation(LocationNames.sunken_temple_boss_defeated) &
                CanReachLocation(LocationNames.ruins_boss_defeated_3) &
                CanReachLocation(LocationNames.grotto_boss_defeated) &
                CanReachLocation(LocationNames.coral_hill_boss_defeated) &
                CanReachLocation(LocationNames.shipwreck_boss_defeated) &
                CanReachLocation(LocationNames.sunken_volcano_boss_defeated) &
                CanReachLocation(LocationNames.crystalline_grotto_boss_defeated) &
                CanReachLocation(LocationNames.sea_of_trees_boss_defeated) &
                (riko_rule & kanan_rule & hanamaru_rule & gloves_rule & soarshoes_rule &
                 Filtered(accessory_slot_rule, options=easy_mode_filter, filtered_resolution=True)))
        else:
            world.set_completion_rule(CanReachRegion(LocationNames.aqours_memoria_region))
    else:
        world.set_completion_rule(Has(ItemNames.victory))
    pass

def set_chest_rules(world: World) -> None:
    # Sunken Temple
    world.set_rule(world.get_location(LocationNames.fishy_archery_chest), gloves_rule | soarshoes_rule)
    world.set_rule(world.get_location(LocationNames.katys_mask_room_chest),
                   chika_rule & (you_skip_rule | (soarshoes_rule & chika_block_rule)))
    world.set_rule(world.get_location(LocationNames.chika_testing_grounds_chest), you_rule)

    # Grotto
    world.set_rule(world.get_location(LocationNames.first_lake_room_chest), sea_charm_rule)
    world.set_rule(world.get_location(LocationNames.spellbook_room_chest), riko_rule)
    world.set_rule(world.get_location(LocationNames.long_waterfall_room_chest), sea_charm_rule)
    world.set_rule(world.get_location(LocationNames.isolated_climb_room_chest), (soarshoes_rule | gloves_rule))
    world.set_rule(world.get_location(LocationNames.small_cave_climb_room_chest), (soarshoes_rule | gloves_rule))

    # Ruins
    world.set_rule(world.get_location(LocationNames.laptop_room_chest), hanamaru_rule & (you_rule | hanamaru_rule))
    world.set_rule(world.get_location(LocationNames.hall_of_shame_chest), (soarshoes_rule | gloves_rule) & you_rule)

    # Sunken Volcano
    world.set_rule(world.get_location(LocationNames.sunken_volcano_next_to_first_save_room_chest), gloves_rule)
    world.set_rule(world.get_location(LocationNames.soarshoes_obligatory_issue_room_chest), soarshoes_rule)
    world.set_rule(world.get_location(LocationNames.tonosamas_parts_room_chest),
                   (whip_weapon_rule | dia_rule | upgraded_hanamaru_rule | mari_rule) & kanan_rule)

    # Shipwreck
    world.set_rule(world.get_location(LocationNames.final_guard_room_chest), you_rule)
    world.set_rule(world.get_location(LocationNames.gloves_of_might_room_chest), chika_rule | you_skip_rule)
    world.set_rule(world.get_location(LocationNames.postal_guild_bag_room_chest), you_rule)

    # Coral Hill
    world.set_rule(world.get_location(LocationNames.lost_monstie_room_chest), mari_rule & upgraded_ruby_rule)

    # Crystalline Grotto
    world.set_rule(world.get_location(LocationNames.isolated_chest_room_chest),
                   Filtered((you_rule | soarshoes_rule), options=easy_mode_filter, filtered_resolution=True))
    world.set_rule(world.get_location(LocationNames.looong_slide_room_chest), you_rule & ruby_rule)
    world.set_rule(world.get_location(LocationNames.mari_issue_room_chest), mari_rule)

    # Sea of Trees
    world.set_rule(world.get_location(LocationNames.giant_poison_enemy_crab_room_chest),
                   hanamaru_rule | (you_rule & (soarshoes_rule | gloves_rule)))
    world.set_rule(world.get_location(LocationNames.scarlet_delta_suit_room_chest), dia_rule & riko_rule)
    world.set_rule(world.get_location(LocationNames.golden_snail_room_chest),
                   ignore_projectile_rule)
    world.set_rule(world.get_location(LocationNames.you_testing_grounds_chest), you_rule)

    # Infernal Altar
    world.set_rule(world.get_location(LocationNames.purple_goo_room_chest), you_rule & (soarshoes_rule | gloves_rule))
    world.set_rule(world.get_location(LocationNames.dark_room_chest), you_rule & (soarshoes_rule | gloves_rule))
