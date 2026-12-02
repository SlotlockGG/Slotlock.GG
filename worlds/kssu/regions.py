from BaseClasses import Entrance, Region, LocationProgressType
from typing import TYPE_CHECKING
from .locations import *
from .names import item_names, location_names

if TYPE_CHECKING:
    from . import KSSUWorld
    
class KSSURegion(Region):
    game = "Kirby Super Star Ultra"

def create_region(name, world: "KSSUWorld") -> KSSURegion:
    return KSSURegion(name, world.player, world.multiworld)

def add_locations(world: "KSSUWorld", region: KSSURegion, locations: dict[str, LocationData]) -> None:
    filter_list = [""]
    
    # Foodsanity Locations
    if world.options.foodsanity:
        filter_list.append("maxim")
        filter_list.append("one_up")
        filter_list.append("candy")
        filter_list.append("tomato")

    # Essencesanity Locations
    if world.options.essences:
        filter_list.append("essence")

    filtered = {location: data.code 
                for location, data in locations.items() 
                if data.tag in filter_list}
    if filtered:
        region.add_locations(filtered, KSSULocation)


def create_trivial_regions(world: "KSSUWorld", menu: KSSURegion, included_maingames: set[str]) -> None:
    if "Gourmet Race" in included_maingames:
        gourmet_race = create_region("Gourmet Race", world)
        add_locations(world, gourmet_race, gourmet_race_locations)
        menu.connect(gourmet_race, None, lambda state: state.has(item_names.gourmet_race, world.player))
        world.get_location(location_names.gr_complete).place_locked_item(
            world.create_item(item_names.gourmet_race_complete))
        world.multiworld.regions.append(gourmet_race)

    if "The Arena" in included_maingames:
        arena = create_region("The Arena", world)
        add_locations(world, arena, the_arena_locations)
        
        menu.connect(arena, None, lambda state: state.has(item_names.the_arena, world.player))
        world.get_location(location_names.the_arena_complete).place_locked_item(
            world.create_item(item_names.the_arena_complete))
        world.multiworld.regions.append(arena)

    if "The True Arena" in included_maingames:
        true_arena = create_region("The True Arena", world)
        add_locations(world, true_arena, the_true_arena_locations)
        menu.connect(true_arena, None, lambda state: state.has(item_names.the_true_arena, world.player))
        world.get_location(location_names.the_true_arena_complete).place_locked_item(
            world.create_item(item_names.the_true_arena_complete))
        world.multiworld.regions.append(true_arena)
        
    if "Helper to Hero" in included_maingames:
        helper_to_hero = create_region("Helper to Hero", world)
        add_locations(world, helper_to_hero, helper_to_hero_locations)
        menu.connect(helper_to_hero, None, lambda state: state.has(item_names.helper_to_hero, world.player))
        world.get_location(location_names.helper_to_hero_complete).place_locked_item(
            world.create_item(item_names.helper_to_hero_complete))
        world.multiworld.regions.append(helper_to_hero)
        
    if world.options.include_subgames.value:
        if world.options.megaton_punch_difficulties:
            megaton = megaton_extra_locations 
        else: 
            megaton = megaton_locations

        if world.options.samurai_kirby_difficulties:
            samurai = samurai_extra_locations 
        else: 
            samurai = samurai_locations
                   
        subgames = (
            ("Megaton Punch", megaton, item_names.megaton_punch),
            ("Samurai Kirby", samurai, item_names.samurai_kirby),
            ("Kirby Card Swipe", card_swipe_locations, item_names.kirby_card_swipe),
            ("Kirby on the Draw", kotd_locations, item_names.kirby_on_the_draw),
            ("Snack Tracks", snack_track_locations, item_names.snack_tracks),
        )
            
        for name, locations, items in subgames:
            region = create_region(name, world)
            add_locations(world, region, locations)
            menu.connect(region, None, lambda state, required=items: state.has(required, world.player))
            world.multiworld.regions.append(region)


