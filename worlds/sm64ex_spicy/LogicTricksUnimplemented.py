"""Logic trick registry for SM64: Spicy Mycena 64.

This mirrors the structure used by worlds/oot/LogicTricks.py, with extra
metadata to make the later rule-wiring pass less ambiguous. The current rules
still use broad CAPLESS, MOVELESS, and CANNLESS tokens; each entry below names
one intended replacement trick and records the rule fragments it should cover.
"""

known_logic_tricks = {



    # Jolly Roger Bay
    "Jolly Roger Bay Upper with Ledge Grab Only": {
        "name": "logic_jrb_upper_ledge_grab",
        "tags": ("Jolly Roger Bay", "Movement"),
        "affected_rules": (
            ("Jolly Roger Bay - Upper", "MOVELESS & LG"),
        ),
        "tooltip": "Allows reaching JRB upper areas using Ledge Grab as the only movement item.",
        "rationale": "The playlist has several Red Coins on the Ship Afloat minimal-movement videos; the exact upper-region route is inferred from existing logic.",
        "confidence": "medium",
    },
    "Jolly Roger Bay Pillar Red Coin with Backflip or Wall Kick": {
        "name": "logic_jrb_pillar_red_coin_backflip_or_wall_kick",
        "tags": ("Jolly Roger Bay", "Coins", "Movement"),
        "affected_rules": (
            ("Jolly Roger Bay - Red Coins on the Ship Afloat", "JRB_RAISED_SHIP & MOVELESS & BF/WK"),
            ("Jolly Roger Bay coin logic", "allows_moveless and Backflip/Wall Kick for 2 pillar red-coin coins"),
        ),
        "tooltip": "Allows collecting the pillar red coin in JRB with Backflip or Wall Kick.",
        "rationale": "User video review clarified this red coin and the two coinsanity coins it grants are the same trick. The playlist has Only Backflip and Only Wall Kick red coin videos.",
        "confidence": "high",
    },
    "Jolly Roger Bay Stone Pillar without Cannon": {
        "name": "logic_jrb_stone_pillar_cannonless",
        "tags": ("Jolly Roger Bay", "Cannonless", "Movement"),
        "affected_rules": (
            ("Jolly Roger Bay - Blast to the Stone Pillar", "CANNLESS & MOVELESS"),
        ),
        "tooltip": "Allows Blast to the Stone Pillar without cannon access.",
        "rationale": "The playlist has JRB - No Movement - No Cannon - Blast to the Stone Pillar, matching this branch.",
        "confidence": "high",
    },
    "Jolly Roger Bay Stone Pillar with Cannon but without Climb": {
        "name": "logic_jrb_stone_pillar_cannon_no_climb",
        "tags": ("Jolly Roger Bay", "Cannon", "Movement"),
        "affected_rules": (
            ("Jolly Roger Bay - Blast to the Stone Pillar", "CANN & MOVELESS"),
        ),
        "tooltip": "Allows reaching the stone pillar with cannon access but without Climb.",
        "rationale": "The playlist has JRB - No Movement - Cannon unlock - Blast to the Stone Pillar, matching this branch.",
        "confidence": "high",
    },
    "Jolly Roger Bay Through the Jet Stream without Metal Cap": {
        "name": "logic_jrb_jet_stream_capless",
        "tags": ("Jolly Roger Bay", "Capless"),
        "affected_rules": (
            ("Jolly Roger Bay - Through the Jet Stream", "JRB_JET_STREAM & CAPLESS"),
        ),
        "tooltip": "Allows Through the Jet Stream without Metal Cap.",
        "rationale": "The playlist has JRB - No Metal Cap - Through the Jet Stream, directly matching the capless branch.",
        "confidence": "high",
    },
    # Cool, Cool Mountain
    "Cool, Cool Mountain Wall Kicks Will Work without Cannon": {
        "name": "logic_ccm_wall_kicks_cannonless",
        "tags": ("Cool, Cool Mountain", "Cannonless", "Movement"),
        "affected_rules": (
            ("Cool, Cool Mountain - Wall Kicks Will Work", "CANNLESS & TJ/WK"),
            ("Cool, Cool Mountain coin logic", "CANNLESS & TJ/WK for 11 Wall Kicks Will Work area coins"),
        ),
        "tooltip": "Allows Wall Kicks Will Work without the cannon using Triple Jump or Wall Kick.",
        "rationale": "The playlist has CCM - No Movement - Wall Kicks Will Work. User clarification says the 11 coin-route coins are in this same area and should use the Wall Kicks Will Work tricks.",
        "confidence": "medium",
    },
    "Cool, Cool Mountain Wall Kicks Will Work without Movement Items": {
        "name": "logic_ccm_wall_kicks_no_movement",
        "tags": ("Cool, Cool Mountain", "Movement"),
        "affected_rules": (
            ("Cool, Cool Mountain - Wall Kicks Will Work", "MOVELESS"),
            ("Cool, Cool Mountain coin logic", "MOVELESS for 11 Wall Kicks Will Work area coins"),
        ),
        "tooltip": "Allows Wall Kicks Will Work without movement items.",
        "rationale": "The playlist has CCM - No Movement - Wall Kicks Will Work, directly matching the MOVELESS branch. User clarification says the 11 coin-route coins are in this same area.",
        "confidence": "high",
    },

    # Big Boo's Haunt
    "Big Boo's Haunt Third Floor with Wall Kick Only": {
        "name": "logic_bbh_third_floor_wall_kick",
        "tags": ("Big Boo's Haunt", "Movement"),
        "affected_rules": (
            ("Big Boo's Haunt - Third Floor", "MOVELESS & WK"),
        ),
        "tooltip": "Allows reaching the BBH third floor with Wall Kick as the only movement item.",
        "rationale": "The playlist has BBH - Only Wall Kick - Big Boo's Balcony and red coin videos, matching this general third-floor movement trick.",
        "confidence": "high",
    },
    "Big Boo's Haunt Roof without Long Jump": {
        "name": "logic_bbh_roof_without_long_jump",
        "tags": ("Big Boo's Haunt", "Movement"),
        "affected_rules": (
            ("Big Boo's Haunt - Roof", "MOVELESS"),
        ),
        "tooltip": "Allows reaching the BBH roof without Long Jump.",
        "rationale": "The playlist has BBH - No Movement - Seek the 8 Red Coins and Big Boo's Balcony movement videos. The roof route itself is inferred from existing logic.",
        "confidence": "medium",
    },
    "Big Boo's Haunt Books without Kick": {
        "name": "logic_bbh_books_without_kick",
        "tags": ("Big Boo's Haunt", "Movement"),
        "affected_rules": (
            ("Big Boo's Haunt - Secret of the Haunted Books", "MOVELESS"),
        ),
        "tooltip": "Allows Secret of the Haunted Books without Kick.",
        "rationale": "No playlist title explicitly names Secret of the Haunted Books; this trick name follows the existing Kick-or-MOVELESS rule.",
        "confidence": "low",
    },

    # Hazy Maze Cave
    "Hazy Maze Cave Upper Red Coin Area with Wall Kick Only": {
        "name": "logic_hmc_upper_red_coin_area_wall_kick",
        "tags": ("Hazy Maze Cave", "Coins", "Movement"),
        "affected_rules": (
            ("Hazy Maze Cave - Red Coin Area", "CHECKERBOARD_PLATFORMS & MOVELESS & WK"),
            ("Hazy Maze Cave coin logic", "allows_moveless and Wall Kick for upper red coin area platform coins"),
        ),
        "tooltip": "Allows the HMC upper red coin area route and its platform coins with Checkerboard Platforms and Wall Kick.",
        "rationale": "The playlist has HMC - Only Wall Kick - Elevate for 8 Red Coins. User clarification says the platform coin route is the same upper red coin area trick.",
        "confidence": "high",
    },
    "Hazy Maze Cave Pit Islands with Wall Kick": {
        "name": "logic_hmc_pit_islands_wall_kick",
        "tags": ("Hazy Maze Cave", "Movement"),
        "affected_rules": (
            ("Hazy Maze Cave - Pit Islands", "MOVELESS & WK & TJ/LJ"),
            ("Hazy Maze Cave - Pit Islands", "MOVELESS & WK+SF+LG"),
        ),
        "tooltip": "Allows reaching HMC pit islands using Wall Kick-based movement routes.",
        "rationale": "The playlist has several A-Maze-Ing Emergency Exit and 1-Up Block above Pit routes using Wall Kick with other movement. The exact grouping is inferred from the current pit island rule.",
        "confidence": "medium",
    },
    "Hazy Maze Cave Metal-Head Mario without Metal Cap": {
        "name": "logic_hmc_metal_head_capless",
        "tags": ("Hazy Maze Cave", "Capless"),
        "affected_rules": (
            ("Hazy Maze Cave - Metal-Head Mario Can Move!", "CAPLESS & LJ+TJ"),
            ("Hazy Maze Cave coin logic", "allows_capless and Triple Jump for 3 coins"),
        ),
        "tooltip": "Allows Metal-Head Mario Can Move and related coins without Metal Cap using movement.",
        "rationale": "The playlist has HMC - Only Long Jump - No Metal Cap, Only Wall Kick - No Metal Cap, and Only Triple Jump - No Metal Cap videos. The current location rule specifically uses Long Jump + Triple Jump.",
        "confidence": "medium",
    },
    "Hazy Maze Cave Metal-Head Mario without Metal Cap or Movement Items": {
        "name": "logic_hmc_metal_head_capless_no_movement",
        "tags": ("Hazy Maze Cave", "Capless", "Movement"),
        "affected_rules": (
            ("Hazy Maze Cave - Metal-Head Mario Can Move!", "CAPLESS & MOVELESS & LJ/TJ/WK"),
        ),
        "tooltip": "Allows Metal-Head Mario Can Move without Metal Cap using a minimal movement-item route.",
        "rationale": "The playlist shows several non-metal-cap Metal-Head Mario routes. The exact CAPLESS+MOVELESS branch is inferred from current logic.",
        "confidence": "medium",
    },
    # Shifting Sand Land
    "Shifting Sand Land Pillars without Wing Cap": {
        "name": "logic_ssl_pillars_capless",
        "tags": ("Shifting Sand Land", "Capless", "Movement"),
        "affected_rules": (
            ("Shifting Sand Land - Stand Tall on the Four Pillars", "SSL_PYRAMID_ELEVATOR & TJ/SF/BF & CAPLESS"),
        ),
        "tooltip": "Allows Stand Tall on the Four Pillars without Wing Cap using Pyramid Elevator and movement.",
        "rationale": "The playlist has SSL - Only Triple Jump/Side Flip/Backflip - Stand Tall on the Four Pillars, matching the capless movement branch.",
        "confidence": "high",
    },
    "Shifting Sand Land Pillars without Movement Items": {
        "name": "logic_ssl_pillars_no_movement",
        "tags": ("Shifting Sand Land", "Movement"),
        "affected_rules": (
            ("Shifting Sand Land - Stand Tall on the Four Pillars", "MOVELESS & LG/KK"),
        ),
        "tooltip": "Allows Stand Tall on the Four Pillars with Ledge Grab or Kick as the only required move.",
        "rationale": "The playlist has SSL - No Movement - Stand Tall on the Four Pillars. The Ledge Grab/Kick detail comes from current logic.",
        "confidence": "high",
    },
    "Shifting Sand Land Free Flying without Wing Cap": {
        "name": "logic_ssl_free_flying_capless",
        "tags": ("Shifting Sand Land", "Capless", "Movement"),
        "affected_rules": (
            ("Shifting Sand Land - Free Flying for 8 Red Coins", "TJ/SF/BF & CAPLESS"),
        ),
        "tooltip": "Allows Free Flying for 8 Red Coins without Wing Cap using movement.",
        "rationale": "The playlist has SSL - No Movement - Free Flying for 8 Red Coins; the non-Wing movement alternatives are inferred from current logic.",
        "confidence": "medium",
    },
    "Shifting Sand Land Free Flying without Wing Cap or Movement Items": {
        "name": "logic_ssl_free_flying_capless_no_movement",
        "tags": ("Shifting Sand Land", "Capless", "Movement"),
        "affected_rules": (
            ("Shifting Sand Land - Free Flying for 8 Red Coins", "MOVELESS & CAPLESS"),
        ),
        "tooltip": "Allows Free Flying for 8 Red Coins without Wing Cap and without movement items.",
        "rationale": "The playlist has SSL - No Movement - Free Flying for 8 Red Coins, matching the current MOVELESS & CAPLESS branch.",
        "confidence": "high",
    },

    # Dire, Dire Docks
    "Dire Dire Docks Through the Jet Stream without Metal Cap": {
        "name": "logic_ddd_jet_stream_capless",
        "tags": ("Dire, Dire Docks", "Capless"),
        "affected_rules": (
            ("Dire, Dire Docks - Through the Jet Stream", "CAPLESS"),
        ),
        "tooltip": "Allows Through the Jet Stream without Metal Cap.",
        "rationale": "The playlist has DDD - No Moveset - No Metal Cap - Through the Jet Stream, directly matching the capless branch.",
        "confidence": "high",
    },
    "Board Bowser's Sub With Triple Jump": {
        "name": "logic_ddd_board_bowsers_sub_triple_jump",
        "tags": ("Dire, Dire Docks", "Movement", "Purple Switches"),
        "affected_rules": (
            ("Dire, Dire Docks - Board Bowser's Sub", "TJ & MOVELESS & DDD_BOWSER_SUB"),
        ),
        "tooltip": "Triple Jump up the back of the Sub without Purple Switches.",
        "rationale": "User-specified trick for the Board Bowser's Sub Triple Jump route. The route bypasses Purple Switches but still requires the Bowser's Sub feature item.",
        "confidence": "high",
    },

    "Wet-Dry World Top without Movement Items": {
        "name": "logic_wdw_top_no_movement",
        "tags": ("Wet-Dry World", "Movement"),
        "affected_rules": (
            ("Wet-Dry World - Top", "MOVELESS"),
            ("Wet-Dry World coin logic", "allows_moveless for the top route"),
        ),
        "tooltip": "Allows reaching Top o' the Town without movement items.",
        "rationale": "The playlist has WDW - No Movement - No Cannon - Top o' the Town, matching the current top route.",
        "confidence": "high",
    },
    "Wet-Dry World Top Platforms to Express Elevator without Movement Items": {
        "name": "logic_wdw_top_platforms_to_express_elevator_no_movement",
        "tags": ("Wet-Dry World", "Movement"),
        "affected_rules": (
            ("Wet-Dry World - Top of the Express Elevator",
             "WK/TJ/SF/BF/MOVELESS & LJ/TJ/LG/MOVELESS"),
        ),
        "tooltip": "Allows jumping down from the top platforms to the top of the express elevator without movement items.",
        "rationale": "This models the tight running-speed jump from the upper platforms down to the top of the express elevator.",
        "confidence": "high",
    },
    "Wet-Dry World Express Elevator to Top without Movement Items": {
        "name": "logic_wdw_express_elevator_to_top_no_movement",
        "tags": ("Wet-Dry World", "Movement"),
        "affected_rules": (
            ("Wet-Dry World - Top", "{Wet-Dry World - Top of the Express Elevator} & MOVELESS"),
        ),
        "tooltip": "Allows jumping from the top of the express elevator to Top o' the Town without movement items.",
        "rationale": "This models the tight running-speed jump from the top of the express elevator back to the upper platform area.",
        "confidence": "high",
    },
    "Wet-Dry World Downtown from Top with Triple Jump and Dive": {
        "name": "logic_wdw_downtown_from_top_triple_jump_dive",
        "tags": ("Wet-Dry World", "Movement", "Downtown"),
        "affected_rules": (
            ("Wet-Dry World - Downtown", "{Wet-Dry World - Top} & MOVELESS & TJ+DV"),
            ("Wet-Dry World coin logic", "route_has_top and allows_moveless and Triple Jump and Dive"),
        ),
        "tooltip": "Allows reaching downtown from the top route with Triple Jump and Dive.",
        "rationale": "The playlist has several Go to Town for Red Coins videos and WDW - No Movement - No Cannon - 100 Coin Star. The exact top-to-downtown route is inferred from current logic.",
        "confidence": "medium",
    },
    "Wet-Dry World Go to Town with Triple Jump": {
        "name": "logic_wdw_go_to_town_triple_jump",
        "tags": ("Wet-Dry World", "Movement", "Downtown"),
        "affected_rules": (
            ("Wet-Dry World - Go to Town for Red Coins", "WDW_WATER_LEVEL_DIAMOND & MOVELESS & TJ"),
        ),
        "tooltip": "Allows Go to Town for Red Coins with Water Level Diamond and Triple Jump.",
        "rationale": "The playlist has WDW - Only Triple Jump - Go to Town for Red Coins, directly matching this route.",
        "confidence": "high",
    },
    "Wet-Dry World Quick Race with Triple Jump": {
        "name": "logic_wdw_quick_race_triple_jump",
        "tags": ("Wet-Dry World", "Movement", "Vanish Cap", "Downtown"),
        "affected_rules": (
            ("Wet-Dry World - Quick Race Through Downtown!", "WDW_WATER_LEVEL_DIAMOND & MOVELESS & VC & TJ"),
        ),
        "tooltip": "Allows Quick Race Through Downtown with Water Level Diamond, Vanish Cap, and Triple Jump.",
        "rationale": "The playlist has WDW - Only Triple Jump - Vanish Cap - No Cannon - Quick Race Through Downtown!, matching this route.",
        "confidence": "high",
    },
    "Wet-Dry World Quick Race with Jump and Kick": {
        "name": "logic_wdw_quick_race_jump_kick",
        "tags": ("Wet-Dry World", "Movement", "Downtown"),
        "affected_rules": (
            ("Wet-Dry World - Quick Race Through Downtown!", "WDW_WATER_LEVEL_DIAMOND & MOVELESS & DJ/SF/BF & KK"),
        ),
        "tooltip": "Allows Quick Race Through Downtown with a Double Jump, Side Flip, or Backflip plus Kick route.",
        "rationale": "The playlist has Only Double Jump, Only Side Flip or Backflip, and Only Long Jump & Kick quick race videos. The exact DJ/SF/BF + Kick route comes from current logic.",
        "confidence": "high",
    },

    # Tall, Tall Mountain
    "Tall Tall Mountain Top with Triple Jump": {
        "name": "logic_ttm_top_triple_jump",
        "tags": ("Tall, Tall Mountain", "Movement"),
        "affected_rules": (
            ("Tall, Tall Mountain - Top", "MOVELESS & TJ"),
        ),
        "tooltip": "Allows reaching the top of Tall, Tall Mountain with Triple Jump.",
        "rationale": "The playlist has TTM - Only Triple Jump - Scale the Mountain, matching the current branch.",
        "confidence": "high",
    },
    "Tall Tall Mountain Top with Wall Kick": {
        "name": "logic_ttm_top_wall_kick",
        "tags": ("Tall, Tall Mountain", "Movement"),
        "affected_rules": (
            ("Tall, Tall Mountain - Top", "MOVELESS & WK & SF/LG"),
        ),
        "tooltip": "Allows reaching the top of Tall, Tall Mountain using Wall Kick plus Side Flip or Ledge Grab.",
        "rationale": "The playlist has TTM - No Movement - Scale the Mountain, while this specific Wall Kick branch is inferred from current logic.",
        "confidence": "medium",
    },
    "Tall Tall Mountain Top with Kick or Dive": {
        "name": "logic_ttm_top_kick_or_dive",
        "tags": ("Tall, Tall Mountain", "Movement"),
        "affected_rules": (
            ("Tall, Tall Mountain - Top", "MOVELESS & KK/DV"),
        ),
        "tooltip": "Allows reaching the top of Tall, Tall Mountain with Kick or Dive.",
        "rationale": "The playlist has TTM - Only Kick - Scale the Mountain and No Movement - Scale the Mountain. Dive is inferred from the current rule branch.",
        "confidence": "high",
    },
    "Tall Tall Mountain Lonely Mushroom without Cannon": {
        "name": "logic_ttm_lonely_mushroom_cannonless",
        "tags": ("Tall, Tall Mountain", "Cannonless", "Movement"),
        "affected_rules": (
            ("Tall, Tall Mountain - Blast to the Lonely Mushroom", "CANNLESS & LJ"),
        ),
        "tooltip": "Allows Blast to the Lonely Mushroom without the cannon using Long Jump.",
        "rationale": "The playlist has TTM - No Movement - No Cannon - Blast to the Lonely Mushroom; the Long Jump branch is inferred from current logic.",
        "confidence": "medium",
    },
    "Tall Tall Mountain Lonely Mushroom without Cannon or Movement Items": {
        "name": "logic_ttm_lonely_mushroom_cannonless_no_movement",
        "tags": ("Tall, Tall Mountain", "Cannonless", "Movement"),
        "affected_rules": (
            ("Tall, Tall Mountain - Blast to the Lonely Mushroom", "MOVELESS & CANNLESS"),
        ),
        "tooltip": "Allows Blast to the Lonely Mushroom without cannon access or movement items.",
        "rationale": "The playlist has TTM - No Movement - No Cannon - Blast to the Lonely Mushroom, matching this branch.",
        "confidence": "high",
    },
    "Tall Tall Mountain Coins without Climb": {
        "name": "logic_ttm_coins_without_climb",
        "tags": ("Tall, Tall Mountain", "Coins", "Movement"),
        "affected_rules": (
            ("Tall, Tall Mountain coin logic", "allows_moveless for 5 climb-or-moveless coins"),
        ),
        "tooltip": "Counts the five TTM coins that normally require Climb.",
        "rationale": "This is represented in Python coin logic. The playlist has TTM 100 Coin Star videos with Only Triple Jump, Only Kick, and No Movement.",
        "confidence": "medium",
    },

    # Tiny-Huge Island
    "Tiny-Huge Island Cannon Tree without Cannon": {
        "name": "logic_thi_cannon_tree_cannonless",
        "tags": ("Tiny-Huge Island", "Cannonless", "1-Up"),
        "affected_rules": (
            ("Tiny-Huge Island - Cannon Tree 1-Up", "CANNLESS"),
            ("Tiny-Huge Island - Red Coin Bridge Tree 1-Up", "CANNLESS"),
        ),
        "tooltip": "Allows the cannon tree 1-Ups without cannon access.",
        "rationale": "No copied playlist title explicitly names the cannon tree 1-Ups. The route is inferred from the current Cannon-or-CANNLESS rules.",
        "confidence": "low",
    },

    # Rainbow Ride
    "Rainbow Ride Bob-omb Buddy with Ledge Grab": {
        "name": "logic_rr_buddy_ledge_grab",
        "tags": ("Rainbow Ride", "Movement"),
        "affected_rules": (
            ("Rainbow Ride - Bob-omb Buddy", "MOVELESS & LG"),
        ),
        "tooltip": "Allows the Rainbow Ride Bob-omb Buddy with Ledge Grab.",
        "rationale": "The playlist has RR - Only Ledge Grab - Bob-omb Buddy, directly matching this route.",
        "confidence": "high",
    },
    "Rainbow Ride Swingin' in the Breeze without Movement Items": {
        "name": "logic_rr_swingin_no_movement",
        "tags": ("Rainbow Ride", "Movement"),
        "affected_rules": (
            ("Rainbow Ride - Swingin' in the Breeze", "MOVELESS"),
        ),
        "tooltip": "Allows Swingin' in the Breeze without movement items.",
        "rationale": "The playlist has RR - No Movement - Swingin' in the Breeze, directly matching the current branch.",
        "confidence": "high",
    },
    "Rainbow Ride Tricky Triangles without Movement Items": {
        "name": "logic_rr_tricky_triangles_no_movement",
        "tags": ("Rainbow Ride", "Movement", "Purple Switches"),
        "affected_rules": (
            ("Rainbow Ride - Tricky Triangles!", "PURPLE_SWITCHES & MOVELESS"),
            ("Rainbow Ride - Tricky Triangles 1-Up", "PURPLE_SWITCHES & MOVELESS"),
        ),
        "tooltip": "Allows Tricky Triangles and its 1-Up with Purple Switches but without movement items.",
        "rationale": "The playlist has RR - No Movement - Tricky Triangles!, matching the current branches.",
        "confidence": "high",
    },
    "Rainbow Ride Initial Coins without Carpets": {
        "name": "logic_rr_initial_coins_without_carpets",
        "tags": ("Rainbow Ride", "Coins", "Movement"),
        "affected_rules": (
            ("Rainbow Ride coin logic", "allows_moveless and Long Jump and Triple Jump and Ledge Grab for 8 initial coins"),
        ),
        "tooltip": "Counts the eight RR coins normally covered by carpet access using Long Jump, Triple Jump, and Ledge Grab.",
        "rationale": "This is represented in Python coin logic. The playlist has RR - Only Long Jump - 100 Coin Star and RR - No Movement - 100 Coin Star, but not this exact coin subset.",
        "confidence": "medium",
    },

    # Cap switch and secret stages
    "Cavern of the Metal Cap Red Coins without Metal Cap": {
        "name": "logic_cotmc_red_coins_capless",
        "tags": ("Cavern of the Metal Cap", "Capless"),
        "affected_rules": (
            ("Cavern of the Metal Cap - Red Coins", "CAPLESS"),
            ("Cavern of the Metal Cap coin logic", "allows_capless for 16 coins"),
        ),
        "tooltip": "Allows Cavern of the Metal Cap red coins and metal-cap coins without Metal Cap.",
        "rationale": "The playlist has CotMC - No Metal Cap - Red Coins, directly matching this trick.",
        "confidence": "high",
    },
    "Vanish Cap Under the Moat Switch without Movement Items": {
        "name": "logic_vcutm_switch_no_movement",
        "tags": ("Vanish Cap Under the Moat", "Movement"),
        "affected_rules": (
            ("Vanish Cap Under the Moat - Switch", "CHECKERBOARD_PLATFORMS & MOVELESS"),
        ),
        "tooltip": "Allows the Vanish Cap switch with Checkerboard Platforms and no movement items.",
        "rationale": "The playlist has VCutM - No Movement - Switch, directly matching this branch.",
        "confidence": "high",
    },
    "Vanish Cap Under the Moat Red Coins without Vanish Cap": {
        "name": "logic_vcutm_red_coins_capless",
        "tags": ("Vanish Cap Under the Moat", "Capless", "Movement"),
        "affected_rules": (
            ("Vanish Cap Under the Moat - Red Coins", "CHECKERBOARD_PLATFORMS & CAPLESS & WK"),
            ("Vanish Cap Under the Moat - Red Coin Platform 1-Up", "CHECKERBOARD_PLATFORMS & CAPLESS & WK"),
        ),
        "tooltip": "Allows VCutM red coins and the red coin platform 1-Up without Vanish Cap using Wall Kick.",
        "rationale": "The playlist has VCotM - No Movement - Vanish Cap - Red Coins and VCutM - Only Wall Kick - Red Coins. The capless Wall Kick branch comes from current logic.",
        "confidence": "medium",
    },
    "Bowser in the Dark World Purple Switch Bypass": {
        "name": "logic_bitdw_purple_switch_bypass",
        "tags": ("Bowser in the Dark World", "Movement", "Purple Switches"),
        "affected_rules": (
            ("Bowser in the Dark World - Red Coins", "TJ+MOVELESS"),
            ("Bowser in the Dark World - Key", "TJ+MOVELESS"),
        ),
        "tooltip": "Allows the end-of-stage purple switch obstacle in Bowser in the Dark World to be bypassed with Triple Jump.",
        "rationale": "This came from user correction rather than the copied playlist. It replaces the current Purple Switches-or-Triple Jump MOVELESS branch.",
        "confidence": "high",
    },
    "Wing Mario Over the Rainbow Bob-omb Buddy without Wing Cap": {
        "name": "logic_wmotr_buddy_capless_long_jump",
        "tags": ("Wing Mario Over the Rainbow", "Capless", "Movement"),
        "affected_rules": (
            ("Wing Mario Over the Rainbow - Bob-omb Buddy Platform", "LJ+CAPLESS"),
        ),
        "tooltip": "Allows the WMOTR Bob-omb Buddy platform route without Wing Cap using Long Jump.",
        "rationale": "The playlist has WMotR - Only Long Jump - Bob-omb Buddy, matching the current capless Long Jump platform branch.",
        "confidence": "high",
    },

    # Bowser in the Sky
    "Bowser in the Sky Chuckya without Movement Items": {
        "name": "logic_bits_chuckya_no_movement",
        "tags": ("Bowser in the Sky", "Movement"),
        "affected_rules": (
            ("Bowser in the Sky - Chuckya", "MOVELESS"),
        ),
        "tooltip": "Allows reaching the Bowser in the Sky Chuckya region without movement items.",
        "rationale": "The playlist has BitS - Only Kick & Climb, Only Dive & Climb, Only Wall Kick & Climb, and Only Climb videos. The current rule's MOVELESS branch has no extra action requirement, so the exact route is inferred.",
        "confidence": "low",
    },
    "Bowser in the Sky Arrow Ride without Purple Switches": {
        "name": "logic_bits_arrow_ride_no_purple_switch",
        "tags": ("Bowser in the Sky", "Movement", "Purple Switches"),
        "affected_rules": (
            ("Bowser in the Sky - Arrow Ride", "MOVELESS"),
        ),
        "tooltip": "Allows reaching the Bowser in the Sky arrow ride region without Purple Switches.",
        "rationale": "The playlist has several BitS minimal movement videos, but not a title naming the arrow ride. The trick name follows the current Purple Switches-or-MOVELESS rule.",
        "confidence": "low",
    },
    "Bowser in the Sky Top without Climb": {
        "name": "logic_bits_top_without_climb",
        "tags": ("Bowser in the Sky", "Movement"),
        "affected_rules": (
            ("Bowser in the Sky - Top", "MOVELESS & TJ+WK+LG"),
        ),
        "tooltip": "Allows reaching the top of Bowser in the Sky without Climb using Triple Jump, Wall Kick, and Ledge Grab.",
        "rationale": "The playlist has BitS - Only Triple Jump & Wall Kick and related red coin videos. The added Ledge Grab requirement is from current logic.",
        "confidence": "medium",
    },
}


normalized_name_tricks = {trick.casefold(): info for trick, info in known_logic_tricks.items()}
