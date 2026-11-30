from __future__ import annotations

from dataclasses import dataclass

from Options import (
    Choice,
    DeathLink as BaseDeathLink,
    DefaultOnToggle,
    OptionGroup,
    PerGameCommonOptions,
    Range,
    StartInventoryPool,
    Toggle,
)

class StartingTank(Choice):
    """Choose which tank you start with.
    Randomized: A random tank unlock (Tank 1 through 4) is given as starting inventory.
    Tank 1 - 4: Begin with the selected tank unlocked."""
    display_name = "Starting Tank"
    option_randomized = 0
    option_tank_1 = 1
    option_tank_2 = 2
    option_tank_3 = 3
    option_tank_4 = 4
    default = 0

class StartingPetSlots(Range):
    """
    Choose how many pet slots to start with.
    """
    display_name = "Starting Pet Slots"
    range_start = 0
    range_end = 24
    default = 0

class PetSlotItems(Range):
    """
    Choose how many unlockable pet slots are available as items.
    Combined with the above option, the total number of pet slots in the game will be
    Starting Pet Slots + Pet Slot Items, up to 24. Anything over 24 is dropped.
    """
    display_name = "Pet Slot Items"
    range_start = 0
    range_end = 24
    default = 3


class LogicDifficulty(Choice):
    """
    How many upgrades the randomizer makes sure you can reach before it expects you to beat a level.
    Casual: Lots of progression blocks. Later levels, aliens and tanks wait for food, weapons and pets.
    Standard: Fewer upgrades and pets expected. For people who know the game well.
    Expert: Few blocks, about half of the upgrades and no pets expected.
    This only changes what is required, it never takes anything away from you.
    """
    display_name = "Logic Difficulty"
    option_casual = 0
    option_standard = 1
    option_expert = 2
    default = 0


class StarterKit(Choice):
    """
    Start with some upgrades, taken out of the item pool. Harder starting tanks get more.
    None: Start with nothing but a tank.
    Light: A little food to get the starting tank going.
    Generous: Light, plus more food and weapon levels, a pet slot and a helpful pet.
    If there would be too few checks to start with, a few more upgrades are added whatever you pick here.
    """
    display_name = "Starter Kit"
    option_none = 0
    option_light = 1
    option_generous = 2
    default = 1


class EggPiecesPerLevel(Range):
    """Choose how many egg purchases in each level provide an Archipelago check.
    1: Only egg piece 3 is a check (20 level checks).
    2: Egg pieces 1 and 3 are checks (40 level checks).
    3: All 3 egg pieces in every level are checks (60 level checks).
    With few checks, spare upgrades and pets are left out of the pool to make everything fit."""
    display_name = "Egg Pieces per Level"
    range_start = 1
    range_end = 3
    default = 3


class CyraxRequired(DefaultOnToggle):
    """Choose if Cyrax is necessary to win."""
    display_name = "Cyrax Required"

class TimeTrialRequired(Toggle):
    """Choose if time trials are necessary to win."""
    display_name = "Time Trials Required"

class ChallengeModeRequired(Toggle):
    """Choose if challenge mode is necessary to win.
    The game only opens Challenge Mode after beating Cyrax, so this means beating Cyrax too."""
    display_name = "Challenge Mode Required"


class BonusPetLocations(Range):
    """Choose how many bonus pet locations are allowed as normal locations vs filler only (0 to 4).
    0: All bonus pet checks are filler only.
    1-4: Bonus Pet 1 through the selected number are normal locations; remaining bonus pets are filler only.
    They cost 20,000 shells and up, so this is a lot of grinding. Bonus Pet N expects N completed tanks."""
    display_name = "Bonus Pet Locations"
    range_start = 0
    range_end = 4
    default = 0


class UpgradeAvailability(Choice):
    """Choose when received upgrade items are available during each level
    0: Upgrades are immediately applied once received
    1: Upgrades are available for free once received
    2: Upgrades are available for normal price once received"""
    display_name = "Upgrade Availability"
    option_always = 0
    option_free = 1
    option_normal_price = 2
    default = 1

class BonusLevelTicketWeight(Range):
    """
    This is added with other bonus item weights to determine the probability 
    of receiving extra bonus levels.
    """
    display_name = "Bonus Level Ticket Weight"
    range_start = 0
    range_end = 100
    default = 10

class BonusMoneyWeight(Range):
    """
    This is added with other bonus item weights to determine the probability 
    of receiving bonus money.
    """
    display_name = "Bonus Money Weight"
    range_start = 0
    range_end = 100
    default = 50