def create_spring_breeze(world: "KSSUWorld", menu: KSSURegion) -> None:
    spring_breeze = create_region("Spring Breeze", world)
    green_greens = create_region("Green Greens", world)
    float_islands = create_region("Float Islands", world)
    bubbly_clouds = create_region("Bubbly Clouds", world)
    mt_dedede = create_region("Mt. Dedede", world)

    for region, connection, locations in zip((green_greens, float_islands, bubbly_clouds, mt_dedede),
                                             (float_islands, bubbly_clouds, mt_dedede, None),
                                             (green_greens_locations, float_islands_locations, bubbly_clouds_locations,
                                              mt_dedede_locations)
                                             ):
        if connection:
            region.connect(connection)
        add_locations(world, region, locations)

    menu.connect(spring_breeze, None, lambda state: state.has(item_names.spring_breeze, world.player))
    spring_breeze.connect(green_greens)
    world.get_location(location_names.sb_complete).place_locked_item(
        world.create_item(item_names.spring_breeze_complete))
    world.multiworld.regions.extend([spring_breeze, green_greens, float_islands, bubbly_clouds, mt_dedede])


def create_dyna_blade(world: "KSSUWorld", menu: KSSURegion) -> None:
    dyna_blade = create_region("Dyna Blade", world)
    peanut_plains = create_region("Peanut Plains", world)
    mallow_castle = create_region("Mallow Castle", world)
    cocoa_cave = create_region("Cocoa Cave", world)
    candy_mountain = create_region("Candy Mountain", world)
    dyna_blade_nest = create_region("Dyna Blade's Nest", world)
    
    region: KSSURegion
    connection: KSSURegion
    locations: dict[str, LocationData]

    for i, (region, connection, locations) in enumerate(
                                        zip((peanut_plains, mallow_castle, cocoa_cave, candy_mountain, dyna_blade_nest),
                                             (mallow_castle, cocoa_cave, candy_mountain, dyna_blade_nest, None),
                                             (peanut_plains_locations, mallow_castle_locations, cocoa_cave_locations,
                                              candy_mountain_locations, dyna_blade_nest_locations)
                                             )):
        if connection:
            access_rule = lambda state, x=i + 1: state.has(item_names.progressive_dyna_blade, world.player, x)
            region.connect(connection, rule=access_rule)
        add_locations(world, region, locations)

    menu.connect(dyna_blade, None, lambda state: state.has(item_names.dyna_blade, world.player))
    dyna_blade.connect(peanut_plains)
    world.get_location(location_names.db_complete).place_locked_item(world.create_item(item_names.dyna_blade_complete))
    world.multiworld.regions.extend([dyna_blade, peanut_plains, mallow_castle, cocoa_cave,
                                     candy_mountain, dyna_blade_nest])

    extra1 = create_region("Dyna Blade Bonus 1", world)
    extra2 = create_region("Dyna Blade Bonus 2", world)
    for locations, region, parent in zip((bonus_1_locations, bonus_2_locations), (extra1, extra2),
                                         (mallow_castle, candy_mountain)):
        add_locations(world, region, locations)
        parent.connect(region)
        world.multiworld.regions.append(region)


def create_great_cave_offensive(world: "KSSUWorld", menu: KSSURegion) -> None:
    tgco = create_region("The Great Cave Offensive", world)
    subtree = create_region("Sub-Tree", world)
    crystal = create_region("Crystal", world)
    old_tower = create_region("Old Tower", world)
    garden = create_region("Garden", world)

    for region, connection, locations in zip((subtree, crystal, old_tower, garden),
                                             (crystal, old_tower, garden, None),
                                             (subtree_locations, crystal_locations, old_tower_locations,
                                              garden_locations)
                                             ):
        if connection:
            region.connect(connection)
        add_locations(world, region, locations)

    menu.connect(tgco, None, lambda state: state.has(item_names.great_cave_offensive, world.player))
    tgco.connect(subtree)
    world.get_location(location_names.tgco_complete).place_locked_item(
        world.create_item(item_names.great_cave_offensive_complete))
    world.multiworld.regions.extend([tgco, subtree, crystal, old_tower, garden])


