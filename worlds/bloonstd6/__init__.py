import logging
import math
from BaseClasses import Item, ItemClassification, Region
from Utils import visualize_regions
from worlds.AutoWorld import WebWorld, World

from typing import Any, ClassVar, Dict, List, Set, Type
from Options import OptionError, PerGameCommonOptions
from worlds.generic.Rules import add_rule, set_rule

from .Options import BloonsTD6Options, KnowledgeMode, btd6_option_groups
from .Rules import set_map_rules, set_round_rule, max_reachable_round, has_economy, STARTING_DAMAGE_TOWERS
from .Locations import BTD6Hero, BTD6Knowledge, BTD6Map, BTD6Medal, BloonsLocations
from .Items import (
    BTD6CategoryUnlock,
    BTD6FillerItem,
    BTD6HeroUnlock,
    BTD6KnowledgeUnlock,
    BTD6PathUnlock,
    BTD6ProgressiveKnowledge,
    BTD6ProgressivePrices,
    BTD6ProgressiveStartingCash,
    BTD6MapUnlock,
    BTD6MedalItem,
    BTD6MonkeyUnlock,
    BTD6TrapItem,
    BloonsItems,
)
from .Utils import Shared

DIFFICULTY_NAMES = ["Beginner", "Intermediate", "Advanced", "Expert"]

class BTD6Web(WebWorld):
    option_groups = btd6_option_groups


