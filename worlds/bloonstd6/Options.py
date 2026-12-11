from Options import Choice, Toggle, Range, DeathLink, OptionCounter, OptionGroup, OptionSet, PerGameCommonOptions
from dataclasses import dataclass

from .Locations import BloonsLocations


class StartingMaps(Range):
    """The number of maps that will be automatically unlocked at the start."""

    range_start = 1
    range_end = 6
    default = 3
    display_name = "Starting Map Count"


class TotalMaps(Range):
    """
    The number of maps to be included (not including starting maps).
    """

    range_start = 10
    range_end = 88
    default = 15
    display_name = "Total Map Count"


class MinMapDiff(Range):
    """
    The Minimum Map Difficulty for selected maps (including starting and goal map)

    0 = Beginner
    1 = Intermediate
    2 = Advanced
    3 = Expert

    Must be less than or equal to Maximum Map Difficulty.
    """

    range_start = 0
    range_end = 3
    default = 0
    display_name = "Minimum Map Difficulty"


class MaxMapDiff(Range):
    """
    The Maximum Map Difficulty for selected maps (including starting and goal map)

    0 = Beginner
    1 = Intermediate
    2 = Advanced
    3 = Expert

    Must be greater than or equal to Minimum Map Difficulty.
    """

    range_start = 0
    range_end = 3
    default = 3
    display_name = "Maximum Map Difficulty"


class ModePool(OptionSet):
    """
    Which difficulty/mode checks are eligible to be assigned to maps.
    Each included map will randomly draw `modes_per_map` modes from this pool.

    Available modes: Easy, Medium, Hard, Impoppable, Chimps,
    PrimaryOnly, MilitaryOnly, MagicOnly,
    Deflation, Apopalypse, Reverse, DoubleMoabHealth, HalfCash, AlternateBloonsRounds

    Note: Completing milestone rounds on higher difficulties will still send checks for
    lower difficulties assigned to that map (e.g. round 60 on Impoppable sends Medium
    if Medium is in that map's pool).
    """

    display_name = "Mode Pool"
    valid_keys = frozenset({
        "Easy", "Medium", "Hard", "Impoppable", "Chimps",
        "PrimaryOnly", "MilitaryOnly", "MagicOnly",
        "Deflation", "Apopalypse", "Reverse",
        "DoubleMoabHealth", "HalfCash", "AlternateBloonsRounds",
    })
    default = frozenset({"Easy", "Medium", "Hard", "Impoppable"})


class ModesPerMap(Range):
    """
    How many modes from the Mode Pool are randomly assigned as checks for each map.
    If this exceeds the pool size, it is capped at the pool size and every mode in the pool will be on every map.
    """

    display_name = "Modes Per Map"
    range_start = 1
    range_end = 14
    default = 4


class RandomModeAmountPerMap(Toggle):
    """
    When enabled, each map receives a random number of modes between 1 and Modes Per Map
    (capped at the pool size). Every map may have a different count.
    """

    display_name = "Random Mode Amount Per Map"


class TotalMedals(Range):
    """
    The total number of Medal items placed in the item pool.
    These are the collectables required to unlock the goal map.
    """

    display_name = "Total Medals"
    range_start = 20
    range_end = 100
    default = 60


class MedalRequirementPercentage(Range):
    """
    The Percentage of the Total Medals required for you to access the Goal Map

    For my own sanity and the randomizers this is hard bottomed at 50% so it can't be cheesed
    """

    display_name = "Medal Requirement Percentage"
    range_start = 50
    range_end = 100
    default = 60


_ALL_MONKEY_DISPLAY_NAMES = frozenset([
    "Dart Monkey", "Boomerang Monkey", "Bomb Shooter", "Tack Shooter", "Ice Monkey",
    "Glue Gunner", "Sniper Monkey", "Monkey Sub", "Monkey Buccaneer", "Monkey Ace",
    "Heli Pilot", "Mortar Monkey", "Dartling Gunner", "Wizard Monkey", "Super Monkey",
    "Ninja Monkey", "Alchemist", "Druid", "Mermonkey", "Banana Farm", "Spike Factory",
    "Monkey Village", "Engineer Monkey", "Beast Handler", "Desperado", "Skywarden",
    "Bloonscrapper",
])


