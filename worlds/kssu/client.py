'''
Hello! If you're going through the client with the intent to learn how to make your own NDS APWorld:
Do not.

This is a very ugly fusion of BlastSlimey's Sonic Rush and Silvris's Kirby Super Star APWorlds.
As such, almost none of this code is the "best way" of going about things.
I would highly recommend checking out APQuest for documentation, 
and Pokemon Mystery Dungeon: Explorers of Sky for DS (Bizhawk) for specific functionality.

However, comments were left in the off-chance anyone is still interested in the code.
(And also to keep my sanity)
'''
import time
import asyncio

from NetUtils import ClientStatus, NetworkItem
from typing import TYPE_CHECKING, Set, Dict, List
from .items import (treasures, BASE_ID, main_games,
                    sub_games, copy_abilities, planets,
                    maingame_complete_table)
from .locations import MWW_ABILITY_OFFSETS


import worlds._bizhawk as bizhawk
from worlds._bizhawk.client import BizHawkClient
from MultiServer import mark_raw

if TYPE_CHECKING:
    from worlds._bizhawk.context import BizHawkClientContext, BizHawkClientCommandProcessor

# Custom Commands
@mark_raw
# Show which games are currently unlocked
def cmd_games(self: "BizHawkClientCommandProcessor") -> None:
    from CommonClient import logger
    handler = self.ctx.client_handler
    assert isinstance(handler, KSSUClient)

    games_set = set(main_games) | set(sub_games)
    unlocked = sorted({
        x for network_item in self.ctx.items_received
        if (x := self.ctx.item_names.lookup_in_game(network_item.item)) in games_set
    })

    if not unlocked:
        logger.info("You have no games. Double-Check your address and make sure you are properly connected.")
        return
    logger.info("Games Unlocked: " + ", ".join(unlocked))
    
# Show which planets are currently unlocked
def cmd_planet(self: "BizHawkClientCommandProcessor") -> None:
    from CommonClient import logger
    handler = self.ctx.client_handler
    assert isinstance(handler, KSSUClient)

    # Check if player even has MWW included.
    if "Milky Way Wishes" not in self.ctx.slot_data["included_maingames"]:
        logger.info("Milky Way Wishes is not included.")
        return
    
    planets_set = set(planets)
    unlocked = sorted({
        x for network_item in self.ctx.items_received
        if (x := self.ctx.item_names.lookup_in_game(network_item.item)) in planets_set
    })

    if not unlocked:
        logger.info("You have no planets. Double-Check your address and make sure you are properly connected.")
        return
    logger.info("Planets Unlocked: " + ", ".join(unlocked))

# Show which abilities are currently unlocked
def cmd_ability(self: "BizHawkClientCommandProcessor") -> None:
    from CommonClient import logger
    handler = self.ctx.client_handler
    assert isinstance(handler, KSSUClient)

    ability_set = set(copy_abilities)
    unlocked = sorted({
        x for network_item in self.ctx.items_received
        if (x := self.ctx.item_names.lookup_in_game(network_item.item)) in ability_set
    })

    if not unlocked:
        logger.info("You have no abilities.")
        return
    logger.info("Abilities Unlocked: " + ", ".join(unlocked))

# Show how many keys / progressive items the player currently has
def cmd_keys(self: "BizHawkClientCommandProcessor") -> None:
    from CommonClient import logger
    handler = self.ctx.client_handler
    assert isinstance(handler, KSSUClient)

    ctx = self.ctx
    included_maingames = ctx.slot_data.get("included_maingames", [])

    def count_keys(item_name: str) -> int:
        total_sum = 0
        for network_item in ctx.items_received:
            if ctx.item_names.lookup_in_game(network_item.item) == item_name:
                total_sum += 1
        return total_sum
    
    if "The Great Cave Offensive" in included_maingames:
        if ctx.slot_data.get("the_great_cave_offensive_areas") == 0:
            x = count_keys("Cave Key")
            logger.info(f"The Great Cave Offensive - Cave Key(s): {x}")
        else:
            # Kind of annoying
            # logger.info("The Great Cave Offensive uses gold thresholds for progression. Try '/sub_area [name]' instead.")
            pass
    if "Dyna Blade" in included_maingames:
        x = count_keys("Dyna Blade - Progressive Stage")
        logger.info(f"Dyna Blade - Progressive Stage(s): {x}")
    if ("Milky Way Wishes" in included_maingames and ctx.slot_data.get("milky_way_wishes_mode") == 1):
        x = count_keys("Rainbow Star")
        logger.info(f"Rainbow Star(s): {x}")
    if "Meta Knightmare Ultra" in included_maingames:
        x = count_keys("Meta Knightmare Ultra - Progressive Level")
        logger.info(f"Meta Knightmare Ultra - Progressive Level(s): {x}")

    games =  {"Dyna Blade", "The Great Cave Offensive", "Milky Way Wishes", "Meta Knightmare Ultra"}
    if not any(x in included_maingames for x in games):
        logger.info("You have no games that require a key nor progressive stages.")

# Check Gold Threshold for TGCO for specific area
def cmd_sub_area(self: "BizHawkClientCommandProcessor", area: str | None = None) -> None:
    from CommonClient import logger
    handler = self.ctx.client_handler
    assert isinstance(handler, KSSUClient)

    if "The Great Cave Offensive" not in self.ctx.slot_data["included_maingames"]:
        logger.info("The Great Cave Offensive is not included.")
        return

    if self.ctx.slot_data.get("the_great_cave_offensive_areas") != 1:
        logger.info("The Great Cave Offensive uses Cave Keys for progression. Try '/keys' instead.")
        return

    valid_areas = ("Crystal", "Old Tower", "Garden")
    if area is None:
        logger.info(f"Usage: /sub_area area\narea: {', '.join(valid_areas)}")
        return

    match = next((valid for valid in valid_areas if valid.lower() == area.lower()), None)
    if match is None:
        logger.info(f'Unknown area "{area}", should be one of: {", ".join(valid_areas)}')
        return

    required_gold = self.ctx.slot_data["treasure_value"][valid_areas.index(match)]
    logger.info(f"{match} requires {required_gold} gold to obtain access.")