class BonusStartingGuppies(Range):
    """
    Maximum number of Bonus Starting Guppies that can be included in the filler pool.
    Each non-trap filler item has a 50% chance of being a Bonus Starting Guppy until this maximum is reached.
    The rest come from the other bonus items.
    """
    display_name = "Bonus Starting Guppies"
    range_start = 0
    range_end = 10
    default = 5


class IncludeTimeTrials(DefaultOnToggle):
    """Include 4 Time Trial completion checks in the randomizer pool.
    NOTE: This option is overwritten by 'Time Trial Required' if enabled."""
    display_name = "Include Time Trials"

class IncludeChallengeMode(DefaultOnToggle):
    """Include 4 Challenge Mode completion checks in the randomizer pool.
    NOTE: This option is overwritten by 'Challenge Mode Required' if enabled."""
    display_name = "Include Challenge Mode"

class Aliensanity(DefaultOnToggle):
    """Defeating aliens for the first time is a location"""
    display_name = "Aliensanity"

class AlienRandomization(Choice):
    """Randomize which tanks each alien appears in. Each alien appears in at least 2 tanks, and every tank has
    3-5 aliens that can attack in any of its levels.
    Vanilla: Aliens appear where they normally do.
    Balanced: Your starting tank only gets Sylvester and Balrog, the next lowest tank stays calm too, and the
    other two get the nasty ones.
    Chaos: Anything anywhere, including Ulysses in your very first level."""
    display_name = "Alien Randomization"
    option_vanilla = 0
    option_balanced = 1
    option_chaos = 2
    # yamls written for older versions used an on/off toggle
    alias_false = 0
    alias_off = 0
    alias_true = 1
    alias_on = 1
    default = 1


class TrapChance(Range):
    """Percentage chance to replace non-progression filler items with traps."""
    display_name = "Trap Chance"
    range_start = 0
    range_end = 100
    default = 20

class AlienAttackTrapWeight(Range):
    """Relative weight of Alien Attack Traps when a trap is selected."""
    display_name = "Alien Attack Trap Weight"
    range_start = 0
    range_end = 100
    default = 50


class FamineTrapWeight(Range):
    """Relative weight of Famine Traps when a trap is selected."""
    display_name = "Famine Trap Weight"
    range_start = 0
    range_end = 100
    default = 50


class FishLicenses(DefaultOnToggle):
    """Carnivores, starcatchers, guppycrunchers, beetlemunchers and ultravores can only be bought once you have
    found their license. Most levels cannot be finished without them."""
    display_name = "Fish Licenses"


class LevelUnlocks(DefaultOnToggle):
    """Only the first level of each tank is open. Every Progressive Tank Level opens one more level of its tank."""
    display_name = "Level Unlocks"


class FishChecks(DefaultOnToggle):
    """Buying each kind of fish and growing guppies to each size for the first time are checks (12)."""
    display_name = "Fish Checks"


class CoinChecks(DefaultOnToggle):
    """Collecting each kind of coin for the first time is a check (6)."""
    display_name = "Coin Checks"


class MoneyChecks(DefaultOnToggle):
    """Holding certain amounts of money in each level is a check. See the two options below."""
    display_name = "Money Checks"


class MoneyChecksPerLevel(Range):
    """How many money checks every level has."""
    display_name = "Money Checks per Level"
    range_start = 1
    range_end = 10
    default = 3


class MoneyCheckStep(Range):
    """How much more money each money check of a level needs. With 300, they are sent at 300, 600, 900 and so on."""
    display_name = "Money Check Step"
    range_start = 100
    range_end = 2000
    default = 300


class UpgradeChecks(DefaultOnToggle):
    """In every level, the first food quality, food quantity and weapon purchase are checks (53).
    They can be bought even without having received an upgrade, for the normal price even if upgrades are free."""
    display_name = "Upgrade Checks"


class LevelClearChecks(DefaultOnToggle):
    """Clearing each level is a check (20)."""
    display_name = "Level Clear Checks"


class AlienChecksPerType(Range):
    """How many times each type of alien sends a check when it is defeated. Needs Aliensanity."""
    display_name = "Alien Checks per Type"
    range_start = 1
    range_end = 10
    default = 1