def create_revenge_meta_knight(world: "KSSUWorld", menu: KSSURegion) -> None:
    revenge_of_meta_knight = create_region("Revenge of Meta Knight", world)
    chapter_1 = create_region("RoMK - Chapter 1", world)
    chapter_2 = create_region("RoMK - Chapter 2", world)
    chapter_3 = create_region("RoMK - Chapter 3", world)
    chapter_4 = create_region("RoMK - Chapter 4", world)
    chapter_5 = create_region("RoMK - Chapter 5", world)
    chapter_6 = create_region("RoMK - Chapter 6", world)
    chapter_7 = create_region("RoMK - Chapter 7", world)

    for region, connection, locations in zip((chapter_1, chapter_2, chapter_3, chapter_4,
                                              chapter_5, chapter_6, chapter_7),
                                             (chapter_2, chapter_3, chapter_4, chapter_5,
                                              chapter_6, chapter_7, None),
                                             (romk_chapter_1_locations, romk_chapter_2_locations,
                                              romk_chapter_3_locations, romk_chapter_4_locations,
                                              romk_chapter_5_locations, romk_chapter_6_locations,
                                              romk_chapter_7_locations)
                                             ):
        if connection:
            region.connect(connection)
        add_locations(world, region, locations)

    menu.connect(revenge_of_meta_knight, None, lambda state: state.has(item_names.revenge_of_meta_knight, world.player))
    revenge_of_meta_knight.connect(chapter_1)
    world.get_location(location_names.romk_complete).place_locked_item(
        world.create_item(item_names.revenge_of_meta_knight_complete))

    world.multiworld.regions.extend([revenge_of_meta_knight, chapter_1, chapter_2, chapter_3, chapter_4, chapter_5,
                                     chapter_6, chapter_7])


def create_milky_way_wishes(world: "KSSUWorld", menu: KSSURegion) -> None:
    milky_way_wishes = create_region("Milky Way Wishes", world)
    floria = create_region("Floria", world)
    aquarius = create_region("Aquarius", world)
    skyhigh = create_region("Skyhigh", world)
    hotbeat = create_region("Hotbeat", world)
    cavius = create_region("Cavius", world)
    mekkai = create_region("Mekkai", world)
    halfmoon = create_region("Halfmoon", world)
    copy_planet = create_region("???", world)

    for region, locations, item in zip((floria, aquarius, skyhigh, hotbeat, cavius, mekkai, halfmoon, copy_planet),
                                       (floria_locations, aquarius_locations, skyhigh_locations, hotbeat_locations,
                                        cavius_locations, mekkai_locations, halfmoon_locations, copy_planet_locations),
                                       (item_names.floria, item_names.aquarius, item_names.skyhigh, item_names.hotbeat,
                                        item_names.cavius, item_names.mekkai, item_names.halfmoon,
                                        item_names.copy_planet)
                                 ):
        add_locations(world, region, locations)
        milky_way_wishes.connect(region, None, lambda state, required=item: state.has(required, world.player))

    add_locations(world, milky_way_wishes, space_locations)
    menu.connect(milky_way_wishes, None, lambda state: state.has(item_names.milky_way_wishes, world.player))

    world.get_location(location_names.mww_complete).place_locked_item(
        world.create_item(item_names.milky_way_wishes_complete))

    world.multiworld.regions.extend([milky_way_wishes, floria, aquarius, skyhigh, hotbeat, cavius,
                                     mekkai, halfmoon, copy_planet])