# This is gunna take forever.
# Yeah it did
class KSSUClient(BizHawkClient):
    game = "Kirby Super Star Ultra"
    system = "NDS"
    patch_suffix = ".apkssu"
    local_checked_locations: Set[int]
    ram_mem_domain = "Main RAM"
    goal_complete = False
    received_items_count: int = 0
    datapackage_requested = False
    item_queue: List[NetworkItem] = []
    player_actionable = False
    bad_state = True
    stateAlive = True
    
    cave_keys_collected = 0
    progressive_mku_level = 0
    new_gold = 0
    completed_games = 0
    
    # Game Address Offsets
    ## Current State
    current_game = 0x05B6A5
    current_stage = 0x05B6A6
    current_screen = 0x05B6A7
    true_arena = 0x05C175
    
    games_cleared = 0x05C158
    
    game_state = 0x04095B
    save_loaded = 0x06A860
    kirby_action = 0x0771CD
    omfg = 0x0BAF80
    
    ## Kirby
    kirby_lifes = 0x05B824
    kirby_hp = 0x0771D4
    candy_timer = 0x0BB22C
    
    ## Spring Breeze
    spring_breeze_stages = 0x05BDFC
    
    ## Dyna Blade
    iron_mam_defeated = 0x06C266
    
    ## The Great Cave Offensive
    real_treasure_1 = 0x06E740
    real_treasure_2 = 0x06E744
    tgco_gold = 0x06E748
    tgco_bosses = 0x06E74E
    
    tgco_door_1 = 0x26E800
    tgco_door_2 = 0x26E532
    tgco_door_3 = 0x26DFC0
    tgco_door_4 = 0x272DC8
    
    ## Gourmet
    gourmet_kirby_wins = 0x06D600
    ddd_race_1 = 0x06D664
    ddd_race_2 = 0x06D665
    
    ## RoMK
    romk_chapters = 0x05BE6C
    
    ## Milky Way Wishes
    mww_abilities = 0x071180
    unlock_nova = 0x071190
    
    ## Arena
    arena_wins = 0x06FFA2
    hth_wins = 0x06FD40
    
    # RoTK
    rotk_stages = 0x05BE88
    
    # MKU
    mku_level = 0x05BEF5
    mku_door_1 = 0x250842
    mku_door_2 = 0x2535F2
    mku_door_3 = 0x251742
    mku_door_4 = 0x251572
    
    ## Minigames
    ## Samurai
    samurai_ingame = 0x0A8440
    samurai_difficulty = 0x0A8441
    samurai_wins = 0x0A8448
    
    ## Megaton
    megaton_ingame = 0x0A83C4
    megaton_difficulty = 0x0A83C5
    megaton_wins = 0x0A83D1
    
    ## Kirby Card Swipe
    card_swipe_difficulty = 0x0B7774
    card_swipe_wins = 0x0B784A 
    card_screen = 0x0B7768
    
    ## Kirby on the Draw
    draw_difficulty = 0x0B7894
    draw_pink_score = 0x0B789C
    draw_yellow_score = 0x0B78AC
    draw_red_score = 0x0B78BC
    draw_green_score = 0x0B78CC
    draw_ending = 0x0B78E0
    
    ## Snack Tracks
    snack_difficulty = 0x0B8821
    snack_pink_score = 0x0B8206
    snack_yellow_score = 0x0B840A
    snack_red_score = 0x0B860E
    snack_green_score = 0x0B8812
    snack_timer = 0x0B8828
    
    subgame_winner = 0x048A24
    
    ## Generic
    header_offset = 0x3ffe00

    # AP Address Offsets
    dyna_ap_stage = 0x360000
    dyna_ap_ex_stage = 0x360002
    single_use_recieved = 0x360004
    dyna_completed_stages = 0x360006
    tgco_collected_1 = 0x360008
    tgco_collected_2 = 0x36000C
    mww_collected = 0x360010
    rainbow_stars = 0x360014
    mww_unlocked_planets = 0x360018
    planets_completed = 0x36001A
    call_game_function = 0x36001C
    mww_mode = 0x360020
    games_unlocked = 0x360024
    tgco_received_1 = 0x360028
    tgco_received_2 = 0x36002C
    abilities_recieved = 0x360030
    received_offset = 0x360034
    dyna_switch_activated = 0x360038
    play_sound = 0x360040
    unlock_true_arena = 0x360042
    
    def __init__(self) -> None:
        super().__init__()
        self.local_checked_locations = set()
        self.seed_verify = False
        self.location_name_to_id = None
        self.received_deathlink = False
        self.mww_mode_done = False
     
    # Function checks if the USA version of Kirby Super Star Ultra is being used.
    # A good copy will have "KIRBY USDX E" in the header.
    async def validate_rom(self, ctx: "BizHawkClientContext") -> bool:
        header = await bizhawk.read(
            ctx.bizhawk_ctx, (
                (self.header_offset, 18, self.ram_mem_domain),
            )
        )
        if b'KIRBY USDX E' not in header[0]:
            return False
        # If the header is anything else, the wrong copy is being used.
        if header[0] != b'KIRBY USDX EYKWE01':
            from CommonClient import logger
            logger.warning("Rom appears to be a non-US version of Kirby Super Star Ultra. "
                           "Please dump and use your copy of the US version, as this is currently the only supported version.")
        ctx.game = self.game
        ctx.items_handling = 0b111
        ctx.want_slot_data = True
        ctx.watcher_timeout = 1
        if "games" not in ctx.command_processor.commands:
            ctx.command_processor.commands["games"] = cmd_games
        if "ability" not in ctx.command_processor.commands:
            ctx.command_processor.commands["ability"] = cmd_ability
        if "planets" not in ctx.command_processor.commands:
            ctx.command_processor.commands["planets"] = cmd_planet
        if "keys" not in ctx.command_processor.commands:
            ctx.command_processor.commands["keys"] = cmd_keys
        if "sub_area" not in ctx.command_processor.commands:
            ctx.command_processor.commands["sub_area"] = cmd_sub_area
        return True

    def on_package(self, ctx, cmd, args) -> None:
        if cmd == "DataPackage":
            self.location_name_to_id = args["data"]["games"][self.game]["location_name_to_id"]
        if cmd == "RoomInfo":
            ctx.seed_name = args["seed_name"]
        if cmd == "Bounced":
            if "tags" in args:
                if "DeathLink" in args["tags"] and args["data"]["source"] != ctx.slot_info[ctx.slot].name:
                    self.received_deathlink = True     

    # Sending loaction function
    # Done with name of game and location (Ex. Spring Breeze - Stage 1)     
    ## This will not work for TGCO treasures, so "game" gets overwritten later.
    ## This also will not work when foodsanity is added   
    def get_location(self, game: str, label: str) -> int | None:
        name = f"{game} - {label}"
        return self.location_name_to_id.get(name)
    
    # Function that kills player when deathlink is recieved
    async def deathlink_kill_player(self, ctx):
        await self.in_game(ctx)
        if self.player_actionable:
            # Die.
            await bizhawk.write(
                ctx.bizhawk_ctx,
                [(self.kirby_hp, (0).to_bytes(1, "little"), self.ram_mem_domain)]
            )
            self.stateAlive = False
            # Set death state (to avoid mulitple deaths in a row)
            ctx.last_death_link = time.time()

    async def play_sfx(self, ctx: "BizHawkClientContext", sfx: str) -> None:
        sound: dict[str, int] = {
            "Major": 0x43,
            "Filler": 0x5B,
            "Treasure": 0xC4,
            "Planet": 0x106,
            "Progressive": 0xE7,
            "Ability": 0x81,
            "1-Up": 0x58,
        }
        await self.bizhawk_set_halfword(ctx, self.play_sound, sound.get(sfx, 0))
        await self.bizhawk_set_halfword(ctx, self.call_game_function, 1)
        
    async def freeze_trap(self, ctx: "BizHawkClientContext") -> None:
        await self.bizhawk_set_halfword(ctx, self.call_game_function, 2)
        
    async def eject_trap(self, ctx: "BizHawkClientContext") -> None:
        await self.bizhawk_set_halfword(ctx, self.call_game_function, 3)
        
    # DO NOT FREEZE KIRBY IF HES ON A WARP STAR OR ON A CART ETC. THE GAME WILL FREEZE
    async def check_kirby_state(self, ctx: "BizHawkClientContext") -> None:
        read_state = await bizhawk.read(
            ctx.bizhawk_ctx,
            [
                (self.kirby_action, 1, self.ram_mem_domain),
                (self.omfg, 1, self.ram_mem_domain),
            ]
        )
        kirby_state = int.from_bytes(read_state[0], "little")
        opening_treasure = int.from_bytes(read_state[1], "little")
        
        # Cart, Making Helper, Mix, Warp Star, Cannon
        if (kirby_state not in [28, 30, 33, 34, 35, 37]) and (opening_treasure != 0x22):
            self.bad_state = False
        else:
            self.bad_state = True
        
    async def in_game(self, ctx: "BizHawkClientContext") -> None:
        read_state = await bizhawk.read(
            ctx.bizhawk_ctx,
            [
                (self.game_state, 1, self.ram_mem_domain),
                (self.current_game, 1, self.ram_mem_domain),
            ]
        )
        in_game = int.from_bytes(read_state[0], "little")
        demo_check = int.from_bytes(read_state[1], "little")
    
        if in_game == 3 and demo_check != 11:
            self.player_actionable = True
        else:
            self.player_actionable = False
    
    async def queue_item(self, ctx: "BizHawkClientContext") -> None:   
        await self.in_game(ctx)
        if not self.player_actionable:
            return
        if self.item_queue:
            item = self.item_queue.pop()
            name = ctx.item_names.lookup_in_game(item.item)    
            match name:
                # Filler
                case "1-Up":
                    # Should check if in game
                    await self.bizhawk_add_halfword(ctx, self.kirby_lifes, 1)
                    await self.play_sfx(ctx, "1-Up")
                case "Maxim Tomato":
                    read_state = await bizhawk.read(
                        ctx.bizhawk_ctx,
                        [
                            (self.current_game, 1, self.ram_mem_domain),
                        ]
                    )
                    game = int.from_bytes(read_state[0], "little")
                    # Meta Knight has less HP than kirby
                    if game == 8:
                        await self.bizhawk_set_halfword(ctx, self.kirby_hp, 50)    
                    else: 
                        await self.bizhawk_set_halfword(ctx, self.kirby_hp, 76)     
                    await self.play_sfx(ctx, "Filler")                                            
                case "Food":
                    read_state = await bizhawk.read(
                        ctx.bizhawk_ctx,
                        [
                            (self.kirby_hp, 1, self.ram_mem_domain),
                            (self.current_game, 1, self.ram_mem_domain),
                        ]
                    )
                    hp = int.from_bytes(read_state[0], "little")
                    game = int.from_bytes(read_state[1], "little")
                    # Make sure HP never exceeds 76 for kirby, or 50 for Meta Knight
                    # Meta Knight
                    if game == 8:
                        new_hp = min(hp+16, 50)  
                    # Kirby
                    else:
                        new_hp = min(hp+16, 76)                        
                    await self.bizhawk_set_halfword(ctx, self.kirby_hp, new_hp)      
                    await self.play_sfx(ctx, "Filler")                                                          
                case "Invincible Candy":
                    await self.bizhawk_set_halfword(ctx, self.candy_timer, 1320)
                    await self.play_sfx(ctx, "Filler")    
                case "Freeze Trap":
                    await self.check_kirby_state(ctx)
                    if self.bad_state == False:
                        await self.freeze_trap(ctx)
                    else:
                        self.item_queue.insert(0, item)
                case "Eject Trap":
                    await self.check_kirby_state(ctx)
                    if self.bad_state == False:                    
                        await self.eject_trap(ctx)
                    else:
                        self.item_queue.insert(0, item)
        else:
            pass

    def completed_maingames(self, cleared_games: int) -> set[str]:
        return {
            name for name, x in maingame_complete_table.items()
            if cleared_games & (1 << x)
        }
    
    # Main Function                
    async def game_watcher(self, ctx: "BizHawkClientContext") -> None:
        from CommonClient import logger
        try:
            if ctx.slot_data is None:
                # logger.info("slot data not initialized")
                return   
            # else:
            # logger.info("slot data initialized correctly")      
            if self.location_name_to_id is None:
                if not self.datapackage_requested:
                    await ctx.send_msgs([{"cmd": "GetDataPackage", "games": [self.game]}])
                    self.datapackage_requested = True
                    logger.info("Awaiting datapackage...")
                return
            # Set MWW Mode [Local or Multiworld]
            if ctx.slot_data.get("milky_way_wishes_mode") is not None and self.mww_mode_done == False:
                await bizhawk.write(
                    ctx.bizhawk_ctx,
                    [(self.mww_mode, (ctx.slot_data["milky_way_wishes_mode"]).to_bytes(1, "little"), self.ram_mem_domain)],
                )
                self.mww_mode_done = True
            
            # Actual code begins
            # Check for locations
            send_locations = set()
            
            # Convert addresses into variables used for client
            ## Strictly used for reading
            read_state = await bizhawk.read(
                ctx.bizhawk_ctx,
                [
                    (self.received_offset, 2, self.ram_mem_domain),
                    
                    (self.current_game, 1, self.ram_mem_domain),
                    (self.current_stage, 1, self.ram_mem_domain),
                    (self.current_screen, 1, self.ram_mem_domain),
                    
                    (self.spring_breeze_stages, 1, self.ram_mem_domain),
                    
                    (self.iron_mam_defeated, 1, self.ram_mem_domain),
                    
                    (self.tgco_gold, 4, self.ram_mem_domain),
                    
                    (self.gourmet_kirby_wins, 1, self.ram_mem_domain),
                    (self.ddd_race_1, 1, self.ram_mem_domain),
                    (self.ddd_race_2, 1, self.ram_mem_domain),
                    
                    (self.romk_chapters, 1, self.ram_mem_domain),
                    
                    (self.mww_abilities, 4, self.ram_mem_domain),
                    
                    (self.arena_wins, 1, self.ram_mem_domain),
                    (self.hth_wins, 4, self.ram_mem_domain),
                    
                    (self.samurai_wins, 1, self.ram_mem_domain),
                    (self.megaton_wins, 1, self.ram_mem_domain),
                    (self.card_swipe_difficulty, 1, self.ram_mem_domain),
                    (self.card_swipe_wins, 1, self.ram_mem_domain),
                    (self.draw_difficulty, 1, self.ram_mem_domain),
                    (self.draw_pink_score, 2, self.ram_mem_domain),
                    (self.draw_yellow_score, 2, self.ram_mem_domain),
                    (self.draw_red_score, 2, self.ram_mem_domain),
                    (self.draw_green_score, 2, self.ram_mem_domain),
                    (self.draw_ending, 2, self.ram_mem_domain),
                    (self.snack_difficulty, 1, self.ram_mem_domain),
                    (self.snack_pink_score, 2, self.ram_mem_domain),
                    (self.snack_yellow_score, 2, self.ram_mem_domain),
                    (self.snack_red_score, 2, self.ram_mem_domain),
                    (self.snack_green_score, 2, self.ram_mem_domain),
                    (self.snack_timer, 2, self.ram_mem_domain),
                    
                    (self.dyna_completed_stages, 1, self.ram_mem_domain),
                    (self.tgco_collected_1, 4, self.ram_mem_domain),
                    (self.tgco_collected_2, 4, self.ram_mem_domain),
                    (self.mww_collected, 4, self.ram_mem_domain),
                    (self.dyna_switch_activated, 1, self.ram_mem_domain),
                    (self.games_unlocked, 4, self.ram_mem_domain),

                    (self.dyna_ap_stage, 1, self.ram_mem_domain),
                    (self.dyna_ap_ex_stage, 1, self.ram_mem_domain),
                    (self.mku_level, 1, self.ram_mem_domain),
                    (self.mww_unlocked_planets, 2, self.ram_mem_domain),
                    (self.abilities_recieved, 4, self.ram_mem_domain),
                    (self.single_use_recieved, 4, self.ram_mem_domain),
                    (self.unlock_true_arena, 1, self.ram_mem_domain),
                    (self.rotk_stages, 1, self.ram_mem_domain),
                    (self.planets_completed, 1, self.ram_mem_domain),
                    (self.games_cleared, 2, self.ram_mem_domain),
                    (self.tgco_received_1, 4, self.ram_mem_domain),
                    (self.tgco_received_2, 4, self.ram_mem_domain),
                    (self.real_treasure_1, 4, self.ram_mem_domain),
                    (self.real_treasure_2, 4, self.ram_mem_domain),
                    (self.unlock_nova, 1, self.ram_mem_domain),
                    (self.rainbow_stars, 1, self.ram_mem_domain),
                    (self.tgco_bosses, 1, self.ram_mem_domain),
                    
                    (self.tgco_door_1, 2, self.ram_mem_domain),
                    (self.tgco_door_2, 2, self.ram_mem_domain),
                    (self.tgco_door_3, 2, self.ram_mem_domain),
                    (self.tgco_door_4, 2, self.ram_mem_domain),
                    
                    (self.mku_door_1, 2, self.ram_mem_domain),
                    (self.mku_door_2, 2, self.ram_mem_domain),
                    (self.mku_door_3, 2, self.ram_mem_domain),
                    (self.mku_door_4, 2, self.ram_mem_domain),
                    
                    (self.kirby_hp, 1, self.ram_mem_domain,),
                    (self.subgame_winner, 2, self.ram_mem_domain),
                    
                    (self.megaton_difficulty, 1, self.ram_mem_domain),
                    (self.samurai_difficulty, 1, self.ram_mem_domain),
                    (self.samurai_ingame, 1, self.ram_mem_domain),
                    (self.megaton_ingame, 1, self.ram_mem_domain),
                    (self.save_loaded, 1, self.ram_mem_domain),

                ]
            )
            
            # Variables in question
            received_index = int.from_bytes(read_state[0], "little")
            
            game = int.from_bytes(read_state[1], "little")
            stage = int.from_bytes(read_state[2], "little")
            screen = int.from_bytes(read_state[3], "little")
            sb_stage = int.from_bytes(read_state[4], "little")
            iron_mam = int.from_bytes(read_state[5], "little")
            gold = int.from_bytes(read_state[6], "little")
            gourmet_wins = int.from_bytes(read_state[7], "little")
            ddd_flag_1 = int.from_bytes(read_state[8], "little")
            ddd_flag_2 = int.from_bytes(read_state[9], "little")
            romk_chapters_completed = int.from_bytes(read_state[10], "little")
            unlocked_abilities = int.from_bytes(read_state[11], "little")
            arena = int.from_bytes(read_state[12], "little")
            hth = int.from_bytes(read_state[13], "little")
            samurai = int.from_bytes(read_state[14], "little")
            megaton = int.from_bytes(read_state[15], "little")
            card_difficulty = int.from_bytes(read_state[16], "little")
            card_score = int.from_bytes(read_state[17], "little")
            draw_difficulty = int.from_bytes(read_state[18], "little")
            draw_pink = int.from_bytes(read_state[19], "little")
            draw_yellow = int.from_bytes(read_state[20], "little")
            draw_red = int.from_bytes(read_state[21], "little")
            draw_green = int.from_bytes(read_state[22], "little")
            draw_timer = int.from_bytes(read_state[23], "little")
            snack_difficulty = int.from_bytes(read_state[24], "little")
            snack_pink = int.from_bytes(read_state[25], "little")
            snack_yellow = int.from_bytes(read_state[26], "little")
            snack_red = int.from_bytes(read_state[27], "little")
            snack_green = int.from_bytes(read_state[28], "little")
            snack_timer = int.from_bytes(read_state[29], "little")
            dyna_stage = int.from_bytes(read_state[30], "little")
            treasure_collected_1 = int.from_bytes(read_state[31], "little")
            treasure_collected_2 = int.from_bytes(read_state[32], "little")
            ability_collected = int.from_bytes(read_state[33], "little")
            switch_activated = int.from_bytes(read_state[34], "little")
            unlocked_games =  int.from_bytes(read_state[35], "little")
            dyna_current_stages = int.from_bytes(read_state[36], "little")
            dyna_ex_current_stages = int.from_bytes(read_state[37], "little")
            mku_complete = int.from_bytes(read_state[38], "little")
            current_unlocked_planets = int.from_bytes(read_state[39], "little")
            current_abils = int.from_bytes(read_state[40], "little")
            current_single_abils = int.from_bytes(read_state[41], "little")
            true_arena_flag = int.from_bytes(read_state[42], "little")
            rotk_stage = int.from_bytes(read_state[43], "little")
            planets_done = int.from_bytes(read_state[44], "little")
            cleared_games = int.from_bytes(read_state[45], "little")
            treasure_received_1 = int.from_bytes(read_state[46], "little")
            treasure_received_2 = int.from_bytes(read_state[47], "little")
            tgco_real_1 = int.from_bytes(read_state[48], "little")
            tgco_real_2 = int.from_bytes(read_state[49], "little")
            # I don't actually use this and the name confused me 
            planets_cleared = int.from_bytes(read_state[50], "little")
            current_rainbow = int.from_bytes(read_state[51], "little")
            bosses_defeated = int.from_bytes(read_state[52], "little")
            tgco_block_1 = int.from_bytes(read_state[53], "little")
            tgco_block_2 = int.from_bytes(read_state[54], "little")
            tgco_block_3 = int.from_bytes(read_state[55], "little")
            tgco_block_4 = int.from_bytes(read_state[56], "little")
            mku_block_1 = int.from_bytes(read_state[57], "little")
            mku_block_2 = int.from_bytes(read_state[58], "little")
            mku_block_3 = int.from_bytes(read_state[59], "little")
            mku_block_4 = int.from_bytes(read_state[60], "little")
            current_hp = int.from_bytes(read_state[61], "little", signed=True)
            winner_subgame = int.from_bytes(read_state[62], "little")
            megaton_punch_difficulty = int.from_bytes(read_state[63], "little")
            samurai_kirby_difficulty = int.from_bytes(read_state[64], "little")
            playing_samurai = int.from_bytes(read_state[65], "little")
            playing_megaton = int.from_bytes(read_state[66], "little")
            save_ready = int.from_bytes(read_state[67], "little", signed=True)
            
            
            # Check if save is loaded to avoid re-sending items
            if not (8 <= save_ready <= 32):
                return

            # Re-read offset once save is loaded and ready
            read_state = await bizhawk.read(
                ctx.bizhawk_ctx,
                [(self.received_offset, 2, self.ram_mem_domain)]
            )
            received_index = int.from_bytes(read_state[0], "little")
            
            # =================================
            # Item Handling Loop
            # =================================
            # Update number of Cave Keys & Progressive MKUs
            names = [ctx.item_names.lookup_in_game(i.item) for i in ctx.items_received]
            self.cave_keys_collected = min(4, names.count("Cave Key"))
            self.progressive_mku_level = min(4, names.count("Meta Knightmare Ultra - Progressive Level"))

            # Update on item recieved
            for index in range(received_index, len(ctx.items_received)):
                network_item = ctx.items_received[index]
                name = ctx.item_names.lookup_in_game(network_item.item)    
                match name:
                    # Subgame       
                    ## Is this item in the realm of being a subgame 
                    case _ if (network_item.item & 0xFFFF00) == BASE_ID and network_item.item > 0:
                        # If so, which games do we have from the network?
                        subgame_bit = network_item.item & 0xFF
                        new_unlocked = unlocked_games | (1 << subgame_bit)
                        # Update the address
                        if new_unlocked != unlocked_games:
                            await self.bizhawk_set_halfword(ctx, self.games_unlocked, new_unlocked)
                            # Plays a sound
                            if index >= received_index:
                                await self.play_sfx(ctx, "Major")
                            # Make sure it doesnt repeat. probably not necessary tbh
                            unlocked_games = new_unlocked
                            
                        # The True Arena unlock
                        if subgame_bit == 0x0A:
                            if true_arena_flag != 1:
                                await bizhawk.write(
                                    ctx.bizhawk_ctx,
                                    [(self.unlock_true_arena, (1).to_bytes(1, "little"), self.ram_mem_domain)],
                                )
                                await bizhawk.write(
                                    ctx.bizhawk_ctx,
                                    [(self.true_arena, (15).to_bytes(1, "little"), self.ram_mem_domain)],
                                )
                                true_arena_flag = 1
                                

                    # Abilities
                    case _ if (network_item.item & 0xFFFF00) == (BASE_ID | 0x100) and network_item.item > 0:
                        # Check if abilities are non-single use
                        if (network_item.item & 0xFF) <= 0x13:
                            ability_bit = (network_item.item & 0xFF) - 1
                            new_abilities = current_abils | (1 << ability_bit)
                            if new_abilities != current_abils:
                                await bizhawk.write(
                                    ctx.bizhawk_ctx,
                                    [(self.abilities_recieved, new_abilities.to_bytes(4, "little"), self.ram_mem_domain)],
                                )
                                if index >= received_index:
                                    await self.play_sfx(ctx, "Ability")
                                current_abils = new_abilities 
                        else: # Single Use
                            ability_bit = (network_item.item & 0xFF) - 0x14
                            new_single_abilities = current_single_abils | (1 << ability_bit)
                            if new_single_abilities != current_single_abils:
                                await bizhawk.write(
                                    ctx.bizhawk_ctx,
                                    [(self.single_use_recieved, new_single_abilities.to_bytes(4, "little"), self.ram_mem_domain)],
                                )
                                if index >= received_index:
                                    await self.play_sfx(ctx, "Ability")
                                current_single_abils = new_single_abilities
                    # Treasure
                    case _ if (network_item.item & 0xFFFF00) == (BASE_ID | 0x200) and network_item.item > 0:
                        treasure_bit = (network_item.item & 0xFF) - 1
                        treasure_value = treasures[name].value
                        if treasure_bit < 32:
                                new_treasure = treasure_received_1 | (1 << treasure_bit)
                                if new_treasure != treasure_received_1:
                                    await bizhawk.write(
                                        ctx.bizhawk_ctx,
                                        [(self.tgco_received_1, new_treasure.to_bytes(4, "little"), self.ram_mem_domain)],
                                    )
                                    if index >= received_index:
                                        await self.play_sfx(ctx, "Treasure")
                                    treasure_received_1 = new_treasure

                        # If the bit is greater than 32, it should be written to the 2nd address instead
                        else:
                            high_bit = treasure_bit - 32
                            new_treasure = treasure_received_2 | (1 << high_bit)
                            if new_treasure != treasure_received_2:
                                await bizhawk.write(
                                    ctx.bizhawk_ctx,
                                    [(self.tgco_received_2, new_treasure.to_bytes(4, "little"), self.ram_mem_domain)],
                                )
                                if index >= received_index:
                                    await self.play_sfx(ctx, "Treasure")
                                treasure_received_2 = new_treasure

                    # Planets
                    case _ if (network_item.item & 0xFFFF00) == (BASE_ID | 0x400) and network_item.item > 0:
                        planet_bit = network_item.item & 0xFF
                        new_planets = current_unlocked_planets | (1 << planet_bit)
                        if new_planets != current_unlocked_planets:            
                            await self.bizhawk_set_halfword(ctx, self.mww_unlocked_planets, new_planets)
                            if index >= received_index:
                                await self.play_sfx(ctx, "Planet")
                            current_unlocked_planets = new_planets
                    # Dyna Blade
                    case _ if (network_item.item & 0xFFFF00) == (BASE_ID | 0x800) and network_item.item > 0:
                        match network_item.item & 0xFF:
                            # Dyna Blade EX 1
                            case 0x00:
                                dyna_new_ex_stage = dyna_ex_current_stages | (1 << 0)
                                if dyna_new_ex_stage != dyna_ex_current_stages:
                                    await self.bizhawk_set_halfword(ctx, self.dyna_ap_ex_stage, dyna_new_ex_stage)
                                    if index >= received_index:
                                        await self.play_sfx(ctx, "Filler")
                                    dyna_ex_current_stages = dyna_new_ex_stage
                            # Dyna Blade EX 2
                            case 0x01:
                                dyna_new_ex_stage  = dyna_ex_current_stages | (1 << 1)
                                if dyna_new_ex_stage != dyna_ex_current_stages:
                                    await self.bizhawk_set_halfword(ctx, self.dyna_ap_ex_stage, dyna_new_ex_stage)
                                    if index >= received_index:
                                        await self.play_sfx(ctx, "Filler")
                                    dyna_ex_current_stages = dyna_new_ex_stage
                            # Progressive Dyna Blade
                            case 0x02:
                                dyna_new_stage = min(4, dyna_current_stages + 1)
                                if dyna_new_stage != dyna_current_stages:
                                    await self.bizhawk_set_halfword(ctx, self.dyna_ap_stage, dyna_new_stage)     
                                    if index >= received_index:
                                        await self.play_sfx(ctx, "Progressive")   
                                    dyna_current_stages = dyna_new_stage                   
                    # AP-Specific
                    case "Rainbow Star":
                        if index >= received_index:
                            if current_rainbow < 7:
                                new_rainbow = current_rainbow + 1
                                await bizhawk.write(
                                    ctx.bizhawk_ctx,
                                    [(self.rainbow_stars, new_rainbow.to_bytes(1, "little"), self.ram_mem_domain)],
                                )
                                await self.play_sfx(ctx, "Planet")
                                current_rainbow = new_rainbow
                    case "Meta Knightmare Ultra - Progressive Level":
                        if index >= received_index:
                            await self.play_sfx(ctx, "Progressive")   
                    case "Cave Key":
                        if index >= received_index:
                            await self.play_sfx(ctx, "Progressive")
                    # Filler    
                    case "1-Up" | "Maxim Tomato" | "Food" | "Invincible Candy" | "Freeze Trap" | "Eject Trap":
                        if index >= received_index:
                            self.item_queue.insert(0, network_item)                                                       
                    # What did you get???
                    case _:
                        raise Exception("Bad item name received: " + name)
                                           
                # Keep APSave updated
                if index >= received_index:
                    await self.bizhawk_set_halfword(ctx, self.received_offset, index + 1)
                self.received_items_count = index + 1
                await asyncio.sleep(0.1)

            # Queue item if not in-game
            await self.queue_item(ctx)
            
            # =================================
            # Location Handling
            # =================================
            # Spring Breeze
            if cleared_games & 1:
                game_name = "Spring Breeze"
                loc = self.get_location(game_name, "Castle Dedede")
                if loc is not None:
                    send_locations.add(loc) 
                    
            if sb_stage:  
                game_name = "Spring Breeze"
                for i in range(sb_stage):               
                    loc = self.get_location(game_name, f"Stage {i+1}")
                    if loc is not None:
                        send_locations.add(loc)

            # Dyna Blade 
            if cleared_games & 2:
                game_name = "Dyna Blade"
                loc = self.get_location(game_name, f"Stage 5")
                if loc is not None:
                    send_locations.add(loc)
                loc = self.get_location(game_name, "Dyna Blade")
                if loc is not None:
                    send_locations.add(loc)
                
            for i in range(2):
                if switch_activated & (1 << i):
                    game_name = "Dyna Blade"
                    loc = self.get_location(game_name, f"Switch {i+1}")
                    if loc is not None:
                        send_locations.add(loc)

            # Stage completion
            for i in range(5):       
                loc = BASE_ID + 4 + i
                if dyna_stage & (1 << i) and loc not in ctx.checked_locations:
                    send_locations.add(loc)              
                            
            # Check if Iron Mam was defeated         
            if iron_mam == 8:
                game_name = "Dyna Blade" 
                loc = self.get_location(game_name, f"Iron Mam")
                if loc is not None:
                    send_locations.add(loc)
                        
            # Gourmet Race
            if cleared_games & 4:
                game_name = "Gourmet Race"
                loc = self.get_location(game_name, "Winner")
                if loc is not None:
                    send_locations.add(loc) 
                game_name = "Gourmet Race"
                loc = self.get_location(game_name, "Results")
                if loc is not None:
                    send_locations.add(loc) 
                    
            if game == 2:
                game_name = "Gourmet Race"
                if gourmet_wins:
                    # Introducing the worst code ever
                    # Yep.
                    if gourmet_wins == 1:
                        # Did DDD win round 2?
                        if ddd_flag_2 == 2 and ddd_flag_1 == 2:
                            round_won = 3
                        # Did DDD win round 1?
                        elif ddd_flag_1 == 2 and ddd_flag_2 != 2:
                            round_won = 2
                        else:
                            round_won = 1
                    elif gourmet_wins == 2:
                        # Did DDD win round 1 or round 2?
                        if (ddd_flag_1 == 2) or (ddd_flag_2 == 2):
                            round_won = 3
                        else:
                            round_won = 2
                    elif gourmet_wins == 3:
                        round_won = 3

                    loc = self.get_location(game_name, f"Win Round {round_won}")
                    if loc is not None:
                        send_locations.add(loc)

            # The Great Cave Offensive 
            # Dreadful
            if cleared_games & 8:
                game_name = "The Great Cave Offensive"
                loc = self.get_location(game_name, "Completed")
                if loc is not None:
                    send_locations.add(loc) 
                loc = self.get_location(game_name, "Cave Exit")
                if loc is not None:
                    send_locations.add(loc) 
                    
            if treasure_collected_1:
                for i in range(32):
                    if treasure_collected_1 & (1 << i):
                        send_locations.add(BASE_ID + 19 + i)
            
            if treasure_collected_2:
                for i in range(28):
                    if treasure_collected_2 & (1 << i):
                        send_locations.add(BASE_ID + 51 + i)

            # Update gold count
            treasure_value = 0
            for item in ctx.items_received:
                if (item.item & 0xFFFF00) == (BASE_ID | 0x200) and item.item > 0:
                    name = ctx.item_names.lookup_in_game(item.item)
                    treasure_value += treasures[name].value
            self.new_gold = min(treasure_value, 9999990)
                            
            if game == 3:
                game_name = "The Great Cave Offensive"
                # Update treasure & gold in-game
                if gold != self.new_gold:
                    await bizhawk.write(
                        ctx.bizhawk_ctx,
                        [(self.tgco_gold, self.new_gold.to_bytes(4, "little"), self.ram_mem_domain)],
                    )
                if tgco_real_1 != treasure_received_1:
                    await bizhawk.write(
                        ctx.bizhawk_ctx,
                        [(self.real_treasure_1, treasure_received_1.to_bytes(4, "little"), self.ram_mem_domain)],
                    )
                if tgco_real_2 != treasure_received_2:
                    await bizhawk.write(
                        ctx.bizhawk_ctx,
                        [(self.real_treasure_2, treasure_received_2.to_bytes(4, "little"), self.ram_mem_domain)],
                    )
                    
                if bosses_defeated:
                    bosses = ("Fatty Whale", "Computer Virus", "Chameleo Arm", "Wham Bam Rock")
                    for i, boss in enumerate(bosses):
                        if bosses_defeated & (1 << i):
                            loc = self.get_location(game_name, boss)
                            if loc is not None:
                                send_locations.add(loc)
                # TGCO Door 1                
                if stage == 0 and screen == 11:
                    if ctx.slot_data.get("the_great_cave_offensive_areas") == 0:
                        if self.cave_keys_collected >= 1 and tgco_block_1 == 0x808a:
                            await self.bizhawk_set_halfword(ctx, self.tgco_door_1, 0x80bb)      
                    else:
                        if gold >= ctx.slot_data["treasure_value"][0] and tgco_block_1 == 0x808a:
                            await self.bizhawk_set_halfword(ctx, self.tgco_door_1, 0x80bb) 
                # TGCO Door 2                
                if stage == 1 and screen == 8:
                    if ctx.slot_data.get("the_great_cave_offensive_areas") == 0:
                        if self.cave_keys_collected >= 2 and tgco_block_2 == 0x808a:
                            await self.bizhawk_set_halfword(ctx, self.tgco_door_2, 0x80bb)      
                    else:
                        if gold >= ctx.slot_data["treasure_value"][1] and tgco_block_2 == 0x808a:
                            await self.bizhawk_set_halfword(ctx, self.tgco_door_2, 0x80bb) 
                # TGCO Door 3                
                if stage == 2 and screen == 35:
                    if ctx.slot_data.get("the_great_cave_offensive_areas") == 0:
                        if self.cave_keys_collected >= 3 and tgco_block_3 == 0x808a:
                            await self.bizhawk_set_halfword(ctx, self.tgco_door_3, 0x80bb)      
                    else:
                        if gold >= ctx.slot_data["treasure_value"][2] and tgco_block_3 == 0x808a:
                            await self.bizhawk_set_halfword(ctx, self.tgco_door_3, 0x80bb) 
                # TGCO Door 4                
                if stage == 3 and screen == 24:
                    if ctx.slot_data.get("the_great_cave_offensive_areas") == 0:
                        if self.cave_keys_collected >= 4 and tgco_block_4 == 0x808a:
                            await self.bizhawk_set_halfword(ctx, self.tgco_door_4, 0x80bb)      
                    else:
                        if gold >= ctx.slot_data["treasure_value"][3] and tgco_block_4 == 0x808a:
                            await self.bizhawk_set_halfword(ctx, self.tgco_door_4, 0x80bb) 
                         

            # Revenge of Meta Knight
            if cleared_games & 16:
                game_name = "Revenge of Meta Knight"
                loc = self.get_location(game_name, "Halberd's Helm")
                if loc is not None:
                    send_locations.add(loc) 
                    
            if romk_chapters_completed:  
                game_name = "Revenge of Meta Knight"
                for i in range(romk_chapters_completed):               
                    loc = self.get_location(game_name, f"Chapter {i+1}")
                    if loc is not None:
                        send_locations.add(loc)

            # Milky Way Wishes
            # Dreadful: Part 2

            if cleared_games & 32:
                game_name = "Milky Way Wishes"
                loc = self.get_location(game_name, "Completed")
                if loc is not None:
                    send_locations.add(loc) 
                loc = self.location_name_to_id.get("Galactic Nova")
                if loc is not None:
                    send_locations.add(loc)
            # If ability is collected in-game  
            
            if ability_collected:
                for bit, x in MWW_ABILITY_OFFSETS.items():
                    if ability_collected & bit:
                        send_locations.add(BASE_ID + x)
                     
            # Planets cleared   
            if planets_done:
                for i in range(7):
                    if planets_done & (1 << i):
                        send_locations.add(BASE_ID + 90 + i)

            # FIND A WAY TO UPDATE CURRENT ABILITIES IF ABILITY IS RECIEVED IN-GAME (Run a function?)

            # Revenge of the King 
            if cleared_games & 64:
                game_name = "Revenge of the King"
                loc = self.get_location(game_name, "Complete")
                if loc is not None:
                    send_locations.add(loc)    
                    
            if rotk_stage:  
                game_name = "Revenge of the King"
                for i in range(rotk_stage):               
                    loc = self.get_location(game_name, f"Stage {i+1}")
                    if loc is not None:
                        send_locations.add(loc)

            # Arena
            if cleared_games & 128:
                game_name = "The Arena"
                loc = self.get_location(game_name, "19 Straight Wins")
                if loc is not None:
                    send_locations.add(loc)    
                game_name = "The Arena"
                loc = self.get_location(game_name, "20 Straight Wins")
                if loc is not None:
                    send_locations.add(loc)       
                             
            if game == 7: 
                game_name = "The Arena"
                if arena:
                    if arena == 1:
                        label = "1 Straight Win"
                    else:
                        for i in range(arena):
                            label = f"{i+1} Straight Wins"           
                    loc = self.get_location(game_name, label)
                    if loc is not None:
                        send_locations.add(loc)               
            
            # Meta Knightmare Ultra
            mku_full_levels = (
                (500, 4), # Base ID offset, number of locations for level
                (504, 6),
                (510, 3),
                (513, 5),
                (518, 7)
            )            
                
            def mku_level_locations(level: int) -> None:
                # Send boss checks if not collected (ex. not connected before then)
                # Ok so I'm making a table instead of whatever tf I was doing (its 12am currently)     
                offset, x = mku_full_levels[level]
                for j in range(x):
                    loc = BASE_ID + offset + j
                    send_locations.add(loc)
        
            if cleared_games & 256:
                game_name = "Meta Knightmare Ultra"
                loc = self.get_location(game_name, "Complete")
                if loc is not None:
                    send_locations.add(loc)    
                 
                # Send levels if they weren't sent 
                for i in range(5):
                    loc = self.get_location(game_name, f"Level {i+1}")
                    if loc is not None:
                        send_locations.add(loc)
                    mku_level_locations(i)
                    
            if mku_complete:                     
                # Level complete Locations
                game_name = "Meta Knightmare Ultra"
                for i in range(mku_complete):               
                    loc = self.get_location(game_name, f"Level {i+1}")
                    if loc is not None:
                        send_locations.add(loc)
                    mku_level_locations(i)
     
            if game == 8: 
                # WORST CODE KNOWN TO MAN
                # Level 1
                if stage == 0:
                    # Whispy Woods
                    if screen >= 5:
                        send_locations.add(BASE_ID + 500) 
                    # Lololo & Lalala 
                    if screen >= 12:
                        send_locations.add(BASE_ID + 501) 
                    # Kracko
                    if screen >= 20:
                        send_locations.add(BASE_ID + 502) 
                    # King DDD
                    if screen >= 22:
                        send_locations.add(BASE_ID + 503) 

                # Level 2
                if stage == 1:
                    # Peanut Plains
                    if screen >= 5:
                        send_locations.add(BASE_ID + 504) 
                    # Mallow Castle
                    if screen >= 14:
                        send_locations.add(BASE_ID + 505)
                    # Cocoa Cave
                    if screen >= 22:
                        send_locations.add(BASE_ID + 506)     
                    # A sane person would just ask AI to generate this
                    # Hi btw if you're reading this
                    # Candy Mountain
                    if screen >= 32:
                        send_locations.add(BASE_ID + 507)
                        
                    # Iron Mam
                    # So Iron Mam is screen 35, then it goes to screen 32.
                    if screen >= 32 and screen < 35:
                        send_locations.add(BASE_ID + 508) 
                        
                    # Dyna Blade
                    if screen >= 36:
                        send_locations.add(BASE_ID + 509)

                # Level 3
                if stage == 2:
                    # Fatty Whale
                    if screen >= 9:
                        send_locations.add(BASE_ID + 510)  
                    # Computer Virus
                    if screen >= 15:
                        send_locations.add(BASE_ID + 511)  
                    # Wham Bam Rock
                    if screen >= 29:
                        send_locations.add(BASE_ID + 512)  

                # Level 4
                if stage == 3:
                    # Heavy Lobster 1
                    if screen >= 3:
                        send_locations.add(BASE_ID + 513)  
                    # Twin Woods
                    if screen >= 8:
                        send_locations.add(BASE_ID + 514) 
                    # Main Cannon #2 (What happened to main cannon 1)
                    if screen >= 22:
                        send_locations.add(BASE_ID + 515)  
                    # Heavy Lobster 2
                    if screen >= 29:
                        send_locations.add(BASE_ID + 516)  
                    # Reactor
                    if screen >= 36:
                        send_locations.add(BASE_ID + 517)  

                # Level 5
                if stage == 4:
                    # Twin Woods
                    if screen >= 9:
                        send_locations.add(BASE_ID + 518)  
                    # Fatty Whale
                    if screen >= 18:
                        send_locations.add(BASE_ID + 519)
                    # Kracko  
                    if screen >= 32:
                        send_locations.add(BASE_ID + 520)  
                    # Chameleo Arm
                    if screen >= 39:
                        send_locations.add(BASE_ID + 521)  
                    # Wham Bam Rock
                    if screen >= 44:
                        send_locations.add(BASE_ID + 522)  
                    # Heavy Lobster
                    if screen >= 51:
                        send_locations.add(BASE_ID + 523)  
                    # Computer Virus
                    if screen >= 59:
                        send_locations.add(BASE_ID + 524)  
                        
                # MKU Door 1                
                if stage == 0 and screen == 22:
                    if self.progressive_mku_level >= 1 and mku_block_1 == 0x8038:
                        await self.bizhawk_set_halfword(ctx, self.mku_door_1, 0x8060)      
                # MKU Door 2                
                if stage == 1 and screen == 36:
                    if self.progressive_mku_level >= 2 and mku_block_2 == 0x8009:
                        await self.bizhawk_set_halfword(ctx, self.mku_door_2, 0x8193)    
                # MKU Door 3                
                if stage == 2 and screen == 29:
                    if self.progressive_mku_level >= 3 and mku_block_3 == 0x8064:
                        await self.bizhawk_set_halfword(ctx, self.mku_door_3, 0x814D)      
                # MKU Door 4                    
                if stage == 3 and screen == 36:
                    if self.progressive_mku_level >= 4 and mku_block_4 == 0x8001:
                        await self.bizhawk_set_halfword(ctx, self.mku_door_4, 0x813A)    

            # Helper to Hero 
            if cleared_games & 512:
                game_name = "Helper to Hero"
                loc = self.get_location(game_name, "13 Straight Wins")
                if loc is not None:
                    send_locations.add(loc)       
                loc = self.get_location(game_name, "Completed")
                if loc is not None:
                    send_locations.add(loc)      
                    
            if game == 9:
                game_name = "Helper to Hero"
                if arena:
                    if arena == 1:
                        label = "1 Straight Win"
                    else:
                        for i in range(arena):
                            label = f"{i+1} Straight Wins"      
                    loc = self.get_location(game_name, label)
                    if loc is not None:
                        send_locations.add(loc)

            # True Arena 
            if cleared_games & 1024:
                game_name = "The True Arena"
                loc = self.get_location(game_name, "10 Straight Wins")
                if loc is not None:
                    send_locations.add(loc)       
                loc = self.get_location(game_name, "Completed")
                if loc is not None:
                    send_locations.add(loc)      
                    
            if game == 10: 
                game_name = "The True Arena"
                if arena:
                    if arena == 1:
                        label = "1 Straight Win"
                    else:
                        for i in range(arena):
                            label = f"{i+1} Straight Wins"    
                        
                    loc = self.get_location(game_name, label)
                    if loc is not None:
                        send_locations.add(loc)

            # --- Minigames ---
            # Megaton Punch
            if 1 <= playing_megaton <= 3:
                wins = min(megaton, 3)
                if ctx.slot_data.get("megaton_punch_difficulties"):
                    extra = 0x460 + (megaton_punch_difficulty * 3)
                    for i in range(wins):
                        send_locations.add(BASE_ID + extra + i)
                else:
                    for i in range(wins):
                        send_locations.add(BASE_ID + 0x450 + i)
                
            # Samurai Kirby
            if playing_samurai == 2:
                wins = min(samurai, 5)
                if ctx.slot_data.get("samurai_kirby_difficulties"):
                    extra = 0x510 + (samurai_kirby_difficulty * 5)
                    for i in range(wins):
                        send_locations.add(BASE_ID + extra + i)                    
                else:
                    for i in range(wins):
                        send_locations.add(BASE_ID + 0x500 + i)
                        
            # Kirby Card Swipe
            if card_score == 3 and card_difficulty in (0, 1, 2) and winner_subgame == 0:
                game_name = "Kirby Card Swipe"
                level = card_difficulty + 1
                loc = self.get_location(game_name, f"Level {level}")
                if loc is not None:
                    send_locations.add(loc)

            # Kirby on the Draw
            if draw_timer == 776 and draw_difficulty in (0, 1, 2):
                game_name = "Kirby on the Draw"
                
                if winner_subgame == 0:
                    level = draw_difficulty + 1
                    loc = self.get_location(game_name, f"Level {level}")
                    if loc is not None:
                        send_locations.add(loc)

            # Snack Tracks
            if snack_timer == 3600 and snack_difficulty in (0, 1, 2):
                game_name = "Snack Tracks"
                
                if winner_subgame == 0:
                    level = snack_difficulty + 1
                    loc = self.get_location(game_name, f"Level {level}")
                    if loc is not None:
                        send_locations.add(loc)
            
            # --- DeathLink ---
            # If deathlink is enabled in options, turn it on for client
            if ctx.slot_data:
                if "deathlink" in ctx.slot_data:
                    if ("DeathLink" not in ctx.tags) and ctx.slot_data["deathlink"]:
                        await ctx.update_death_link(True)
                    # If (somehow) deathlink is in the tags but not enabled, turn it off
                    elif ("DeathLink" in ctx.tags) and not ctx.slot_data["deathlink"]:
                        await ctx.update_death_link(False)
                else:
                    return   
                 
            if "DeathLink" in ctx.tags and ctx.last_death_link + 1 < time.time():
                await self.in_game(ctx)
                if self.player_actionable:
                    # Deathlink Received
                    if self.received_deathlink and current_hp > 0:
                        self.received_deathlink = False
                        await self.deathlink_kill_player(ctx)
                    # Deathlink Sent
                    elif current_hp <= 0 and self.stateAlive == True:
                        self.stateAlive = False
                        await ctx.send_death(f"{ctx.player_names[ctx.slot]} sent a deathlink!")
                    elif current_hp > 0:
                        self.stateAlive = True  
                        
            # --- Send locations if changed ---
            if send_locations != self.local_checked_locations:
                self.local_checked_locations = send_locations
                if send_locations is not None:
                    await ctx.send_msgs([{"cmd": "LocationChecks", "locations": list(send_locations)}])
                    
           # Check for completing the goal and send it to the server
            if not self.goal_complete:
                required_games = set(ctx.slot_data.get("required_maingames", []))
                finished_games = self.completed_maingames(cleared_games)
                
                # Goal Game is always in required games now
                goaled = required_games.issubset(finished_games)

                if goaled and ctx.slot_data["goal"] == "main_game_completion":
                    self.completed_games = bin(cleared_games & 0x7FF).count("1")
                    goaled = self.completed_games >= ctx.slot_data["required_maingame_completions"]

                if goaled:
                    self.goal_complete = True
                    await ctx.send_msgs([{"cmd": "StatusUpdate", "status": ClientStatus.CLIENT_GOAL}])
        except bizhawk.RequestFailedError:
            # Exit handler and return to main loop to reconnect.
            pass
        except bizhawk.ConnectorError:
            pass

    # Bizhawk Functions
    async def bizhawk_set_flag(self, ctx: "BizHawkClientContext", address: int, bit: int):
        read_state = await bizhawk.read(
            ctx.bizhawk_ctx,
            [
                (address, 1, self.ram_mem_domain),
            ]
        )
        current_bits = int.from_bytes(read_state[0])
        await bizhawk.write(
            ctx.bizhawk_ctx,
            [
                (address, (current_bits | (1 << bit)).to_bytes(length=1, byteorder="little"), self.ram_mem_domain)
            ],
        )

    async def bizhawk_2x_set_flag(self, ctx: "BizHawkClientContext",
                                  address_1: int, bit_1: int, address_2: int, bit_2: int):
        read_state = await bizhawk.read(
            ctx.bizhawk_ctx,
            [
                (address_1, 1, self.ram_mem_domain),
                (address_2, 1, self.ram_mem_domain),
            ]
        )
        current_bits_1 = int.from_bytes(read_state[0])
        current_bits_2 = int.from_bytes(read_state[1])
        await bizhawk.write(
            ctx.bizhawk_ctx,
            [
                (address_1, (current_bits_1 | (1 << bit_1)).to_bytes(length=1, byteorder="little"), self.ram_mem_domain),
                (address_2, (current_bits_2 | (1 << bit_2)).to_bytes(length=1, byteorder="little"), self.ram_mem_domain),
            ],
        )

    async def bizhawk_unset_flag(self, ctx: "BizHawkClientContext", address: int, bit: int):
        read_state = await bizhawk.read(
            ctx.bizhawk_ctx,
            [
                (address, 1, self.ram_mem_domain),
            ]
        )
        current_bits = int.from_bytes(read_state[0])
        await bizhawk.write(
            ctx.bizhawk_ctx,
            [
                (address, (current_bits & ~(1 << bit)).to_bytes(length=1, byteorder="little"), self.ram_mem_domain)
            ],
        )

    async def bizhawk_increase_byte(self, ctx: "BizHawkClientContext", address: int):
        read_state = await bizhawk.read(
            ctx.bizhawk_ctx,
            [
                (address, 1, self.ram_mem_domain),
            ]
        )
        current_byte = int.from_bytes(read_state[0])
        await bizhawk.write(
            ctx.bizhawk_ctx,
            [
                (address, min(current_byte + 1, 255).to_bytes(length=1, byteorder="little"), self.ram_mem_domain)
            ],
        )

    async def bizhawk_halve_byte(self, ctx: "BizHawkClientContext", address: int):
        read_state = await bizhawk.read(
            ctx.bizhawk_ctx,
            [
                (address, 1, self.ram_mem_domain),
            ]
        )
        current_byte = int.from_bytes(read_state[0])
        await bizhawk.write(
            ctx.bizhawk_ctx,
            [
                (address, (current_byte // 2).to_bytes(length=1, byteorder="little"), self.ram_mem_domain)
            ],
        )

    async def bizhawk_is_byte_equal(self, ctx: "BizHawkClientContext", address: int, byte: int) -> bool:
        read_state = await bizhawk.read(
            ctx.bizhawk_ctx,
            [
                (address, 1, self.ram_mem_domain),
            ]
        )
        read_byte = int.from_bytes(read_state[0])
        return read_byte == byte

    async def bizhawk_2x_is_byte_equal(self, ctx: "BizHawkClientContext",
                                       address_1: int, byte_1: int,
                                       address_2: int, byte_2: int) -> bool:
        read_state = await bizhawk.read(
            ctx.bizhawk_ctx,
            [
                (address_1, 1, self.ram_mem_domain),
                (address_2, 1, self.ram_mem_domain),
            ]
        )
        read_byte_1 = int.from_bytes(read_state[0])
        read_byte_2 = int.from_bytes(read_state[1])
        return read_byte_1 == byte_1 and read_byte_2 == byte_2

    async def bizhawk_set_halfword(self, ctx: "BizHawkClientContext", address: int, halfword: int) -> None:
        await bizhawk.write(
            ctx.bizhawk_ctx,
            [
                (address, halfword.to_bytes(length=2, byteorder="little"),self.ram_mem_domain)
            ]
        )

    async def bizhawk_add_halfword(self, ctx: "BizHawkClientContext", address: int, amount: int):
        read_state = await bizhawk.read(
            ctx.bizhawk_ctx,
            [
                (address, 2, self.ram_mem_domain),
            ]
        )
        current = int.from_bytes(read_state[0], "little")
        new_value = min(current + amount, 0xFFFF)
        await bizhawk.write(
            ctx.bizhawk_ctx,
            [
                (address, new_value.to_bytes(2, "little"), self.ram_mem_domain)
            ]
        )