class BTD6World(World):
    """
    Bloons TD6 is a tower defense game about Monkeys trying to defend themselves against the Balloon onslaught.
    Play a random assortment of maps to collect medals until you can complete the goal map.
    """

    # World Options
    game = "Bloons TD6"
    web = BTD6Web()
    options_dataclass: ClassVar[Type[PerGameCommonOptions]] = BloonsTD6Options
    options: BloonsTD6Options

    # UT Yaml-less flag
    ut_can_gen_without_yaml = True

    bloonsMapData = BloonsLocations()
    bloonsItemData = BloonsItems()

    item_name_to_id = {name: code for name, code in bloonsItemData.items.items()}
    location_name_to_id = {name: code for name, code in bloonsMapData.locations.items()}

    item_name_groups = bloonsItemData.auto_item_groups
    location_name_groups = bloonsMapData.auto_location_groups

    @staticmethod
    def _resolve_map_ids(names) -> Set[str]:
        """Turn option display names into internal map IDs, dropping anything unknown."""
        return {
            resolved for name in names
            if (resolved := BloonsLocations.resolve_map_name(name)) is not None
        }

    def _blacklisted_map_ids(self) -> Set[str]:
        return self._resolve_map_ids(self.options.map_blacklist.value)

    def _whitelisted_map_ids(self) -> Set[str]:
        return self._resolve_map_ids(self.options.map_whitelist.value)

    def _validate_map_options(self) -> None:
        """Fail generation with a readable message when the map options can't build a world.

        Covers the difficulty range being inverted and the blacklist removing so many maps
        that there aren't enough left for the starting maps and the goal map."""
        player = self.player_name
        min_diff = self.options.min_map_diff.value
        max_diff = self.options.max_map_diff.value
        starting_count = self.options.starting_map_count.value

        if min_diff > max_diff:
            raise OptionError(
                f"Bloons TD6: {player} has Minimum Map Difficulty ({DIFFICULTY_NAMES[min_diff]}) set above "
                f"Maximum Map Difficulty ({DIFFICULTY_NAMES[max_diff]}), so no maps can be selected. "
                f"Minimum Map Difficulty must be at most Maximum Map Difficulty."
            )

        in_range = self.bloonsMapData.get_maps(min_diff, max_diff)
        blacklist_ids = self._blacklisted_map_ids()
        eligible = [m for m in in_range if m not in blacklist_ids]
        blocked = len(in_range) - len(eligible)
        difficulty_text = (
            DIFFICULTY_NAMES[min_diff] if min_diff == max_diff
            else f"{DIFFICULTY_NAMES[min_diff]}-{DIFFICULTY_NAMES[max_diff]}"
        )

        needed = starting_count + 1
        if self.options.goal.value >= 1:
            boss_in_range = self.bloonsMapData.get_maps(0, min(max_diff, 1))
            boss_eligible = [m for m in boss_in_range if m not in blacklist_ids]
            if not boss_eligible:
                goal_name = "Elite Boss" if self.options.goal.value == 2 else "Boss"
                raise OptionError(
                    f"Bloons TD6: {player} has the {goal_name} goal, which needs a Beginner or Intermediate "
                    f"map for the boss event, but the Map Blacklist removes all "
                    f"{len(boss_in_range)} of them. Remove some Beginner/Intermediate maps from the Map "
                    f"Blacklist or choose the Default goal."
                )
            needed = starting_count + (1 if set(boss_eligible) & set(eligible) else 0)

        if len(eligible) < needed:
            raise OptionError(
                f"Bloons TD6: {player} has only {len(eligible)} selectable map(s) "
                f"({difficulty_text} difficulty; {blocked} of {len(in_range)} removed by the Map Blacklist) "
                f"but needs at least {needed} ({starting_count} starting map(s)"
                f"{' plus the goal map' if needed > starting_count else ''}). "
                f"Shorten the Map Blacklist, widen the Min/Max Map Difficulty range, "
                f"or lower Starting Map Count."
            )

        requested = starting_count + self.options.total_maps.value
        if len(eligible) < requested:
            logging.warning(
                f"Bloons TD6: {player} asked for {requested} maps ({starting_count} starting + "
                f"{self.options.total_maps.value} unlockable) but only {len(eligible)} are selectable "
                f"({difficulty_text} difficulty; {blocked} of {len(in_range)} removed by the Map Blacklist). "
                f"Generating with {len(eligible)} maps instead."
            )

        dropped_whitelist = sorted(
            BloonsLocations.id_to_display_name.get(m, m)
            for m in self._whitelisted_map_ids()
            if m not in eligible
        )
        if dropped_whitelist:
            logging.warning(
                f"Bloons TD6: {player} whitelisted map(s) {', '.join(dropped_whitelist)}, which are "
                f"blacklisted or outside the {difficulty_text} difficulty range and will be ignored."
            )

    def _round_check_rounds(self) -> Set[int]:
        """The rounds Round Sanity and Custom Round Checks ask for, before per-map capping."""
        rounds: Set[int] = set()
        interval = self.options.round_sanity.value
        if interval > 0:
            r = interval
            while r <= 100:
                rounds.add(r)
                r += interval
        for r_str in self.options.custom_round_checks.value:
            try:
                rounds.add(int(r_str))
            except ValueError:
                pass
        return rounds

    @property
    def knowledge_mode(self) -> int:
        return self.options.knowledge_mode.value

    def _knowledge_classification(self) -> ItemClassification:
        if self.knowledge_mode == KnowledgeMode.option_unlock_checks:
            return ItemClassification.progression
        return ItemClassification.useful

    def _count_locations(self) -> int:
        """Number of locations create_regions will produce for the chosen options."""
        round_checks = self._round_check_rounds()
        total = 0
        for name in self.starting_maps + self.included_maps:
            total += 1 + len(self.map_modes.get(name, []))
            map_max_round = max_reachable_round(self, name)
            total += sum(1 for r in round_checks if r <= map_max_round)
        total += len(Shared.heroIDs)
        total += max(0, self.options.max_level.value - 1)
        if self.options.pop_tier_checks.value:
            total += 3 * sum(
                1 for monkey in self.bloonsItemData.monkeyIDs
                if f"{monkey}-Tier3" in self.bloonsMapData.locations
            )
        if self.knowledge_mode == KnowledgeMode.option_unlock_checks:
            total += len(Shared.knowledgeIDs)
        return total

    def _count_required_items(self) -> Dict[str, int]:
        """Items create_items must place, by source. Filler makes up any remainder."""
        counts = {
            "map unlocks": len(self.included_maps),
            "medals": self.options.total_medals.value,
            "monkeys": (
                len(self.remaining_categories) if self.options.category_lock.value
                else len(self.remaining_monkeys)
            ),
            "heroes": len(self.available_heroes),
        }
        if self.options.progressive_prices.value:
            counts["progressive prices"] = 3
        if self.options.progressive_starting_cash.value:
            counts["progressive starting cash"] = self.options.progressive_starting_cash.value
        if self.options.upgrade_sanity.value:
            counts["upgrade paths"] = len(self.bloonsItemData.monkeyIDs) * len(Shared.pathNames)
        counts["knowledge"] = (
            7 if self.knowledge_mode == KnowledgeMode.option_progressive else len(Shared.knowledgeIDs)
        )
        return counts

    def _validate_pool_fits(self) -> None:
        """Fail generation when the required items can't fit in the generated locations.

        Nothing else catches this: create_items only pads the pool with filler when
        there is room to spare, so an oversized pool surfaces much later as an
        unactionable "Not enough locations for progression items" fill error."""
        locations = self._count_locations()
        counts = self._count_required_items()
        items = sum(counts.values())
        if items <= locations:
            return

        breakdown = ", ".join(f"{n} {label}" for label, n in counts.items() if n)
        raise OptionError(
            f"Bloons TD6: {self.player_name} needs {items} items ({breakdown}) but these options "
            f"only produce {locations} locations, leaving {items - locations} item(s) with nowhere "
            f"to go. Add locations (raise Total Map Count, Modes Per Map or Maximum Level, lower "
            f"Round Sanity for more round checks per map, or enable Pop Tier Checks), or shrink the "
            f"item pool (lower Total Medals, set Knowledge Mode to Progressive, or turn off Upgrade Sanity)."
        )

    def _apply_map_filters(self, maps: List[str]) -> List[str]:
        """Apply whitelist and blacklist options to a map list.
        Blacklisted maps are removed. Whitelisted maps are moved to the end so they
        are popped first and guaranteed into the pool before random maps fill remaining slots."""
        blacklist_ids = self._blacklisted_map_ids()
        whitelist_ids = self._whitelisted_map_ids()
        if blacklist_ids:
            maps = [m for m in maps if m not in blacklist_ids]
        if whitelist_ids:
            guaranteed = [m for m in maps if m in whitelist_ids]
            rest = [m for m in maps if m not in whitelist_ids]
            maps = rest + guaranteed
        return maps

    def generate_early(self) -> None:
        ## Initialize per-player instances of variables:
        self.starting_maps: List[str] = []
        self.included_maps: List[str] = []

        self.starting_monkeys: List[str] = []
        self.remaining_monkeys: List[str] = []
        self.remaining_categories: List[str] = []
        self.starting_category: str = ""

        self.starting_hero: str = ""
        self.available_heroes: List[str] = []

        passthrough = getattr(self.multiworld, "re_gen_passthrough", {}).get("Bloons TD6", {})
        if passthrough:
            self._load_from_passthrough(passthrough)
            return

        self._validate_map_options()

        self.available_heroes = Shared.heroIDs.copy()
        self.random.shuffle(self.available_heroes)

        self.starting_hero = self.available_heroes.pop(0)
        self.multiworld.push_precollected(self.create_item(self.starting_hero))

        # Handle selection of maps for locations
        available_maps: List[str] = self.bloonsMapData.get_maps(
            self.options.min_map_diff.value, self.options.max_map_diff.value
        )
        self.random.shuffle(available_maps)
        available_maps = self._apply_map_filters(available_maps)

        # Select Victory Map
        # Boss/Elite Boss events only work on Beginner or Intermediate maps
        if self.options.goal.value >= 1:
            boss_eligible_maps = self.bloonsMapData.get_maps(
                0, min(self.options.max_map_diff.value, 1)
            )
            self.random.shuffle(boss_eligible_maps)
            boss_eligible_maps = self._apply_map_filters(boss_eligible_maps)
            self.victory_map_name = boss_eligible_maps[0]
            if self.victory_map_name in available_maps:
                available_maps.remove(self.victory_map_name)
        else:
            self.victory_map_name = available_maps.pop()

        # Select and initialize starting maps
        for _ in range(self.options.starting_map_count.value):
            self.starting_maps.append(available_maps.pop())

        for map in self.starting_maps:
            self.multiworld.push_precollected(self.create_item(map))

        # Select unlockable maps for item checks
        for _ in range(self.options.total_maps.value):
            if len(available_maps) == 0:
                break
            self.included_maps.append(available_maps.pop())

        ## Handle start of game initialization for monkey towers

        if self.options.category_lock.value:
            # Category Lock: start with one random category, other 3 are items
            categories = BloonsItems.category_names.copy()
            self.random.shuffle(categories)
            starting_category = categories.pop(0)

            # Precollect the category item itself as well as its towers.
            self.starting_category = starting_category
            self.multiworld.push_precollected(self.create_item(starting_category))
            for tower in BloonsItems.category_towers[starting_category]:
                self.multiworld.push_precollected(self.create_item(tower))
                self.starting_monkeys.append(tower)

            # Remaining categories become items
            self.remaining_categories = categories
            # No individual monkey items when category lock is on
        else:
            available_towers: List[str] = self.bloonsItemData.monkeyIDs.copy()

            chosen: List[str] = []
            # Sorted so the starting monkeys don't depend on set iteration order.
            for name in sorted(self.options.starting_monkey.value):
                resolved = BloonsItems.resolve_monkey_name(name)
                if resolved and resolved in available_towers and resolved not in chosen:
                    chosen.append(resolved)

            for monkey in chosen:
                available_towers.remove(monkey)
            self.starting_monkeys.extend(chosen)

            excluded_from_random: List[str] = []
            if self.options.upgrade_sanity.value:
                for monkey in ("DartMonkey", "WizardMonkey"):
                    if monkey in available_towers:
                        available_towers.remove(monkey)
                        excluded_from_random.append(monkey)

            self.random.shuffle(available_towers)

            if not chosen:
                damage_pool = [t for t in available_towers if t in STARTING_DAMAGE_TOWERS]
                first_monkey = self.random.choice(damage_pool)
                available_towers.remove(first_monkey)
                self.starting_monkeys.append(first_monkey)

            remaining_slots = max(0, self.options.num_start_monkey.value - len(self.starting_monkeys))
            for _ in range(remaining_slots):
                self.starting_monkeys.append(available_towers.pop())

            for monkey in self.starting_monkeys:
                self.multiworld.push_precollected(self.create_item(monkey))

            # Put the rest of the monkeys into storage for item generation
            self.remaining_monkeys.extend(available_towers)
            self.remaining_monkeys.extend(excluded_from_random)

        # Hardness order for determining the goal mode (hardest first)
        _HARDNESS_ORDER = [
            "Chimps", "Impoppable", "HalfCash", "AlternateBloonsRounds", "DoubleMoabHealth", "MagicOnly", "Hard",
            "Apopalypse", "MilitaryOnly", "Reverse", "Medium",
            "Deflation", "PrimaryOnly", "Easy",
        ]
        # Sort pool for deterministic random.sample regardless of set iteration order
        pool = sorted(self.options.mode_pool.value) or ["Easy", "Medium", "Hard", "Impoppable"]
        max_n = min(int(self.options.modes_per_map.value), len(pool))
        randomise_count = bool(self.options.random_mode_amount_per_map.value)
        self.map_modes: Dict[str, List[str]] = {}
        for map_name in self.starting_maps + self.included_maps:
            n = self.random.randint(1, max_n) if randomise_count else max_n
            self.map_modes[map_name] = self.random.sample(pool, n)
        self.goal_mode = next((m for m in _HARDNESS_ORDER if m in pool), "Easy")

        self._validate_pool_fits()

    def _load_from_passthrough(self, passthrough: Dict[str, Any]) -> None:
        """Restore generate_early state from slot data."""
        slot_options = passthrough.get("options", {})
        for opt_key, opt_value in slot_options.items():
            opt = getattr(self.options, opt_key, None)
            if opt is not None:
                try:
                    setattr(self.options, opt_key, opt.from_any(opt_value))
                except Exception:
                    pass

        self.victory_map_name = passthrough["victoryLocation"]
        self.starting_maps = list(passthrough["startingMaps"])
        self.included_maps = list(passthrough["includedMaps"])
        self.starting_monkeys = list(passthrough["startingMonkeys"])
        self.starting_hero = passthrough["startingHero"]
        self.available_heroes = list(passthrough["availableHeroes"])
        self.remaining_categories = list(passthrough.get("remainingCategories", []))
        self.map_modes = {k: list(v) for k, v in passthrough.get("mapModes", {}).items()}
        self.goal_mode = passthrough.get("goalMode", "Impoppable")
        # Remaining monkeys = all towers not chosen as starters
        self.remaining_monkeys = [
            t for t in self.bloonsItemData.monkeyIDs
            if t not in self.starting_monkeys
        ]
        for map_name in self.starting_maps:
            self.multiworld.push_precollected(self.create_item(map_name))
        for monkey in self.starting_monkeys:
            self.multiworld.push_precollected(self.create_item(monkey))
        if self.remaining_categories:
            self.starting_category = next(
                (c for c in BloonsItems.category_names if c not in self.remaining_categories), ""
            )
            if self.starting_category:
                self.multiworld.push_precollected(self.create_item(self.starting_category))
        self.multiworld.push_precollected(self.create_item(self.starting_hero))

    @staticmethod
    def interpret_slot_data(slot_data: Dict[str, Any]) -> Dict[str, Any]:
        """Return slot data for the Universal Tracker's re_gen_passthrough mechanism.

        The tracker calls this when connecting to a live game so it can regenerate
        the world with the exact same map/tower/hero choices as the server used,
        instead of re-randomising with a different seed.
        """
        return slot_data

    def create_item(self, name: str) -> Item:
        if name == self.bloonsItemData.MEDAL_NAME:
            return BTD6MedalItem(name, self.bloonsItemData.MEDAL_CODE, self.player)

        if name == self.bloonsItemData.MONEY_NAME:
            return BTD6FillerItem(name, self.bloonsItemData.MONEY_CODE, self.player)

        if name == self.bloonsItemData.MONKEY_BOOST_NAME:
            return BTD6FillerItem(name, self.bloonsItemData.MONKEY_BOOST_CODE, self.player)

        if name == self.bloonsItemData.MONKEY_STORM_NAME:
            return BTD6FillerItem(name, self.bloonsItemData.MONKEY_STORM_CODE, self.player)

        if name == self.bloonsItemData.CASH_DROP_NAME:
            return BTD6FillerItem(name, self.bloonsItemData.CASH_DROP_CODE, self.player)

        if name == self.bloonsItemData.THRIVE_NAME:
            return BTD6FillerItem(name, self.bloonsItemData.THRIVE_CODE, self.player)

        if name == self.bloonsItemData.PROGRESSIVE_KNOWLEDGE_NAME:
            return BTD6ProgressiveKnowledge(self.bloonsItemData.PROGRESSIVE_KNOWLEDGE_CODE, self.player)

        if name == self.bloonsItemData.PROGRESSIVE_PRICES_NAME:
            return BTD6ProgressivePrices(self.bloonsItemData.PROGRESSIVE_PRICES_CODE, self.player)

        if name == self.bloonsItemData.PROGRESSIVE_STARTING_CASH_NAME:
            return BTD6ProgressiveStartingCash(self.bloonsItemData.PROGRESSIVE_STARTING_CASH_CODE, self.player)

        if name in BloonsItems.category_towers:
            return BTD6CategoryUnlock(name, self.bloonsItemData.items[name], self.player)

        if name in BloonsItems.trap_items:
            return BTD6TrapItem(name, BloonsItems.trap_items[name], self.player)

        if name.endswith("-MUnlock") and name in self.bloonsItemData.items:
            return BTD6MapUnlock(name, self.bloonsItemData.items[name], self.player)
        if name.endswith("-TUnlock") and name in self.bloonsItemData.items:
            return BTD6MonkeyUnlock(name, self.bloonsItemData.items[name], self.player)
        if name.endswith("-HUnlock") and name in self.bloonsItemData.items:
            return BTD6HeroUnlock(name, self.bloonsItemData.items[name], self.player)
        if name.endswith("-KUnlock") and name in self.bloonsItemData.items:
            return BTD6KnowledgeUnlock(name, self.bloonsItemData.items[name], self.player, self._knowledge_classification())
        if (name.endswith("-TopPath") or name.endswith("-MiddlePath") or name.endswith("-BottomPath")) and name in self.bloonsItemData.items:
            return BTD6PathUnlock(name, self.bloonsItemData.items[name], self.player)

        map = self.bloonsItemData.items.get(f"{name}-MUnlock")
        monkey = self.bloonsItemData.items.get(f"{name}-TUnlock")
        knowledge = self.bloonsItemData.items.get(f"{name}-KUnlock")
        hero = self.bloonsItemData.items.get(f"{name}-HUnlock")
        if map:
            return BTD6MapUnlock(f"{name}-MUnlock", map, self.player)
        if hero:
            return BTD6HeroUnlock(f"{name}-HUnlock", hero, self.player)
        if knowledge:
            return BTD6KnowledgeUnlock(f"{name}-KUnlock", knowledge, self.player, self._knowledge_classification())
        return BTD6MonkeyUnlock(f"{name}-TUnlock", monkey, self.player)

    def create_items(self) -> None:
        map_keys = self.included_maps.copy()
        all_map_keys: List[str] = map_keys.copy()
        all_map_keys.extend(self.starting_maps.copy())

        item_count = 0

        for name in map_keys:
            self.multiworld.itempool.append(self.create_item(name))
            item_count += 1

        for _ in range(self.options.total_medals.value):
            self.multiworld.itempool.append(self.create_item(BloonsItems.MEDAL_NAME))
            item_count += 1

        if self.options.category_lock.value:
            for cat in self.remaining_categories:
                self.multiworld.itempool.append(self.create_item(cat))
                item_count += 1
        else:
            for monkey in self.remaining_monkeys:
                self.multiworld.itempool.append(self.create_item(monkey))
                item_count += 1

        for hero in self.available_heroes:
            self.multiworld.itempool.append(self.create_item(hero))
            item_count += 1

        if self.options.progressive_prices.value:
            for _ in range(3):
                self.multiworld.itempool.append(self.create_item(BloonsItems.PROGRESSIVE_PRICES_NAME))
                item_count += 1

        for _ in range(self.options.progressive_starting_cash.value):
            self.multiworld.itempool.append(self.create_item(BloonsItems.PROGRESSIVE_STARTING_CASH_NAME))
            item_count += 1

        if self.options.upgrade_sanity.value:
            for monkey in self.bloonsItemData.monkeyIDs:
                for path in Shared.pathNames:
                    self.multiworld.itempool.append(self.create_item(f"{monkey}-{path}"))
                    item_count += 1

        if self.knowledge_mode == KnowledgeMode.option_progressive:
            # Progressive mode: 7 items unlock knowledge layer by layer
            for _ in range(7):
                self.multiworld.itempool.append(self.create_item(BloonsItems.PROGRESSIVE_KNOWLEDGE_NAME))
                item_count += 1
        else:
            # Unlock Checks / Automatic: one item per knowledge node
            for knowledge in Shared.knowledgeIDs:
                self.multiworld.itempool.append(self.create_item(knowledge))
                item_count += 1

        filler_items = (
            len(self.multiworld.get_unfilled_locations(self.player)) - item_count
        )

        # Split filler between traps and Monkey Money based on trap percentage
        trap_count = 0
        if self.options.trap_percentage.value > 0 and filler_items > 0:
            trap_count = max(0, int(filler_items * (self.options.trap_percentage.value / 100)))

        # Distribute traps by weight across trap types
        weight_map = {
            name: max(0, self.options.trap_weights.value.get(name, 0))
            for name in BloonsItems.trap_items
        }
        trap_names = [n for n, w in weight_map.items() if w > 0]
        trap_weights = [weight_map[n] for n in trap_names]
        if not trap_names:
            trap_count = 0  # all weights zero — skip traps entirely

        # Counted after the trap fallback above, otherwise those items are never
        # created and the world ends up with fewer items than locations.
        money_count = max(0, filler_items - trap_count)

        for _ in range(trap_count):
            chosen = self.random.choices(trap_names, weights=trap_weights, k=1)[0]
            self.multiworld.itempool.append(self.create_item(chosen))
        filler_cycle = [
            BloonsItems.MONKEY_BOOST_NAME,
            BloonsItems.MONKEY_STORM_NAME,
            BloonsItems.CASH_DROP_NAME,
            BloonsItems.THRIVE_NAME,
        ]
        for i in range(money_count):
            self.multiworld.itempool.append(self.create_item(filler_cycle[i % len(filler_cycle)]))

    def create_regions(self) -> None:
        menu_region = Region("Menu", self.player, self.multiworld)
        map_select_region = Region("Map Select", self.player, self.multiworld)
        xp_region = Region("XP Progression", self.player, self.multiworld)
        hero_select_region = Region("Hero Select", self.player, self.multiworld)
        self.multiworld.regions += [
            menu_region,
            map_select_region,
            xp_region,
            hero_select_region,
        ]
        menu_region.connect(map_select_region)
        menu_region.connect(xp_region)
        menu_region.connect(hero_select_region)

        all_maps_copy = self.starting_maps.copy()
        incl_maps_copy = self.included_maps.copy()

        self.random.shuffle(incl_maps_copy)
        all_maps_copy.extend(incl_maps_copy)

        # region Map Locations
        for i in range(len(all_maps_copy)):
            name: str
            name = all_maps_copy[i]

            region = Region(name, self.player, self.multiworld)
            self.multiworld.regions.append(region)
            map_select_region.connect(
                region,
                name,
                lambda state, place=name + "-MUnlock": state.has(place, self.player),
            )
            region.add_locations(
                {
                    name + "-Unlock": self.bloonsMapData.locations[name + "-Unlock"],
                },
                BTD6Map,
            )

            # Handle Mode Based Checks — only add modes assigned to this map
            for mode in self.map_modes[name]:
                region.add_locations(
                    {f"{name}-{mode}": self.bloonsMapData.locations[f"{name}-{mode}"]},
                    BTD6Medal,
                )

            if "PrimaryOnly" in self.map_modes[name]:
                if self.options.category_lock.value:
                    add_rule(
                        self.multiworld.get_location(f"{name}-PrimaryOnly", self.player),
                        rule=lambda state: state.has("Primary Monkeys", self.player),
                    )
                else:
                    add_rule(
                        self.multiworld.get_location(f"{name}-PrimaryOnly", self.player),
                        rule=lambda state: state.has_from_list(
                            {
                                "DartMonkey-TUnlock", "BoomerangMonkey-TUnlock",
                                "BombShooter-TUnlock", "TackShooter-TUnlock",
                                "IceMonkey-TUnlock", "GlueGunner-TUnlock",
                                "Desperado-TUnlock",
                            },
                            self.player, 2,
                        ),
                    )
            if "MilitaryOnly" in self.map_modes[name]:
                if self.options.category_lock.value:
                    add_rule(
                        self.multiworld.get_location(f"{name}-MilitaryOnly", self.player),
                        rule=lambda state: state.has("Military Monkeys", self.player),
                    )
                else:
                    add_rule(
                        self.multiworld.get_location(f"{name}-MilitaryOnly", self.player),
                        rule=lambda state: state.has_from_list(
                            {
                                "SniperMonkey-TUnlock", "MonkeySub-TUnlock",
                                "MonkeyBuccaneer-TUnlock", "MonkeyAce-TUnlock",
                                "HeliPilot-TUnlock", "MortarMonkey-TUnlock",
                                "DartlingGunner-TUnlock",
                            },
                            self.player, 2,
                        ),
                    )
            if "MagicOnly" in self.map_modes[name]:
                if self.options.category_lock.value:
                    add_rule(
                        self.multiworld.get_location(f"{name}-MagicOnly", self.player),
                        rule=lambda state: state.has("Magic Monkeys", self.player),
                    )
                else:
                    add_rule(
                        self.multiworld.get_location(f"{name}-MagicOnly", self.player),
                        rule=lambda state: state.has_from_list(
                            {
                                "WizardMonkey-TUnlock", "SuperMonkey-TUnlock",
                                "NinjaMonkey-TUnlock", "Alchemist-TUnlock",
                                "Druid-TUnlock", "Mermonkey-TUnlock", "Skywarden-TUnlock"
                            },
                            self.player, 2,
                        ),
                    )

            # Attach capability-based access rules to all medal locations
            set_map_rules(self, name)

            # Handle Round Sanity Checks for this map
            round_check_set: set[int] = set()
            if self.options.round_sanity.value > 0:
                interval = self.options.round_sanity.value
                r = interval
                while r <= 100:
                    round_check_set.add(r)
                    r += interval
            for r_str in self.options.custom_round_checks.value:
                try:
                    round_check_set.add(int(r_str))
                except ValueError:
                    pass
            map_max_round = max_reachable_round(self, name)
            for r in sorted(round_check_set):
                if r > map_max_round:
                    continue
                loc_name = f"{name}-Round {r}"
                region.add_locations(
                    {loc_name: self.bloonsMapData.locations[loc_name]}
                )
                set_round_rule(self, name, r)
        # endregion

        # region Hero Locations
        for hero in Shared.heroIDs:
            region = Region(hero, self.player, self.multiworld)
            region.add_locations({hero: self.bloonsMapData.locations[hero]}, BTD6Hero)
            hero_select_region.connect(
                region, rule=lambda state, h=hero: state.has(h + "-HUnlock", self.player)
            )
            self.multiworld.regions.append(region)
        # endregion

        # region Level Locations
        # Levels are split into 9 XP-sphere sub-regions so the AP solver spreads items
        # across the full level range rather than dumping everything into sphere 1.
        #
        # Cumulative XP thresholds (raw XP):
        #   Sphere 1 : <250 000
        #   Sphere 2 : 250 000 – 500 000
        #   Sphere 3 : 500 000 – 1 000 000
        #   Sphere 4 : 1 000 000 – 5 000 000
        #   Sphere 5 : 5 000 000 – 15 000 000
        #   Sphere 6 : 15 000 000 – 30 000 000
        #   Sphere 7 : 30 000 000 – 60 000 000
        #   Sphere 8 : 60 000 000 – 120 000 000
        #   Sphere 9 : 120 000 000+
        XP_THRESHOLDS = [0, 250_000, 500_000, 1_000_000, 5_000_000, 15_000_000, 30_000_000, 60_000_000, 120_000_000]

        SPHERE_MEDAL_PCTS = [0, 10, 20, 35, 50, 63, 75, 85, 93]

        total_medals = self.options.total_medals.value

        xp_sphere_regions = []
        for s in range(9):
            sr = Region(f"XP Sphere {s + 1}", self.player, self.multiworld)
            self.multiworld.regions.append(sr)
            xp_sphere_regions.append(sr)
            n = max(0, int(total_medals * SPHERE_MEDAL_PCTS[s] / 100))
            if n == 0:
                xp_region.connect(sr)
            else:
                xp_region.connect(
                    sr,
                    rule=lambda state, medals=n: state.has(BloonsItems.MEDAL_NAME, self.player, medals),
                )

        for i in range(self.options.max_level.value - 1):
            level = i + 2
            name  = f"Level {level}"

            if self.options.xp_curve.value:
                cum_xp = 0.3556 * (level ** 4)
            else:
                cum_xp = (level - 1) * self.options.static_req.value

            sphere = 1
            for threshold in XP_THRESHOLDS[1:]:
                if cum_xp >= threshold:
                    sphere += 1
                else:
                    break

            xp_sphere_regions[sphere - 1].add_locations({name: self.bloonsMapData.locations[name]})
        # endregion

        # region Pop Tier Locations
        if self.options.pop_tier_checks.value:
            pop_tier_region = Region("Pop Tiers", self.player, self.multiworld)
            self.multiworld.regions.append(pop_tier_region)
            menu_region.connect(pop_tier_region)
            upgrade_sanity_on = bool(self.options.upgrade_sanity.value)
            category_lock_on = bool(self.options.category_lock.value)
            for monkey in self.bloonsItemData.monkeyIDs:
                if f"{monkey}-Tier3" not in self.bloonsMapData.locations:
                    continue
                pop_tier_region.add_locations({
                    f"{monkey}-Tier3": self.bloonsMapData.locations[f"{monkey}-Tier3"],
                    f"{monkey}-Tier4": self.bloonsMapData.locations[f"{monkey}-Tier4"],
                    f"{monkey}-Tier5": self.bloonsMapData.locations[f"{monkey}-Tier5"],
                })
                # Require the monkey to be unlocked before its tier locations are
                # accessible — this prevents the solver from placing that monkey's
                # own unlock item behind its own pop tier check (circular dependency).
                # Under category lock the monkey arrives as its category item instead.
                unlock_item = (
                    BloonsItems.monkey_to_category.get(monkey, "")
                    if category_lock_on else f"{monkey}-TUnlock"
                )
                if unlock_item:
                    for tier in ("Tier3", "Tier4", "Tier5"):
                        add_rule(
                            self.multiworld.get_location(f"{monkey}-{tier}", self.player),
                            rule=lambda state, it=unlock_item: state.has(it, self.player),
                        )
                # When upgrade_sanity is on, T4/T5 require at least one path item —
                # without a path the player can't buy T4/T5 upgrades to accumulate pops.
                if upgrade_sanity_on:
                    path_items = [f"{monkey}-TopPath", f"{monkey}-MiddlePath", f"{monkey}-BottomPath"]
                    for tier in ("Tier4", "Tier5"):
                        add_rule(
                            self.multiworld.get_location(f"{monkey}-{tier}", self.player),
                            rule=lambda state, pi=path_items: state.has_from_list(pi, self.player, 1),
                        )
        # endregion

        # region Knowledge Locations
        if self.knowledge_mode == KnowledgeMode.option_unlock_checks:
            knowledge_region = Region("Knowledge Tree", self.player, self.multiworld)
            self.multiworld.regions.append(knowledge_region)
            menu_region.connect(knowledge_region)

            for kname in Shared.knowledgeIDs:
                knowledge_region.add_locations(
                    {kname + "-Tree": self.bloonsMapData.locations[f"{kname}-Tree"]},
                    BTD6Knowledge,
                )
                add_rule(
                    self.multiworld.get_location(kname + "-Tree", self.player),
                    rule=lambda state, k=kname: state.has(k + "-KUnlock", self.player),
                )
        else:
            # Automatic / Progressive: knowledge is applied in-game as soon as it's
            # received. No Tree locations exist — there's nothing to click or check.
            pass
        # endregion

        # visualize_regions(
        #     self.multiworld.get_region("Menu", self.player),
        #     "output/regionmap.puml",
        # )

    def set_rules(self) -> None:
        medals_needed = int(round(self.options.total_medals.value * (self.options.medalreq.value / 100)))
        category_lock = bool(self.options.category_lock.value)
        elite_boss = self.options.goal.value == 2
        if elite_boss:
            self.multiworld.completion_condition[self.player] = lambda state: (
                state.has(BloonsItems.MEDAL_NAME, self.player, medals_needed)
                and has_economy(state, self.player, category_lock)
            )
        else:
            self.multiworld.completion_condition[self.player] = lambda state: (
                state.has(BloonsItems.MEDAL_NAME, self.player, medals_needed)
            )

    def fill_slot_data(self) -> Dict[str, Any]:
        return {
            "victoryLocation": self.victory_map_name,
            "medalsNeeded": int(round(self.options.total_medals.value * (self.options.medalreq.value / 100))),
            "xpCurve": bool(self.options.xp_curve.value),
            "staticXPReq": int(self.options.static_req.value),
            "maxLevel": int(self.options.max_level.value),
            "mapModes": {k: list(v) for k, v in self.map_modes.items()},
            "goalMode": self.goal_mode,
            "popTierChecks": bool(self.options.pop_tier_checks.value),
            "tier3PopRequirement": int(self.options.tier3_pop_requirement.value),
            "tier4PopRequirement": int(self.options.tier4_pop_requirement.value),
            "tier5PopRequirement": int(self.options.tier5_pop_requirement.value),
            "knowledgeMode": int(self.knowledge_mode),
            "progressiveKnowledge": self.knowledge_mode == KnowledgeMode.option_progressive,
            "roundSanity": int(self.options.round_sanity.value),
            "customRoundChecks": sorted(int(r) for r in self.options.custom_round_checks.value),
            "progressivePrices": bool(self.options.progressive_prices.value),
            "categoryLock": bool(self.options.category_lock.value),
            "upgradeSanity": bool(self.options.upgrade_sanity.value),
            "goal": int(self.options.goal.value),
            "deathLink": bool(self.options.death_link.value),
            "trapLink": bool(self.options.trap_link.value),
            "options": self.options.as_dict(
                "goal", "total_medals", "medalreq", "category_lock",
                "xp_curve", "static_req", "max_level",
                "knowledge_mode", "progressive_prices", "progressive_starting_cash",
                "pop_tier_checks", "tier3_pop_requirement",
                "tier4_pop_requirement", "tier5_pop_requirement",
                "upgrade_sanity", "round_sanity", "custom_round_checks",
                "trap_percentage", "trap_weights",
            ),
            # Fields used by the Universal Tracker to reconstruct the exact same world.
            "startingMaps": self.starting_maps,
            "includedMaps": self.included_maps,
            "startingMonkeys": self.starting_monkeys,
            "startingHero": self.starting_hero,
            "availableHeroes": self.available_heroes,
            "remainingCategories": self.remaining_categories,
        }