class StartingMonkeyAmount(Range):
    """
    The number of starting Monkeys you would like.
    Only relevant if Category Lock is disabled.
    """

    range_start = 1
    range_end = 3
    default = 1
    display_name = "Starting Monkey Amount"


class StartingMonkeys(OptionSet):
    """
    Choose specific starting monkeys by entering their display name, e.g. ["Heli Pilot"].
    Only relevant if Category Lock is disabled.

    Empty: All starting monkeys are randomized.
    Non-empty: Every monkey listed is guaranteed as a starting monkey. If you list fewer
               monkeys than Starting Monkey Amount, the remaining slots are filled randomly.
               If you list more monkeys than Starting Monkey Amount, all of them are still included.
    """

    display_name = "Starting Monkeys"
    valid_keys = _ALL_MONKEY_DISPLAY_NAMES
    default = frozenset()



class XPCurve(Toggle):
    """
    The scaling of the XP requirements for Level Up checks.

    False/Static: A Configurable Amount of XP is Required to Level Up EACH time.
    True/Curved: Uses the default XP Curve from BTD6
    """

    display_name = "XP Curve Behaviour"


class StaticXPRequirement(Range):
    """
    Only relevant if "XP Curve Behaviour" is set to false.

    Min Req. 500 XP
    Max Req. 10,000 XP
    """

    display_name = "Static XP Requirement"
    range_start = 500
    range_end = 10000
    default = 5000


class MaxLevel(Range):
    """
    What do you want to be the maximum level of the randomizer?

    Levels start at 0, if at 0 they are disabled.
    """

    display_name = "Maximum Level"
    range_start = 0
    range_end = 150
    default = 40


class KnowledgeMode(Choice):
    """
    How Monkey Knowledge is handled.

    Unlock Checks: Each Monkey Knowledge node is its own item. Once received, click it in the
                   Knowledge Tree to send a check. {Adds 145 checks}
    Automatic:     Each Monkey Knowledge node is its own item but you don't have to activate them
                   in the tree's and have no checks for activating them.
    Progressive:   The 145 knowledge items are replaced with 7 "Progressive Knowledge" items.
                   Each one activates the next full layer of the Knowledge Tree across all
                   branches.
    """

    display_name = "Knowledge Mode"
    option_unlock_checks = 0
    option_automatic = 1
    option_progressive = 2
    default = 0


class PopTierChecks(Toggle):
    """
    False/Off: Monkey upgrade tiers are not locked behind pop counts.
    True/On:  Tier 3, 4, and 5 upgrades for each monkey are locked until that monkey
              has accumulated enough pops. Hitting each threshold sends a check.
              {Adds 72 checks}
    """

    display_name = "Pop Tier Checks"


class Tier3PopRequirement(Range):
    """
    Number of pops in a single game required with a monkey type to unlock its Tier 3 upgrades and send a check.
    Only relevant if Pop Tier Checks is enabled.
    """

    display_name = "Tier 3 Pop Requirement"
    range_start = 100
    range_end = 1000
    default = 200


class Tier4PopRequirement(Range):
    """
    Number of pops in a single game required with a monkey type to unlock its Tier 4 upgrades and send a check.
    Only relevant if Pop Tier Checks is enabled.
    """

    display_name = "Tier 4 Pop Requirement"
    range_start = 1000
    range_end = 10000
    default = 2000


class Tier5PopRequirement(Range):
    """
    Number of pops in a single game required with a monkey type to unlock its Tier 5 upgrades and send a check.
    Only relevant Pop Tier Checks is enabled.
    """

    display_name = "Tier 5 Pop Requirement"
    range_start = 5000
    range_end = 100000
    default = 10000


class UpgradeSanity(Toggle):
    """
    False/Off: Monkey upgrade paths are freely available as normal.
    True/On:  Each monkey's three upgrade paths (Top, Middle, Bottom) become items
              in the multiworld pool. Receiving e.g. "DartMonkey-MiddlePath" unlocks
              Dart Monkey's tier 4 and 5 upgrades on the middle path.
              Tiers 1-3 remain freely purchasable on all paths.
              {Adds 78 items to the pool} 
    """

    display_name = "Upgrade Sanity"