def create_revenge_of_the_king(world: "KSSUWorld", menu: KSSURegion) -> None:
    revenge_of_the_king = create_region("Revenge of the King", world)
    purple_plants = create_region("Purple Plants", world)
    illusion_islands = create_region("Illusion Islands", world)
    crash_clouds = create_region("Crash Clouds", world)
    mt_dedede_sky = create_region("Mt. Dedede Sky", world)
    the_revenge = create_region("The Revenge", world)

    for region, connection, locations in zip((purple_plants, crash_clouds, illusion_islands, mt_dedede_sky, the_revenge),
                                             (crash_clouds, illusion_islands, mt_dedede_sky, the_revenge, None),
                                             (purple_plants_locations, crash_clouds_locations, illusion_islands_locations,
                                              mt_dedede_sky_locations, the_revenge_locations)
                                             ):
        if connection:
            region.connect(connection)
        add_locations(world, region, locations)

    menu.connect(revenge_of_the_king, None, lambda state: state.has(item_names.revenge_of_the_king, world.player))
    revenge_of_the_king.connect(purple_plants)
    world.get_location(location_names.rotk_complete).place_locked_item(
        world.create_item(item_names.revenge_of_the_king_complete))
    world.multiworld.regions.extend([revenge_of_the_king, purple_plants, crash_clouds, illusion_islands, mt_dedede_sky, the_revenge])

def create_meta_knightmare_ultra(world: "KSSUWorld", menu: KSSURegion) -> None:
    meta_knightmare_ultra = create_region("Meta Knightmare Ultra", world)
    mku_level_1 = create_region("Level 1", world)
    mku_level_2 = create_region("Level 2", world)
    mku_level_3 = create_region("Level 3", world)
    mku_level_4 = create_region("Level 4", world)
    mku_level_5 = create_region("Level 5", world)

    region: KSSURegion
    connection: KSSURegion
    locations: dict[str, LocationData]
    
    for i, (region, connection, locations) in enumerate(
                                        zip((mku_level_1, mku_level_2, mku_level_3, mku_level_4, mku_level_5),
                                             (mku_level_2, mku_level_3, mku_level_4, mku_level_5, None),
                                             (mku_level_1_locations, mku_level_2_locations, mku_level_3_locations,
                                              mku_level_4_locations, mku_level_5_locations)
                                             )):
        
        if connection:
            access_rule = lambda state, x=i + 1: state.has(item_names.progressive_mku, world.player, x)
            region.connect(connection, rule=access_rule)
        add_locations(world, region, locations)

    menu.connect(meta_knightmare_ultra, None, lambda state: state.has(item_names.meta_knightmare_ultra, world.player))
    meta_knightmare_ultra.connect(mku_level_1)
    world.get_location(location_names.mku_complete).place_locked_item(
        world.create_item(item_names.meta_knightmare_ultra_complete))
    world.multiworld.regions.extend([meta_knightmare_ultra, mku_level_1, mku_level_2, mku_level_3, mku_level_4, mku_level_5])

def create_regions(world: "KSSUWorld") -> None:
    menu = create_region("Menu", world)
    world.multiworld.regions.append(menu)
    included_maingames = set(world.options.included_maingames)
    create_trivial_regions(world, menu, included_maingames)
    if "Spring Breeze" in included_maingames:
        create_spring_breeze(world, menu)
    if "Dyna Blade" in included_maingames:
        create_dyna_blade(world, menu)
    if "The Great Cave Offensive" in included_maingames:
        create_great_cave_offensive(world, menu)
    if "Revenge of Meta Knight" in included_maingames:
        create_revenge_meta_knight(world, menu)
    if "Milky Way Wishes" in included_maingames:
        create_milky_way_wishes(world, menu)
    if "Revenge of The King" in included_maingames:
        create_revenge_of_the_king(world, menu)
    if "Meta Knightmare Ultra" in included_maingames:
        create_meta_knightmare_ultra(world, menu)