class FishNames(Choice):
    """Name your fish after the slots in the multiworld. No two living fish share a name, and the names of fish that
    died are used again.
    Off: No names.
    Slot Names: Fish are unnamed once every slot name is taken.
    Slot Names Then Ask: You name the fish you buy yourself once every slot name is taken."""
    display_name = "Fish Names"
    option_off = 0
    option_slot_names = 1
    option_slot_names_then_ask = 2
    alias_false = 0
    default = 2


class TimeTrialTiers(DefaultOnToggle):
    """Adds a half goal and a gold goal (150%) to each Time Trial (8).
    Needs Time Trials to be included."""
    display_name = "Time Trial Tiers"


class CyraxChecks(DefaultOnToggle):
    """Getting Cyrax to 75%, 50% and 25% health are checks (3)."""
    display_name = "Cyrax Checks"


class StoreChecks(Toggle):
    """The first 4 things you buy in the Virtual Tank store are checks (4)."""
    display_name = "Virtual Tank Checks"


class ShellMultiplier(Range):
    """Percentage of shells earned from bonus rounds, trials and challenges."""
    display_name = "Shell Multiplier"
    range_start = 50
    range_end = 1000
    default = 200


class BonusRoundExtraSeconds(Range):
    """How much longer bonus rounds last."""
    display_name = "Extra Bonus Round Seconds"
    range_start = 0
    range_end = 60
    default = 10


class LevelShells(Range):
    """Shells earned for clearing any level."""
    display_name = "Shells per Level"
    range_start = 0
    range_end = 5000
    default = 500


class BonusPetPrice(Range):
    """Percentage of the normal 20,000 and up that bonus pets cost."""
    display_name = "Bonus Pet Price"
    range_start = 5
    range_end = 100
    default = 50


class AlienHealth(Range):
    """Percentage of normal alien health. Does not change Cyrax."""
    display_name = "Alien Health"
    range_start = 25
    range_end = 200
    default = 100


class AlienDelay(Range):
    """Percentage of the normal time between alien attacks. Higher is easier."""
    display_name = "Alien Delay"
    range_start = 50
    range_end = 400
    default = 100


class HungerSpeed(Range):
    """Percentage of the normal speed fish get hungry at. Lower is easier."""
    display_name = "Hunger Speed"
    range_start = 25
    range_end = 200
    default = 100


class EggPricePercent(Range):
    """Percentage of normal egg prices. Lower is easier."""
    display_name = "Egg Price"
    range_start = 25
    range_end = 200
    default = 100


class PriceRandomization(Choice):
    """Base for price randomization options."""
    option_off = 0
    option_mild = 1
    option_wild = 2
    alias_false = 0
    alias_true = 1
    default = 1


class EggPriceRandomization(PriceRandomization):
    """Randomize the egg price of every level.
    Off: Normal prices.
    Mild: 75% to 125% of normal.
    Wild: 50% to 200% of normal."""
    display_name = "Egg Price Randomization"


class FishPriceRandomization(PriceRandomization):
    """Randomize the price of every fish and the star potion.
    Off: Normal prices.
    Mild: 75% to 125% of normal.
    Wild: 50% to 200% of normal."""
    display_name = "Fish Price Randomization"


class FishColors(Choice):
    """Randomize fish colors. Only cosmetic.
    Off: Normal colors.
    Per Kind: Every kind of fish gets one random color for the whole seed.
    Per Fish: Every single fish gets its own random color.
    Rainbow: Every fish keeps changing color."""
    display_name = "Fish Colors"
    option_off = 0
    option_per_kind = 1
    option_per_fish = 2
    option_rainbow = 3
    alias_false = 0
    default = 2


class ShopDiscounts(Range):
    """How many Shop Discounts are in the pool. Each one makes everything but eggs 10% cheaper."""
    display_name = "Shop Discounts"
    range_start = 0
    range_end = 5
    default = 3


class SlowerHungers(Range):
    """How many Slower Hungers are in the pool. Each one makes fish get hungry 10% slower."""
    display_name = "Slower Hungers"
    range_start = 0
    range_end = 5
    default = 3


class FishReviveWeight(Range):
    """Filler weight of Fish Revives, which save you once when all your fish have died."""
    display_name = "Fish Revive Weight"
    range_start = 0
    range_end = 100
    default = 20


class AlienRepellentWeight(Range):
    """Filler weight of Alien Repellents, which skip one alien attack when you press F6."""
    display_name = "Alien Repellent Weight"
    range_start = 0
    range_end = 100
    default = 20


class ShellPackWeight(Range):
    """Filler weight of Shell Packs, worth 5,000 shells."""
    display_name = "Shell Pack Weight"
    range_start = 0
    range_end = 100
    default = 20


