"""Archipelago world for Playrooms (Two Pixels)."""
import math
from typing import Any, Callable, Dict, List

from BaseClasses import CollectionState, Item, ItemClassification as IC, Region, Tutorial
from Options import OptionError
from worlds.AutoWorld import WebWorld, World

from .data import (CATEGORY_PIT, CATEGORY_TOOL, CLOCKS, FINDS, KEY_BOARD, PIT_INDEX, PITS, ROOMS, SHOP, SKILLS,
                   SPARROWS, TOTAL_BALLS, VENTS, pit_location)
from .items import (ALL_VENTS, GAME, ITEM_GROUPS, ITEM_NAME_TO_ID, TRAPS, PlayroomsItem, classification, item_table,
                    skill_item)
from .locations import (LOCATION_GROUPS, LOCATION_NAME_TO_ID, PlayroomsLocation, location_table, room_pct_name,
                        room_pct_steps)
from .options import PlayroomsOptions, option_groups
from .tables import STARTER_SKILLS

PIT_CUMULATIVE = [sum(p[2] for p in PITS[:i + 1]) for i in range(len(PITS))]
BIG_ROOMS = {"Backroom", "Poolroom", "School", "Office"}
UNPLACED_ROOM_KEYS = [k[1] for k in KEY_BOARD]  # collectables we could not place need every key


class PlayroomsWeb(WebWorld):
    theme = "partyTime"
    option_groups = option_groups
    tutorials = [Tutorial("Multiworld Setup Guide", "Setting up Playrooms for Archipelago.", "English",
                          "setup_en.md", "setup/en", ["Playrooms AP"])]