class RoundSanity(Range):
    """
    Adds location checks for completing rounds on any map.
    Set to 0 to disable. Otherwise, a check is sent every N rounds up to round 100.

    Examples:
    5 = checks at rounds 5, 10, 15, 20, ..., 100 (20 checks per map)
    20 = checks at rounds 20, 40, 60, 80, 100 (5 checks per map)
    60 = check at round 60 only (1 check per map)
    """

    display_name = "Round Sanity"
    range_start = 0
    range_end = 100
    default = 0


class CustomRoundChecks(OptionSet):
    """
    Specify exact rounds to send checks on, if Round Sanity overlaps it counts as 1 check.
    Enter round numbers between 1 and 100.
    Example: ['98', '95', '93', '78']
    If Round Sanity is also set, both sets of checks are included.
    """

    display_name = "Custom Round Checks"
    valid_keys = frozenset(str(i) for i in range(1, 101))
    default = frozenset()


class ProgressivePrices(Toggle):
    """
    False/Off: Tower and upgrade costs behave normally based on the selected difficulty.
    True/On:  All tower and upgrade costs start at Impoppable pricing (1.20x).
              Receiving "Progressive Prices" items progressively decreases costs across all difficulties:
              Impoppable (1.20x) -> Hard (1.08x) -> Medium (1.00x) -> Easy (0.85x)
    """

    display_name = "Progressive Prices"


class ProgressiveStartingCash(Range):
    """
    The number of "Progressive Starting Cash" items placed in the item pool.
    Every game starts with its normal starting cash (650 in most modes),
    and each Progressive Starting Cash you receive adds another 150 to it.
    """

    display_name = "Progressive Starting Cash"
    range_start = 0
    range_end = 10
    default = 0


class CategoryLock(Toggle):
    """
    False/Off: Monkeys are unlocked individually as normal.
    True/On:  Monkeys are unlocked by category (Primary, Military, Magic, Support).
              You start with one random category and the other three are sent as items.
              When enabled, starting monkeys are always randomized (ignores Random Starting Monkeys option).
    """

    display_name = "Category Lock"


class Goal(Choice):
    """
    How you complete the randomizer. 
    Collecting enough of the "Medal" item will unlock a victory map (marked by the archipelago logo)

    Default: Beat the victory map on the highest available difficulty in the pool.
    Boss: Defeat a random Boss Bloon event on the victory map.
    Elite Boss: Defeat a random Elite Boss Bloon event on the victory map. 
                Note: Boss Events are guaranteed to take place on Beginner or Intermediate maps.
    """

    display_name = "Goal"
    option_default = 0
    option_boss = 1
    option_elite_boss = 2
    default = 0


class TrapPercentage(Range):
    """
    Replace a percentage of filler items in the item pool with random traps.
    """

    display_name = "Trap Percentage"
    range_start = 0
    range_end = 100
    default = 0


_default_trap_weights = {
    "Modified Bloons": 10,
    "Freeze Trap": 10,
    "Bee Trap": 10,
    "Speed Up Trap": 10,
    "Literature Trap": 10,
    "144p Trap": 10,
    "Flood Trap": 10,
    "Swap Trap": 10,
    "Shuffle Trap": 10,
    "Zoom Trap": 10,
    "Screen Flip Trap": 10,
    "Chaos Control Trap": 10,
    "Math Quiz Trap": 10,
    "Trivia Trap": 10,
    "Pokemon Trivia Trap": 10,
    "Number Sequence Trap": 10,
    "Input Sequence Trap": 10,
    "Yap Trap": 10,
}


class TrapWeights(OptionCounter):
    """
    Specify the weights determining how many copies of each trap item will be in your itempool.
    If you don't want a specific type of trap, you can set the weight for it to 0.
    If you set all trap weights to 0, you will get no traps, bypassing the "Trap Percentage" option.
    For information on what the traps do, check the wiki: https://archipelago.miraheze.org/wiki/Bloons_TD6
    """

    display_name = "Trap Weights"
    valid_keys = _default_trap_weights.keys()

    min = 0

    default = _default_trap_weights


