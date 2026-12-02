import typing
from typing import Dict, TYPE_CHECKING
from .items import main_game_completion
from .names import location_names, item_names
from .options import Goal

from rule_builder.rules import HasAll, HasAny, Has, HasFromList, HasAnyCount, HasGroupUnique

if TYPE_CHECKING:
    from . import KSSUWorld

# Abilities that can hit switches (and food if enabled)
def dyna_blade_rules(world: "KSSUWorld") -> None:
    set_rule = world.set_rule
    set_rule(world.get_location(location_names.db_switch_1),
            HasAny(item_names.mirror, item_names.parasol, item_names.beam) |
                           (Has(item_names.plasma)
                            & HasAnyCount({item_names.dyna_blade_ex1: 1, 
                                          item_names.progressive_dyna_blade: 2})))

    set_rule(world.get_entrance("Mallow Castle -> Dyna Blade Bonus 1"),
             Has(item_names.dyna_blade_ex1))
    set_rule(world.get_entrance("Candy Mountain -> Dyna Blade Bonus 2"),
             Has(item_names.dyna_blade_ex2))

# Abilities that can access treasure, food, essences, etc.
def the_great_cave_rules(world: "KSSUWorld") -> None:
    set_rule = world.set_rule
    if hasattr(world.multiworld, "re_gen_passthrough"):
        re_gen_passthrough: dict[str, typing.Any] = getattr(world.multiworld, "re_gen_passthrough")
        if "Kirby Super Star Ultra" in re_gen_passthrough:
            world.treasure_value = re_gen_passthrough["Kirby Super Star Ultra"]["treasure_value"]

    # Entrances (Key)
    if world.options.the_great_cave_offensive_areas == "key":
        set_rule(world.get_entrance("Sub-Tree -> Crystal"),
                 Has(item_names.cave_key, 1))
        set_rule(world.get_entrance("Crystal -> Old Tower"),
                 Has(item_names.cave_key, 2))
        set_rule(world.get_entrance("Old Tower -> Garden"),
                 Has(item_names.cave_key, 3))
        set_rule(world.get_location(location_names.tgco_complete),
                 Has(item_names.cave_key, 4))
        set_rule(world.get_location(location_names.tgco_cleared),
                 Has(item_names.cave_key, 4))
    else:
    # Entrances (Gold)
        if world.treasure_value:
            set_rule(world.get_entrance("Sub-Tree -> Crystal"), Has("Gold", world.treasure_value[0]))
            set_rule(world.get_entrance("Crystal -> Old Tower"), Has("Gold",world.treasure_value[1]))
            set_rule(world.get_entrance("Old Tower -> Garden"), Has("Gold", world.treasure_value[2]))
            set_rule(world.get_location(location_names.tgco_complete), Has("Gold", world.treasure_value[3]))
            set_rule(world.get_location(location_names.tgco_cleared), Has("Gold", world.treasure_value[3]))
    # Treasures
    set_rule(world.get_location(location_names.tgco_treasure_4),
             HasAny(item_names.wing, item_names.plasma))
    set_rule(world.get_location(location_names.tgco_treasure_7),
             HasAny(item_names.beam, item_names.wing, item_names.plasma, item_names.fighter))
    set_rule(world.get_location(location_names.tgco_treasure_13),
             HasAny(item_names.cutter, item_names.sword, item_names.wing))
    set_rule(world.get_location(location_names.tgco_treasure_18),
             HasAny(item_names.crash, item_names.yoyo,
                                          item_names.bomb, item_names.beam))
    set_rule(world.get_location(location_names.tgco_treasure_19),
             HasAny(item_names.crash, item_names.yoyo,
                                          item_names.bomb, item_names.beam))
    set_rule(world.get_location(location_names.tgco_treasure_20),
             HasAny(item_names.crash, item_names.yoyo,
                                          item_names.bomb, item_names.beam))
    set_rule(world.get_location(location_names.tgco_treasure_21),
             HasAny(item_names.crash, item_names.yoyo,
                                          item_names.bomb, item_names.beam))
    set_rule(world.get_location(location_names.tgco_treasure_22),
             HasAny(item_names.crash, item_names.yoyo,
                                          item_names.bomb, item_names.beam))
    set_rule(world.get_location(location_names.tgco_treasure_28),
             HasAny(item_names.crash, item_names.yoyo,
                                          item_names.bomb, item_names.beam))
    set_rule(world.get_location(location_names.tgco_treasure_31),
             HasAny(item_names.hammer, item_names.stone))
    set_rule(world.get_location(location_names.tgco_treasure_32),
             HasAny(item_names.hammer, item_names.stone)
                           & Has(item_names.fire))
    set_rule(world.get_location(location_names.tgco_treasure_33),
             HasAny(item_names.hammer, item_names.stone))
    set_rule(world.get_location(location_names.tgco_treasure_34),
             HasAny(item_names.cutter, item_names.beam, item_names.hammer,
                                          item_names.bomb, item_names.jet, item_names.wing, item_names.stone,
                                          item_names.plasma, item_names.parasol))
    set_rule(world.get_location(location_names.tgco_treasure_36),
             HasAny(item_names.beam, item_names.yoyo, item_names.plasma))
    set_rule(world.get_location(location_names.tgco_treasure_37),
             HasAny(item_names.parasol, item_names.yoyo, item_names.beam, item_names.plasma,
                                          item_names.hammer, item_names.stone, item_names.bomb))
    set_rule(world.get_location(location_names.tgco_treasure_42),
             Has(item_names.stone))
    set_rule(world.get_location(location_names.tgco_treasure_43),
             Has(item_names.plasma) |
             (HasAny(item_names.ninja, item_names.sword, item_names.wing)
              & Has(item_names.stone)))
    set_rule(world.get_location(location_names.tgco_treasure_45),
             HasAny(item_names.jet, item_names.fire))
    set_rule(world.get_location(location_names.tgco_treasure_47),
             # Abilities that can fight wind
             HasAny(item_names.wing, item_names.jet, item_names.ninja))
    set_rule(world.get_location(location_names.tgco_treasure_49),
             Has(item_names.jet))
    set_rule(world.get_location(location_names.tgco_treasure_52),
             HasAny(item_names.parasol, item_names.wing, item_names.plasma))
    set_rule(world.get_location(location_names.tgco_treasure_53),
             Has(item_names.wheel))
    set_rule(world.get_location(location_names.tgco_treasure_58),
             HasAny(item_names.beam, item_names.crash))
    set_rule(world.get_location(location_names.tgco_treasure_59),
             HasAny(item_names.ninja, item_names.sword, item_names.wing, item_names.cutter))