class PlayroomsWorld(World):
    """
    Playrooms is a cozy-horror game about collecting hundreds of thousands of plastic balls,
    filling ball pits and spending your pay on tools and upgrades - until the lights go out.
    """
    game = GAME
    web = PlayroomsWeb()
    options_dataclass = PlayroomsOptions
    options: PlayroomsOptions
    item_name_to_id = ITEM_NAME_TO_ID
    location_name_to_id = LOCATION_NAME_TO_ID
    item_name_groups = ITEM_GROUPS
    location_name_groups = LOCATION_GROUPS
    origin_region_name = "Desk"

    # ------------------------------------------------------------------ setup
    def generate_early(self) -> None:
        scale = self.options.price_scale.value / 100
        self.price = lambda base: max(1, int(round(base * scale)))
        priced = [n for n, d in location_table.items() if d.price and self._location_enabled(n)]
        total = sum(self.price(location_table[n].price) for n in priced)
        if total > TOTAL_BALLS:
            raise OptionError(f"Playrooms: price_scale {self.options.price_scale.value}% makes all purchases cost "
                              f"{total:,} but the game only has {TOTAL_BALLS:,} balls. Lower price_scale.")
        # Money-aware logic: a purchase needs enough balls to also afford every cheaper purchase.
        self.money_needed: Dict[str, int] = {}
        running = 0
        for n in sorted(priced, key=lambda n: (self.price(location_table[n].price), location_table[n].id)):
            running += self.price(location_table[n].price)
            self.money_needed[n] = running
        self.room_steps = room_pct_steps(self.options.room_percent_step.value)
        self.robot_count = self.options.robot_vacuum_count.value

    def _location_enabled(self, name: str) -> bool:
        d = location_table[name]
        if d.kind == "room":
            return False  # handled by room_steps
        if d.kind == "sparrow":
            return bool(self.options.sparrowsanity)
        return True

    # ------------------------------------------------------------------ helpers
    def _room_access(self, room: str) -> Callable[[CollectionState], bool]:
        key = next(r[3] for r in ROOMS if r[1] == room)
        need_light = self.options.flashlight == self.options.flashlight.option_randomized and room != "Playroom"
        reqs = [x for x in (key, "Flashlight" if need_light else None) if x]
        return lambda state: state.has_all(reqs, self.player)

    def reachable_balls(self, state: CollectionState) -> int:
        return sum(r[2] for r in ROOMS if self._room_access(r[1])(state))

    def _tier(self, state: CollectionState, tier: int) -> bool:
        if self.options.logic_difficulty != self.options.logic_difficulty.option_easy or tier <= 0:
            return True
        p = self.player
        ok = state.has_any(("Push Broom", "Hand Vacuum"), p)
        if tier >= 2:
            ok = ok and state.has("Ball Vacuum", p) and state.has(skill_item("Big Pockets"), p, 2)
        if tier >= 3:
            ok = ok and state.has("Hand Vacuum", p) and state.has("Charging Station", p) \
                 and state.has("Robot Vacuum", p, min(2, self.robot_count))
        return ok

    @staticmethod
    def _tier_for_balls(n: int) -> int:
        if n > PIT_CUMULATIVE[6]:
            return 3
        if n > PIT_CUMULATIVE[4]:
            return 2
        if n > PIT_CUMULATIVE[3]:
            return 1
        return 0

    @property
    def starter_items(self) -> List[str]:
        names = {sk["id"]: sk["name"] for sk in SKILLS}
        return [skill_item(names[i]) for i in STARTER_SKILLS]

    def _pit_rule(self, i: int) -> Callable[[CollectionState], bool]:
        need = PIT_CUMULATIVE[i]
        tier = {4: 1, 5: 2, 6: 2, 7: 3}.get(i, 0)
        starters = self.starter_items
        return lambda state: state.has_all(starters, self.player) and self.reachable_balls(state) >= need \
            and self._tier(state, tier)

    def _money_rule(self, name: str) -> Callable[[CollectionState], bool]:
        need = self.money_needed[name]
        return lambda state: self.reachable_balls(state) >= need

    # ------------------------------------------------------------------ regions
    def create_regions(self) -> None:
        p = self.player
        desk = Region("Desk", p, self.multiworld)
        self.multiworld.regions.append(desk)
        regions = {}
        for _, disp, _, _ in ROOMS:
            reg = Region(disp, p, self.multiworld)
            self.multiworld.regions.append(reg)
            regions[disp] = reg
            desk.connect(reg, f"Desk -> {disp}", self._room_access(disp))
        late = Region("Late Game", p, self.multiworld)
        self.multiworld.regions.append(late)
        desk.connect(late, "Desk -> Late Game", lambda s: all(self._room_access(r[1])(s) for r in ROOMS))
        self.regions_by_name = regions

        def add(region: Region, name: str) -> PlayroomsLocation:
            loc = PlayroomsLocation(p, name, location_table[name].id, region)
            region.locations.append(loc)
            return loc

        for _, disp, _, _ in ROOMS:
            for pct in self.room_steps:
                add(regions[disp], room_pct_name(disp, pct))
        for name, d in location_table.items():
            if d.kind == "room" or not self._location_enabled(name):
                continue
            region = desk if d.room is None and d.kind not in ("find", "sparrow") else \
                regions.get(d.room, late if d.kind in ("find", "sparrow") else desk)
            add(region, name)

        # Goal event
        goal = PlayroomsLocation(p, "Goal", None, desk)
        desk.locations.append(goal)
        goal.place_locked_item(PlayroomsItem("Victory", IC.progression, None, p))

    # ------------------------------------------------------------------ items
    def create_item(self, name: str) -> Item:
        return PlayroomsItem(name, classification(name), item_table[name].id, self.player)

    def create_items(self) -> None:
        pool: List[Item] = []
        for _, name, _, _ in KEY_BOARD:
            pool.append(self.create_item(name))
        if self.options.flashlight == self.options.flashlight.option_randomized:
            pool.append(self.create_item("Flashlight"))
        else:
            self.multiworld.push_precollected(self.create_item("Flashlight"))
        for name in ("Push Broom", "Hand Vacuum", "Scanner", "Coffee Machine", "Fruit Basket", "Sprint", "Crouch"):
            pool.append(self.create_item(name))
        pool += [self.create_item("Ball Vacuum") for _ in range(self.options.ball_vacuum_count.value)]
        pool += [self.create_item("Charging Station") for _ in range(self.options.charging_station_count.value)]
        pool += [self.create_item("Robot Vacuum") for _ in range(self.robot_count)]
        starters = set(self.starter_items) if self.options.start_with_hand_upgrades else set()
        for name in sorted(starters):
            self.multiworld.push_precollected(self.create_item(name))
        for s in SKILLS:
            copies = len(s["levels"]) - (1 if skill_item(s["name"]) in starters else 0)
            pool += [self.create_item(skill_item(s["name"])) for _ in range(copies)]
        for group in ("Ball Vents", "Day Clocks", "Furniture"):
            pool += [self.create_item(n) for n in sorted(ITEM_GROUPS[group])]

        slots = len(self.multiworld.get_unfilled_locations(self.player))
        if len(pool) > slots:
            # Too few locations (very large room_percent_step without sparrows): drop furniture first.
            drop = len(pool) - slots
            pool.sort(key=lambda i: (i.classification != IC.filler, i.name))
            if pool[drop - 1].classification != IC.filler:
                raise OptionError("Playrooms: not enough locations for the item pool; lower room_percent_step.")
            pool = pool[drop:]
        while len(pool) < slots:
            pool.append(self.create_item(self.get_filler_item_name()))
        self.multiworld.itempool += pool

    def get_filler_item_name(self) -> str:
        if self.random.randint(1, 100) <= self.options.trap_percentage.value:
            return self.random.choice(sorted(TRAPS))
        weights = {"Cash Bundle": self.options.cash_weight.value,
                   "Bonus Balls": self.options.bonus_balls_weight.value,
                   "Coffee Break": self.options.buff_weight.value / 2,
                   "Fruit Snack": self.options.buff_weight.value / 2,
                   "Ball Pick Up": self.options.ball_pick_up_weight.value}
        if not any(weights.values()):
            return "Cash Bundle"
        return self.random.choices(list(weights), list(weights.values()))[0]

    # ------------------------------------------------------------------ rules
    def set_rules(self) -> None:
        p = self.player
        mw = self.multiworld
        def set_(name: str, rule: Callable[[CollectionState], bool]) -> None:
            loc = mw.get_location(name, p)
            old = loc.access_rule
            loc.access_rule = lambda s, a=old, b=rule: a(s) and b(s)

        # Room % checks (easy tiers above 50%).
        easy = self.options.logic_difficulty == self.options.logic_difficulty.option_easy
        for _, disp, _, _ in ROOMS:
            for pct in self.room_steps:
                if easy and pct > 50 and (disp in BIG_ROOMS or disp == "Hotel"):
                    tools = ("Push Broom", "Hand Vacuum")
                    if disp == "Hotel":
                        set_(room_pct_name(disp, pct),
                             lambda s, t=tools: s.has_any(t, p) and s.has("Ball Vacuum", p))
                    else:
                        set_(room_pct_name(disp, pct), lambda s, t=tools: s.has_any(t, p))

        # Ball pits.
        for i in range(len(PITS)):
            set_(pit_location(i), self._pit_rule(i))

        def pit_full(gid: str) -> Callable[[CollectionState], bool]:
            return self._pit_rule(PIT_INDEX[gid])

        chains = []  # (previous purchase, next purchase) - the next one also needs everything the previous needs

        # Skills.
        for s in SKILLS:
            cat_tool = CATEGORY_TOOL.get(s["category"])
            cat_pit = CATEGORY_PIT.get(s["category"])
            for lv, (_, gate) in enumerate(s["levels"], 1):
                name = f"Skills: {s['name']} Level {lv}"
                reqs = [gate] if gate else []
                if cat_tool and cat_tool != "@any_vent":
                    reqs.append(cat_tool)
                set_(name, lambda st, r=reqs: st.has_all(r, p))
                if cat_tool == "@any_vent":
                    set_(name, lambda st: st.has_any(ALL_VENTS, p))
                if cat_pit:
                    set_(name, pit_full(cat_pit))
                for pre_id, pre_lv in s["prereq"]:
                    pre_name = next(x["name"] for x in SKILLS if x["id"] == pre_id)
                    set_(name, lambda st, it=skill_item(pre_name), c=pre_lv: st.has(it, p, c))
                if lv > 1:  # levels are bought in order
                    chains.append((f"Skills: {s['name']} Level {lv - 1}", name))

        # shop.exe
        for gid, item, prices, gates, req_item, pit_from in SHOP:
            for n in range(1, len(prices) + 1):
                name = f"Shop: {item}" if len(prices) == 1 else f"Shop: {item} #{n}"
                reqs = [x for x in (gates[n - 1], req_item) if x]
                set_(name, lambda st, r=reqs: st.has_all(r, p))
                if pit_from and n - 1 >= pit_from[0]:
                    set_(name, pit_full(pit_from[1]))
                if n > 1:
                    chains.append((f"Shop: {item} #{n - 1}", name))

        # Key board: every key can be bought at any time (only money gates it).

        # Collectables that could not be placed in a room.
        for name in [f"Find {n}" for _, n, r in FINDS if r is None] + \
                    ([f"Find Sparrow {g[-2:]}" for g, r in SPARROWS if r is None] if self.options.sparrowsanity else []):
            set_(name, lambda st: st.has_all(UNPLACED_ROOM_KEYS, p))

        # Money for everything that costs cash.
        for name in self.money_needed:
            set_(name, self._money_rule(name))

        # Chains are resolved last, in order, so each step inherits the full rule of the step before.
        for prev, nxt in chains:
            set_(nxt, mw.get_location(prev, p).access_rule)

        # Goal.
        goal = self.options.goal
        if goal in (goal.option_final_pit, goal.option_all_pits):
            goal_rule = self._pit_rule(len(PITS) - 1)
        elif goal == goal.option_pit_count:
            goal_rule = self._pit_rule(self.options.pits_required.value - 1)
        else:
            need = math.ceil(TOTAL_BALLS * self.options.ball_percentage.value / 100)
            tier = self._tier_for_balls(need)
            goal_rule = lambda s: self.reachable_balls(s) >= need and self._tier(s, tier)
        set_("Goal", goal_rule)
        mw.completion_condition[p] = lambda s: s.has("Victory", p)

    # ------------------------------------------------------------------ client data
    def fill_slot_data(self) -> Dict[str, Any]:
        enabled = {loc.name for loc in self.multiworld.get_locations(self.player) if loc.address is not None}
        return {
            **self.options.as_dict("goal", "pits_required", "ball_percentage", "room_percent_step",
                                   "logic_difficulty", "flashlight", "sparrowsanity", "price_scale", "game_mode",
                                   "death_link"),
            "goal_balls": math.ceil(TOTAL_BALLS * self.options.ball_percentage.value / 100),
            "room_steps": self.room_steps,
            # game identifier -> AP location id, only for locations that exist in this seed
            "locations": {location_table[n].game_ref: location_table[n].id for n in sorted(enabled)},
            # AP item id -> game action
            "items": {str(d.id): d.game_ref for d in item_table.values()},
        }