class InvisibleTrapWeight(Range):
    """Relative weight of Invisible Fish Traps, which make your fish nearly invisible for a while."""
    display_name = "Invisible Fish Trap Weight"
    range_start = 0
    range_end = 100
    default = 30


class SpeedTrapWeight(Range):
    """Relative weight of Speed Traps, which make your guppies and most other fish race around for a while."""
    display_name = "Speed Trap Weight"
    range_start = 0
    range_end = 100
    default = 30


class WavyTrapWeight(Range):
    """Relative weight of Wavy Screen Traps, which distort the background for a while."""
    display_name = "Wavy Screen Trap Weight"
    range_start = 0
    range_end = 100
    default = 30


class PriceHikeTrapWeight(Range):
    """Relative weight of Price Hike Traps, which make everything but eggs 50% more expensive for a while."""
    display_name = "Price Hike Trap Weight"
    range_start = 0
    range_end = 100
    default = 30


class CoinThiefTrapWeight(Range):
    """Relative weight of Coin Thief Traps, which take a quarter of your money."""
    display_name = "Coin Thief Trap Weight"
    range_start = 0
    range_end = 100
    default = 30


class WeaponDowngradeTrapWeight(Range):
    """Relative weight of Weapon Downgrade Traps, which take away up to 3 weapon levels for a while."""
    display_name = "Weapon Downgrade Trap Weight"
    range_start = 0
    range_end = 100
    default = 30


class BombRainTrapWeight(Range):
    """Relative weight of Bomb Rain Traps, which drop bombs that kill fish unless you click them."""
    display_name = "Bomb Rain Trap Weight"
    range_start = 0
    range_end = 100
    default = 30


class DeathLink(BaseDeathLink):
    """When enough of your fish die, a Death Link is sent to everyone who enabled death link.
    If another player dies, you will receive a death link penalty in your current tank."""

class DeathLinkAmnesty(Range):
    """Number of fish that must die in your tank to send a Death Link to other players."""
    display_name = "Death Link Fish Threshold"
    range_start = 1
    range_end = 100
    default = 10

class DeathLinkEffect(Choice):
    """Choose what happens when you receive a Death Link from another player.
    Kill All Fish: Instantly kills all fish currently in your tank.
    Activate Trap: Queues a random trap."""
    display_name = "Death Link Receive Effect"
    option_kill_all_fish = 0
    option_activate_trap = 1
    default = 0


@dataclass
class InsaniquariumOptions(PerGameCommonOptions):
    starting_tank: StartingTank
    logic_difficulty: LogicDifficulty
    starter_kit: StarterKit
    egg_pieces_per_level: EggPiecesPerLevel
    cyrax_required: CyraxRequired
    time_trial_required: TimeTrialRequired
    challenge_mode_required: ChallengeModeRequired
    upgrade_availability: UpgradeAvailability
    bonus_level_ticket_weight: BonusLevelTicketWeight
    bonus_money_weight: BonusMoneyWeight
    bonus_starting_guppies: BonusStartingGuppies
    include_time_trials: IncludeTimeTrials
    include_challenge_mode: IncludeChallengeMode
    bonus_pet_locations: BonusPetLocations
    aliensanity: Aliensanity
    alien_randomization: AlienRandomization
    trap_chance: TrapChance
    alien_attack_trap_weight: AlienAttackTrapWeight
    famine_trap_weight: FamineTrapWeight
    start_inventory_from_pool: StartInventoryPool
    starting_pet_slots: StartingPetSlots
    pet_slot_items: PetSlotItems
    fish_licenses: FishLicenses
    level_unlocks: LevelUnlocks
    fish_checks: FishChecks
    coin_checks: CoinChecks
    money_checks: MoneyChecks
    money_checks_per_level: MoneyChecksPerLevel
    money_check_step: MoneyCheckStep
    upgrade_checks: UpgradeChecks
    level_clear_checks: LevelClearChecks
    alien_checks_per_type: AlienChecksPerType
    fish_names: FishNames
    time_trial_tiers: TimeTrialTiers
    cyrax_checks: CyraxChecks
    store_checks: StoreChecks
    shell_multiplier: ShellMultiplier
    bonus_round_extra_seconds: BonusRoundExtraSeconds
    level_shells: LevelShells
    bonus_pet_price: BonusPetPrice
    alien_health: AlienHealth
    alien_delay: AlienDelay
    hunger_speed: HungerSpeed
    egg_price_percent: EggPricePercent
    egg_price_randomization: EggPriceRandomization
    fish_price_randomization: FishPriceRandomization
    fish_colors: FishColors
    shop_discounts: ShopDiscounts
    slower_hungers: SlowerHungers
    fish_revive_weight: FishReviveWeight
    alien_repellent_weight: AlienRepellentWeight
    shell_pack_weight: ShellPackWeight
    invisible_trap_weight: InvisibleTrapWeight
    speed_trap_weight: SpeedTrapWeight
    wavy_trap_weight: WavyTrapWeight
    price_hike_trap_weight: PriceHikeTrapWeight
    coin_thief_trap_weight: CoinThiefTrapWeight
    weapon_downgrade_trap_weight: WeaponDowngradeTrapWeight
    bomb_rain_trap_weight: BombRainTrapWeight
    death_link: DeathLink
    death_link_amnesty: DeathLinkAmnesty
    death_link_effect: DeathLinkEffect