class TrapLink(Toggle):
    """
    Whether your received traps are linked to other players
    
    You will also receive any linked traps from other players with Trap Link enabled,
    if you have a weight above "0" set for that trap.
    """

    display_name = "Trap Link"


# Built from the map data so new maps are accepted by the black/whitelist automatically.
_ALL_MAP_DISPLAY_NAMES = frozenset(BloonsLocations.display_name_to_id.keys())


class MapBlacklist(OptionSet):
    """
    Maps to never include in this randomizer, entered by display name.
    Example: ["Monkey Meadow", "#ouch", "Bloonarius Prime"]
    If a map appears in both the blacklist and whitelist, the blacklist wins.
    """

    display_name = "Map Blacklist"
    valid_keys = _ALL_MAP_DISPLAY_NAMES
    default = frozenset()


class MapWhitelist(OptionSet):
    """
    Maps that are guaranteed to be included in the pool (starting maps or unlockable maps),
    as long as they fall within the selected difficulty range and are not blacklisted.
    Other maps outside this list can still fill remaining slots. Entered by display name.
    Example: ["Monkey Meadow", "Bloonarius Prime", "Infernal"]
    """

    display_name = "Map Whitelist"
    valid_keys = _ALL_MAP_DISPLAY_NAMES
    default = frozenset()


@dataclass
class BloonsTD6Options(PerGameCommonOptions):
    goal: Goal
    total_medals: TotalMedals
    medalreq: MedalRequirementPercentage
    mode_pool: ModePool
    modes_per_map: ModesPerMap
    random_mode_amount_per_map: RandomModeAmountPerMap
    total_maps: TotalMaps
    starting_map_count: StartingMaps
    min_map_diff: MinMapDiff
    max_map_diff: MaxMapDiff
    map_blacklist: MapBlacklist
    map_whitelist: MapWhitelist
    category_lock: CategoryLock
    num_start_monkey: StartingMonkeyAmount
    starting_monkey: StartingMonkeys
    xp_curve: XPCurve
    static_req: StaticXPRequirement
    max_level: MaxLevel
    knowledge_mode: KnowledgeMode
    progressive_prices: ProgressivePrices
    progressive_starting_cash: ProgressiveStartingCash
    pop_tier_checks: PopTierChecks
    tier3_pop_requirement: Tier3PopRequirement
    tier4_pop_requirement: Tier4PopRequirement
    tier5_pop_requirement: Tier5PopRequirement
    upgrade_sanity: UpgradeSanity
    round_sanity: RoundSanity
    custom_round_checks: CustomRoundChecks
    death_link: DeathLink
    trap_percentage: TrapPercentage
    trap_weights: TrapWeights
    trap_link: TrapLink


btd6_option_groups = [
    OptionGroup("Goal Options", [
        Goal,
        TotalMedals,
        MedalRequirementPercentage,
    ]),
    OptionGroup("Map Options", [
        ModePool,
        ModesPerMap,
        RandomModeAmountPerMap,
        TotalMaps,
        StartingMaps,
        MinMapDiff,
        MaxMapDiff,
        MapBlacklist,
        MapWhitelist,
    ]),
    OptionGroup("Monkey Options", [
        CategoryLock,
        StartingMonkeyAmount,
        StartingMonkeys,
    ]),
    OptionGroup("Progression Options", [
        KnowledgeMode,
        ProgressivePrices,
        ProgressiveStartingCash,
        MaxLevel,
        StaticXPRequirement,
        XPCurve,
    ]),
    OptionGroup("Extra Locations", [
        PopTierChecks,
        Tier3PopRequirement,
        Tier4PopRequirement,
        Tier5PopRequirement,
        UpgradeSanity,
        RoundSanity,
        CustomRoundChecks,
    ]),
    OptionGroup("Trap Options", [
        TrapPercentage,
        TrapWeights,
        TrapLink,
    ]),
]