# Abilities that can access cannon, food and essences
def revenge_of_metaknight_rules(world: "KSSUWorld") -> None:
    set_rule = world.set_rule
    set_rule(world.get_location(location_names.romk_chapter_3),
             Has(item_names.fire))
    set_rule(world.get_entrance("RoMK - Chapter 3 -> RoMK - Chapter 4"),
             Has(item_names.fire))
    set_rule(world.get_entrance("RoMK - Chapter 4 -> RoMK - Chapter 5"),
             HasAny(item_names.beam, item_names.yoyo, item_names.jet, item_names.cutter))
    set_rule(world.get_location(location_names.romk_chapter_6),
             HasAny(item_names.wing, item_names.suplex))
    set_rule(world.get_entrance("RoMK - Chapter 6 -> RoMK - Chapter 7"),
             HasAny(item_names.wing, item_names.suplex))

# Abilities that can access essences and food
def milky_way_wishes_rules(world: "KSSUWorld") -> None:
    set_rule = world.set_rule
    if world.options.milky_way_wishes_mode == "local":
        set_rule(world.get_location(location_names.mww_complete),
                 HasAll(item_names.floria, item_names.aquarius,
                                              item_names.skyhigh, item_names.hotbeat,
                                              item_names.cavius, item_names.mekkai,
                                              item_names.halfmoon))
        set_rule(world.get_location(location_names.mww_cleared),
                 HasAll(item_names.floria, item_names.aquarius,
                                              item_names.skyhigh, item_names.hotbeat,
                                              item_names.cavius, item_names.mekkai,
                                              item_names.halfmoon))
    else:
        set_rule(world.get_location(location_names.mww_complete),
                 Has(item_names.rainbow_star, 7))
        set_rule(world.get_location(location_names.mww_cleared),
                 Has(item_names.rainbow_star, 7))
        
    set_rule(world.get_location(location_names.mww_sword),
             HasAny(item_names.beam, item_names.bomb, item_names.cutter, item_names.fire,
                                          item_names.hammer, item_names.jet, item_names.mirror, item_names.parasol,
                                          item_names.plasma, item_names.stone, item_names.wing, item_names.yoyo))

    set_rule(world.get_location(location_names.mww_wheel),
             HasAny(item_names.fire, item_names.jet))

    set_rule(world.get_location(location_names.mww_suplex),
             HasAny(item_names.fighter, item_names.yoyo))

    set_rule(world.get_location(location_names.mww_ninja),
             HasAny(item_names.beam, item_names.cutter, item_names.fire, item_names.hammer,
                                          item_names.jet, item_names.mirror, item_names.parasol, item_names.plasma,
                                          item_names.stone, item_names.sword, item_names.wing, item_names.yoyo))

def set_rules(world: "KSSUWorld") -> None:
    # Dyna Blade
    if "Dyna Blade" in world.options.included_maingames:
        dyna_blade_rules(world)
    
    # Great Cave Offensive
    if "The Great Cave Offensive" in world.options.included_maingames:
        the_great_cave_rules(world)
        
    # Revenge of Meta Knight
    if "Revenge of Meta Knight" in world.options.included_maingames:
        revenge_of_metaknight_rules(world)
        
    # Milky Way Wishes
    if "Milky Way Wishes" in world.options.included_maingames:
        milky_way_wishes_rules(world)
    
    # The Arena 
    if "The Arena" in world.options.included_maingames:
        set_rule = world.set_rule
        for i in range(4, 10):
            set_rule(world.get_location(f"The Arena - {i} Straight Wins"),
                        HasGroupUnique("Copy Ability", 1))
        for i in range(10, 21):
            set_rule(world.get_location(f"The Arena - {i} Straight Wins"),
                        HasGroupUnique("Copy Ability", 5))

    # Helper to Hero

    # The True Arena
    if "The True Arena" in world.options.included_maingames:
        set_rule = world.set_rule
        for i in range(4, 11):
            set_rule(world.get_location(f"The True Arena - {i} Straight Wins"),
                        HasGroupUnique("Copy Ability", 5))

            
    # Goaling    
    main_game_complete = list(main_game_completion.keys())
    main_game_required = []
    for main_game in main_game_completion.keys():
        if main_game.rsplit(" - ")[0] in world.options.required_maingames:
            main_game_required.append(main_game)
            
    completion_rule = HasAll(*main_game_required)
    if world.options.goal.current_key == "main_game_completion":
        completion_rule = completion_rule & HasFromList(
            *main_game_complete,
            count=world.options.required_maingame_completions.value,
        )

    world.set_completion_rule(completion_rule)
    