insaniquarium_option_groups = [
    OptionGroup("Game Options", [
        StartingTank,
        LogicDifficulty,
        StarterKit,
        UpgradeAvailability,
        StartingPetSlots,
        PetSlotItems,
        FishLicenses,
        LevelUnlocks,
    ]),
    OptionGroup("Victory Conditions", [
        CyraxRequired,
        TimeTrialRequired,
        ChallengeModeRequired,
    ]),
    OptionGroup("Included Locations", [
        EggPiecesPerLevel,
        IncludeTimeTrials,
        IncludeChallengeMode,
        BonusPetLocations,
        Aliensanity,
        AlienRandomization,
        FishChecks,
        CoinChecks,
        MoneyChecks,
        MoneyChecksPerLevel,
        MoneyCheckStep,
        UpgradeChecks,
        LevelClearChecks,
        AlienChecksPerType,
        TimeTrialTiers,
        CyraxChecks,
        StoreChecks,
    ]),
    OptionGroup("Bonus Items", [ 
        BonusStartingGuppies,
        BonusMoneyWeight,
        BonusLevelTicketWeight,
        ShopDiscounts,
        SlowerHungers,
        FishReviveWeight,
        AlienRepellentWeight,
        ShellPackWeight,
    ]),
    OptionGroup("Traps", [
        TrapChance,
        AlienAttackTrapWeight,
        FamineTrapWeight,
        InvisibleTrapWeight,
        SpeedTrapWeight,
        WavyTrapWeight,
        PriceHikeTrapWeight,
        CoinThiefTrapWeight,
        WeaponDowngradeTrapWeight,
        BombRainTrapWeight,
    ]),
    OptionGroup("Difficulty", [
        AlienHealth,
        AlienDelay,
        HungerSpeed,
        EggPricePercent,
    ]),
    OptionGroup("Shells", [
        ShellMultiplier,
        BonusRoundExtraSeconds,
        LevelShells,
        BonusPetPrice,
    ]),
    OptionGroup("Prices, Colors and Names", [
        EggPriceRandomization,
        FishPriceRandomization,
        FishColors,
        FishNames,
    ]),
    OptionGroup("Death Link", [
        DeathLink,
        DeathLinkAmnesty,
        DeathLinkEffect,
    ], start_collapsed=True),
]


insaniquarium_option_presets = {
    "Gentle": {
        "starting_tank": "tank_1",
        "logic_difficulty": "casual",
        "starter_kit": "generous",
        "upgrade_availability": "always",
        "starting_pet_slots": 1,
        "alien_randomization": "vanilla",
        "include_challenge_mode": False,
        "bonus_starting_guppies": 10,
        "trap_chance": 0,
        "alien_health": 75,
        "alien_delay": 150,
        "hunger_speed": 75,
        "egg_price_percent": 75,
        "shell_multiplier": 400,
        "egg_price_randomization": "off",
        "fish_price_randomization": "off",
    },
    "Insane": {
        "logic_difficulty": "expert",
        "starter_kit": "none",
        "upgrade_availability": "normal_price",
        "time_trial_required": True,
        "challenge_mode_required": True,
        "alien_randomization": "chaos",
        "bonus_starting_guppies": 0,
        "trap_chance": 60,
        "alien_health": 150,
        "alien_delay": 75,
        "hunger_speed": 125,
        "egg_price_randomization": "wild",
        "fish_price_randomization": "wild",
        "shop_discounts": 0,
        "slower_hungers": 0,
    },
}
