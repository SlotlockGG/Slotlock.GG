"""Export Bloodstained's static region and location logic as constexpr C++ data."""

from __future__ import annotations

import argparse
import dataclasses
import json
from enum import IntEnum, IntFlag
from pathlib import Path

from rule_builder.cpp_rule_exporter import cpp_string_literal, render_cpp_rule_header
from rule_builder.rules import Has, Rule, True_
from rule_builder.static_rule_exporter import StaticRuleGraph, compile_static_rules

from . import items, locations, logic
from .content_policy import DLC_PACKS


class DifficultyMask(IntFlag):
    """Game difficulties sharing static topology and access rules."""

    NORMAL = 1
    HARD = 2
    NIGHTMARE = 4
    ALL = NORMAL | HARD | NIGHTMARE


class TrackerLocationType(IntEnum):
    """Location categories consumed by the native map tracker."""

    CHEST = 0
    ENEMY = 1
    WALL = 2


@dataclasses.dataclass(frozen=True)
class TrackerEntrance:
    """A directed region connection and its compiled access-rule node."""

    source: int
    target: int
    rule: int
    difficulties: DifficultyMask


@dataclasses.dataclass(frozen=True)
class TrackerEvent:
    """A derived logical item unlocked by source-region reachability."""

    source: int
    item: int
    rule: int
    difficulties: DifficultyMask


@dataclasses.dataclass(frozen=True)
class TrackerLocation:
    """A location associated with a region and compiled access-rule node."""

    id: int
    name: str
    region: int
    room: str
    rule: int
    type: TrackerLocationType
    difficulties: DifficultyMask
    map_x: float
    map_z: float
    has_map_position: bool
    prefer_native_marker: bool


@dataclasses.dataclass(frozen=True)
class TrackerRoom:
    """A room and its visible cells in the game's integer minimap grid."""

    name: str
    x: int
    z: int
    width: int
    height: int
    hidden_cells: tuple[int, ...]
    out_of_map: bool


@dataclasses.dataclass(frozen=True)
class BloodstainedTrackerData:
    """Complete static tracker data ready for native-code rendering."""

    rule_graph: StaticRuleGraph
    regions: tuple[str, ...]
    region_rooms: tuple[str, ...]
    rooms: tuple[TrackerRoom, ...]
    entrances: tuple[TrackerEntrance, ...]
    events: tuple[TrackerEvent, ...]
    locations: tuple[TrackerLocation, ...]
    start_region: int


@dataclasses.dataclass(frozen=True)
class _PendingEntrance:
    source: str
    target: str
    rule_name: str
    difficulties: DifficultyMask


@dataclasses.dataclass(frozen=True)
class _PendingLocation:
    data: locations.RitualLocationData
    region: str
    room: str
    rule_name: str
    difficulties: DifficultyMask


@dataclasses.dataclass(frozen=True)
class _PendingEvent:
    source: str
    item_name: str
    rule_name: str
    difficulties: DifficultyMask


_DIFFICULTY_VARIANTS = (DifficultyMask.NORMAL, DifficultyMask.HARD, DifficultyMask.NIGHTMARE)

_ROOM_DATA_PATH = Path(__file__).with_name("data") / "PB_DT_RoomMaster.json"
_ROOM_MASK_PATH = Path(__file__).with_name("data") / "TrackerRoomMasks.json"
_WALL_POSITION_PATH = Path(__file__).with_name("data") / "TrackerWallPositions.json"
_CHEST_POSITION_PATH = Path(__file__).with_name("data") / "TrackerChestPositions.json"
_ITEM_TRANSLATION_PATH = Path(__file__).with_name("data") / "translation" / "Item.json"
_SHARD_TRANSLATION_PATH = Path(__file__).with_name("data") / "translation" / "Shard.json"
_ITEM_CATALOG_PATH = Path(__file__).with_name("data") / "PB_DT_ItemMaster.json"
_ITEM_TRANSLATIONS = json.loads(_ITEM_TRANSLATION_PATH.read_text(encoding="utf-8"))
_SHARD_TRANSLATIONS = json.loads(_SHARD_TRANSLATION_PATH.read_text(encoding="utf-8"))
_ITEM_CATALOG_IDS = frozenset(json.loads(_ITEM_CATALOG_PATH.read_text(encoding="utf-8"))[0]["Rows"])
_NATIVE_ITEM_IDS_BY_NAME = {
    display_name: native_id
    for native_id, display_name in (_ITEM_TRANSLATIONS | _SHARD_TRANSLATIONS).items()
}
_MAP_TILE_WIDTH = 12.6
_MAP_TILE_HEIGHT = 7.2
_ROOM_WORLD_WIDTH = 1260.0
_ROOM_WORLD_HEIGHT = 720.0


def _native_item_id(item_name: str) -> str:
    """Resolve an AP display name to the game's authoritative item-catalog row."""
    return _NATIVE_ITEM_IDS_BY_NAME.get(item_name, item_name)


def _item_identifier_bindings() -> tuple[tuple[int, str, str], ...]:
    """Return and validate every AP protocol ID, native catalog ID, and display alias."""
    bindings = tuple(
        (item.id, _native_item_id(item.name), item.name)
        for item in sorted(items.STANDARD_RITUAL_ITEMS.values(), key=lambda item: item.id)
    )
    native_names = [native_name for _item_id, native_name, _display_name in bindings]
    display_names = [display_name for _item_id, _native_name, display_name in bindings]
    if len(set(native_names)) != len(native_names):
        raise ValueError("AP items contain duplicate native catalog identifiers")
    if len(set(display_names)) != len(display_names):
        raise ValueError("AP items contain duplicate display-name aliases")

    pseudo_items = {"500G", "1000G", "2000G"}
    unresolved = sorted(
        (display_name, native_name)
        for _item_id, native_name, display_name in bindings
        if display_name not in pseudo_items and native_name not in _ITEM_CATALOG_IDS
    )
    if unresolved:
        raise ValueError(f"AP items lack native catalog identifiers: {unresolved}")
    return bindings


def _progressive_item_bindings() -> tuple[tuple[int, str, tuple[str, ...]], ...]:
    """Return progressive protocol IDs and their receipt-ordered native levels."""
    bindings = tuple(
        (
            items.ALL_RITUAL_ITEMS[progressive_name].id,
            progressive_name,
            tuple(_native_item_id(level_name) for level_name in levels),
        )
        for progressive_name, levels in items.PROGRESSIVE_ITEM_LEVELS.items()
    )
    bindings = tuple(sorted(bindings))
    standard_ids = {item_id for item_id, _native_name, _display_name in _item_identifier_bindings()}
    progressive_ids = {item_id for item_id, _display_name, _levels in bindings}
    if len(progressive_ids) != len(bindings) or standard_ids & progressive_ids:
        raise ValueError("Progressive AP item protocol IDs are not unique")
    if any(len(levels) < 2 for _item_id, _display_name, levels in bindings):
        raise ValueError("Every progressive item must contain at least two levels")
    unresolved = sorted(
        native_name
        for _item_id, _display_name, levels in bindings
        for native_name in levels
        if native_name not in _ITEM_CATALOG_IDS
    )
    if unresolved:
        raise ValueError(f"Progressive items lack native catalog identifiers: {unresolved}")
    return bindings


def _paid_dlc_item_bindings() -> tuple[tuple[int, str, str, str, bool], ...]:
    """Return native client entitlement metadata for every optional paid-DLC item."""
    bindings = tuple(
        (
            items.ITEM_NAME_TO_ID[(_ITEM_TRANSLATIONS | _SHARD_TRANSLATIONS)[item.native_id]],
            item.native_id,
            pack.dlc_key,
            item.category,
            item.is_shard,
        )
        for pack in DLC_PACKS
        for item in pack.items
    )
    if len({item_id for item_id, *_rest in bindings}) != len(bindings):
        raise ValueError("Paid-DLC item bindings contain duplicate protocol IDs")
    return tuple(sorted(bindings))


def build_tracker_data() -> BloodstainedTrackerData:
    """Build the shared adapted logic and collapse matching difficulty records."""
    named_rules: dict[str, Rule] = {}
    pending_entrances: list[_PendingEntrance] = []
    pending_locations: list[_PendingLocation] = []
    pending_events: list[_PendingEvent] = []
    region_rooms: dict[str, str] = {}

    for difficulty in _DIFFICULTY_VARIANTS:
        model = _logic_for_tracker(difficulty)
        connections = [(edge.source, edge.target, edge.rule) for edge in model.edges]
        difficulty_region_rooms = model.region_rooms
        region_rooms.update(difficulty_region_rooms)
        for source, target, rule in connections:
            entrance_name = f"{source} to {target}"
            rule_name = f"entrance:{difficulty.name}:{entrance_name}"
            named_rules[rule_name] = rule
            pending_entrances.append(_PendingEntrance(source, target, rule_name, difficulty))

        for event in model.events:
            rule_name = f"event:{difficulty.name}:{event.name}"
            named_rules[rule_name] = event.rule
            named_rules[f"event-item:{event.name}"] = Has(event.name)
            pending_events.append(_PendingEvent(event.source, event.name, rule_name, difficulty))

        for location_name, location_data in locations.ALL_RITUAL_LOCATIONS.items():
            check_region = _location_check_region(location_data)
            if check_region not in difficulty_region_rooms:
                continue
            rule_name = f"location:{location_name}"
            named_rules[rule_name] = True_()
            pending_locations.append(
                _PendingLocation(location_data, check_region, difficulty_region_rooms[check_region], rule_name, difficulty)
            )

    rule_graph = compile_static_rules(named_rules)
    rule_nodes = {rule.name: rule.node for rule in rule_graph.rules}
    region_names = sorted(
        {entrance.source for entrance in pending_entrances}
        | {entrance.target for entrance in pending_entrances}
        | {event.source for event in pending_events}
        | {location.region for location in pending_locations}
    )
    region_indices = {name: index for index, name in enumerate(region_names)}
    wall_positions = _load_wall_positions()
    chest_positions = _load_chest_positions()

    combined_entrances: dict[tuple[int, int, int], DifficultyMask] = {}
    for entrance in pending_entrances:
        key = (region_indices[entrance.source], region_indices[entrance.target], rule_nodes[entrance.rule_name])
        combined_entrances[key] = combined_entrances.get(key, DifficultyMask(0)) | entrance.difficulties

    item_indices = {name: index for index, name in enumerate(rule_graph.items)}
    combined_events: dict[tuple[int, int, int], DifficultyMask] = {}
    for event in pending_events:
        key = (
            region_indices[event.source],
            item_indices[event.item_name],
            rule_nodes[event.rule_name],
        )
        combined_events[key] = combined_events.get(key, DifficultyMask(0)) | event.difficulties

    combined_locations: dict[
        tuple[int, str, int, str, int, TrackerLocationType, float, float, bool, bool], DifficultyMask
    ] = {}
    for location in pending_locations:
        location_type = TrackerLocationType[location.data.type.name]
        physical_name = _base_native_location_name(location.data.native_name)
        if location_type == TrackerLocationType.CHEST:
            chest_position = chest_positions.get(physical_name)
            map_x, map_z, prefer_native_marker = chest_position or (0.0, 0.0, False)
            has_map_position = chest_position is not None
        else:
            position = wall_positions.get(physical_name)
            map_x, map_z = position or (0.0, 0.0)
            prefer_native_marker = False
            has_map_position = position is not None
        key = (
            location.data.id,
            location.data.name,
            region_indices[location.region],
            location.room,
            rule_nodes[location.rule_name],
            location_type,
            map_x,
            map_z,
            has_map_position,
            prefer_native_marker,
        )
        combined_locations[key] = combined_locations.get(key, DifficultyMask(0)) | location.difficulties

    expected_location_ids = {location.id for location in locations.ALL_RITUAL_LOCATIONS.values()}
    exported_location_ids = {key[0] for key in combined_locations}
    if exported_location_ids != expected_location_ids:
        missing = sorted(expected_location_ids - exported_location_ids)
        unknown = sorted(exported_location_ids - expected_location_ids)
        raise ValueError(f"Tracker location coverage differs from APWorld; missing={missing}, unknown={unknown}")

    entrances = tuple(
        TrackerEntrance(source, target, rule, difficulty)
        for (source, target, rule), difficulty in sorted(combined_entrances.items())
    )
    tracker_events = tuple(
        TrackerEvent(source, item, rule, difficulty)
        for (source, item, rule), difficulty in sorted(combined_events.items())
    )
    tracker_locations = tuple(
        TrackerLocation(location_id, name, region, room, rule, location_type, difficulty, map_x, map_z,
                        has_map_position, prefer_native_marker)
        for (location_id, name, region, room, rule, location_type, map_x, map_z, has_map_position,
             prefer_native_marker), difficulty
        in sorted(combined_locations.items())
    )
    return BloodstainedTrackerData(
        rule_graph=rule_graph,
        regions=tuple(region_names),
        region_rooms=tuple(region_rooms.get(name, "") for name in region_names),
        rooms=_load_rooms(),
        entrances=entrances,
        events=tracker_events,
        locations=tracker_locations,
        start_region=region_indices["SIP_000_START"],
    )


def render_tracker_data_header(data: BloodstainedTrackerData) -> str:
    """Render Bloodstained topology and location metadata as a C++20 header."""
    region_lines = [f"    {cpp_string_literal(region)}," for region in data.regions]
    region_room_lines = [f"    {cpp_string_literal(room)}," for room in data.region_rooms]
    entrance_lines = [
        "    EntranceData{"
        f"{entrance.source}u, {entrance.target}u, {entrance.rule}u, {int(entrance.difficulties)}u}},"
        for entrance in data.entrances
    ]
    event_lines = [
        "    EventData{"
        f"{event.source}u, {event.item}u, {event.rule}u, {int(event.difficulties)}u}},"
        for event in data.events
    ]
    location_lines = [
        "    LocationData{"
        f"{location.id}ull, {cpp_string_literal(location.name)}, {location.region}u, "
        f"{cpp_string_literal(location.room)}, {location.rule}u, "
        f"LocationType::{location.type.name}, {int(location.difficulties)}u, "
        f"{location.map_x:.6f}f, {location.map_z:.6f}f, {str(location.has_map_position).lower()}, "
        f"{str(location.prefer_native_marker).lower()}}},"
        for location in data.locations
    ]
    room_lines: list[str] = []
    hidden_cell_lines: list[str] = []
    hidden_cell_offset = 0
    for room in data.rooms:
        room_lines.append(
            "    RoomMapData{"
            f"{cpp_string_literal(room.name)}, {room.x}, {room.z}, {room.width}u, {room.height}u, "
            f"{hidden_cell_offset}u, {len(room.hidden_cells)}u, {str(room.out_of_map).lower()}}},"
        )
        hidden_cell_lines.extend(f"    {cell}u," for cell in room.hidden_cells)
        hidden_cell_offset += len(room.hidden_cells)
    native_traversal_item_lines = [
        "    NativeTraversalItemData{"
        f"{cpp_string_literal(native_id)}, {cpp_string_literal(item_name)}}},"
        for native_id, item_name in _native_traversal_items(data)
    ]
    item_binding_lines = [
        "    ItemIdentifierBinding{"
        f"{item_id}ull, {cpp_string_literal(native_name)}, {cpp_string_literal(display_name)}}},"
        for item_id, native_name, display_name in _item_identifier_bindings()
    ]
    progressive_item_lines: list[str] = []
    progressive_level_lines: list[str] = []
    progressive_level_offset = 0
    for item_id, display_name, levels in _progressive_item_bindings():
        progressive_item_lines.append(
            "    ProgressiveItemBinding{"
            f"{item_id}ull, {cpp_string_literal(display_name)}, "
            f"{progressive_level_offset}u, {len(levels)}u}},"
        )
        progressive_level_lines.extend(
            f"    {cpp_string_literal(native_name)},"
            for native_name in levels
        )
        progressive_level_offset += len(levels)
    paid_dlc_item_lines = [
        "    PaidDlcItemBinding{"
        f"{item_id}ull, {cpp_string_literal(native_name)}, {cpp_string_literal(dlc_key)}, "
        f"ItemCatalogCategory::{category}, {str(is_shard).lower()}}},"
        for item_id, native_name, dlc_key, category, is_shard in _paid_dlc_item_bindings()
    ]
    location_binding_lines = [
        f"    IdentifierBinding{{{location.id}ull, {cpp_string_literal(location.native_name)}}},"
        for location in sorted(locations.ALL_RITUAL_LOCATIONS.values(), key=lambda location: location.id)
    ]
    return "\n".join(
        [
            "// Generated by worlds/bloodstained_rotn/tracker_export.py. Do not edit by hand.",
            "#pragma once",
            "",
            "#include <array>",
            "#include <cstdint>",
            "#include <string_view>",
            "",
            '#include "TrackerRules.generated.h"',
            "",
            "namespace bloodstained::tracker::generated {",
            "",
            "enum class LocationType : std::uint8_t { CHEST, ENEMY, WALL };",
            "enum class ItemCatalogCategory : std::uint8_t {",
            "    WEAPON, HEAD, BODY, ACCESSORY1, MUFFLER, TRIGGERSHARD, FAMILIARSHARD",
            "};",
            "",
            "struct RoomMapData {",
            "    std::string_view name;",
            "    std::int16_t x;",
            "    std::int16_t z;",
            "    std::uint16_t width;",
            "    std::uint16_t height;",
            "    std::uint16_t hidden_cell_offset;",
            "    std::uint16_t hidden_cell_count;",
            "    bool out_of_map;",
            "};",
            "",
            "struct EntranceData {",
            "    std::uint32_t source;",
            "    std::uint32_t target;",
            "    std::uint32_t rule;",
            "    std::uint8_t difficulties;",
            "};",
            "",
            "struct EventData {",
            "    std::uint32_t source;",
            "    std::uint32_t item;",
            "    std::uint32_t rule;",
            "    std::uint8_t difficulties;",
            "};",
            "",
            "struct LocationData {",
            "    std::uint64_t id;",
            "    std::string_view name;",
            "    std::uint32_t region;",
            "    std::string_view room;",
            "    std::uint32_t rule;",
            "    LocationType type;",
            "    std::uint8_t difficulties;",
            "    float map_x;",
            "    float map_z;",
            "    bool has_map_position;",
            "    bool prefer_native_marker;",
            "};",
            "",
            "struct NativeTraversalItemData {",
            "    std::string_view native_id;",
            "    std::string_view item_name;",
            "};",
            "",
            "struct IdentifierBinding {",
            "    std::uint64_t id;",
            "    std::string_view native_name;",
            "};",
            "",
            "struct ItemIdentifierBinding {",
            "    std::uint64_t id;",
            "    std::string_view native_name;",
            "    std::string_view display_name;",
            "};",
            "",
            "struct ProgressiveItemBinding {",
            "    std::uint64_t id;",
            "    std::string_view display_name;",
            "    std::uint16_t level_offset;",
            "    std::uint16_t level_count;",
            "};",
            "",
            "struct PaidDlcItemBinding {",
            "    std::uint64_t id;",
            "    std::string_view native_name;",
            "    std::string_view dlc_key;",
            "    ItemCatalogCategory category;",
            "    bool is_shard;",
            "};",
            "",
            f"inline constexpr std::uint32_t START_REGION = {data.start_region}u;",
            "",
            "// Every item referenced by an entrance rule can change logical traversal.",
            "inline constexpr const auto& TRAVERSAL_ITEMS = ITEMS;",
            "",
            "// Native catalog IDs and their AP names for vanilla progression compatibility.",
            *_cpp_array(
                "NativeTraversalItemData", "TRAVERSAL_NATIVE_ITEMS", native_traversal_item_lines
            ),
            "",
            "// Stable AP protocol IDs bound to the native names used by the mod.",
            *_cpp_array("ItemIdentifierBinding", "ITEM_BINDINGS", item_binding_lines),
            "",
            "// Protocol-only progressive items and their receipt-ordered native equipment levels.",
            *_cpp_array("ProgressiveItemBinding", "PROGRESSIVE_ITEM_BINDINGS", progressive_item_lines),
            "",
            *_cpp_array("std::string_view", "PROGRESSIVE_ITEM_LEVELS", progressive_level_lines),
            "",
            "// Paid content is never bundled; these bindings drive runtime entitlement checks.",
            *_cpp_array("PaidDlcItemBinding", "PAID_DLC_ITEM_BINDINGS", paid_dlc_item_lines),
            "",
            *_cpp_array("IdentifierBinding", "LOCATION_BINDINGS", location_binding_lines),
            "",
            *_cpp_array("std::string_view", "REGIONS", region_lines),
            "",
            *_cpp_array("std::string_view", "REGION_ROOMS", region_room_lines),
            "",
            *_cpp_array("RoomMapData", "ROOMS", room_lines),
            "",
            "// One-based room assignments omitted by the native map renderer.",
            *_cpp_array("std::uint16_t", "HIDDEN_ROOM_CELLS", hidden_cell_lines),
            "",
            *_cpp_array("EntranceData", "ENTRANCES", entrance_lines),
            "",
            *_cpp_array("EventData", "EVENTS", event_lines),
            "",
            *_cpp_array("LocationData", "LOCATIONS", location_lines),
            "",
            "}  // namespace bloodstained::tracker::generated",
            "",
        ]
    )


def get_tracker_coverage(data: BloodstainedTrackerData) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return logical regions without rooms and referenced rooms without minimap geometry."""
    room_names = {room.name for room in data.rooms}
    regions_without_rooms = tuple(
        region for region, room in zip(data.regions, data.region_rooms, strict=True) if not room
    )
    missing_room_geometry = tuple(sorted({room for room in data.region_rooms if room and room not in room_names}))
    return regions_without_rooms, missing_room_geometry


def _native_traversal_items(data: BloodstainedTrackerData) -> tuple[tuple[str, str], ...]:
    """Map stable native item and shard catalog IDs to AP traversal-item names."""
    traversal_items = set(data.rule_graph.items)
    return tuple(
        sorted(
            (internal_id, item_name)
            for internal_id, item_name in (_ITEM_TRANSLATIONS | _SHARD_TRANSLATIONS).items()
            if item_name in traversal_items
        )
    )


def export_tracker_headers(output_directory: Path) -> BloodstainedTrackerData:
    """Generate the native rule and tracker-data headers in an existing directory."""
    if not output_directory.is_dir():
        raise NotADirectoryError(output_directory)
    data = build_tracker_data()
    rule_header = render_cpp_rule_header(
        data.rule_graph,
        "bloodstained::tracker::generated",
        generated_by="worlds/bloodstained_rotn/tracker_export.py",
        runtime_header="TrackerRuleEvaluator.h",
        runtime_namespace="bloodstained::tracker",
        include_named_rules=False,
    )
    (output_directory / "TrackerRules.generated.h").write_text(rule_header, encoding="utf-8", newline="\n")
    (output_directory / "TrackerData.generated.h").write_text(
        render_tracker_data_header(data),
        encoding="utf-8",
        newline="\n",
    )
    return data


def _logic_for_tracker(difficulty: DifficultyMask) -> logic.LogicModel:
    difficulty_name = {
        DifficultyMask.NORMAL: "normal",
        DifficultyMask.HARD: "hard",
        DifficultyMask.NIGHTMARE: "nightmare",
    }[difficulty]
    extra_checks = {
        logic.location_check_region(
            location.native_name,
            enemy=location.type == locations.LocationType.ENEMY,
        ): location.region
        for location in locations.WALL_AND_CHEST_LOCATIONS.values()
    }
    return logic.build_logic_model(difficulty_name, extra_checks)


def _location_check_region(location: locations.RitualLocationData) -> str:
    return logic.location_check_region(
        location.native_name,
        enemy=location.type == locations.LocationType.ENEMY,
    )


def _load_rooms() -> tuple[TrackerRoom, ...]:
    with _ROOM_DATA_PATH.open(encoding="utf-8") as room_file:
        rows = json.load(room_file)[0]["Rows"]
    with _ROOM_MASK_PATH.open(encoding="utf-8") as mask_file:
        room_masks = json.load(mask_file)["rooms"]

    unknown_mask_rooms = set(room_masks) - set(rows)
    if unknown_mask_rooms:
        raise ValueError(f"Room masks reference unknown rooms: {sorted(unknown_mask_rooms)}")

    for name, hidden_cells in room_masks.items():
        cell_count = rows[name]["AreaWidthSize"] * rows[name]["AreaHeightSize"]
        if any(cell < 1 or cell > cell_count for cell in hidden_cells):
            raise ValueError(f"Room mask for {name} contains a cell outside 1..{cell_count}")

    return tuple(
        TrackerRoom(
            name=name,
            x=round(row["OffsetX"] / _MAP_TILE_WIDTH),
            z=round(row["OffsetZ"] / _MAP_TILE_HEIGHT),
            width=row["AreaWidthSize"],
            height=row["AreaHeightSize"],
            hidden_cells=tuple(sorted(set(room_masks.get(name, ())))),
            out_of_map=row["OutOfMap"],
        )
        for name, row in sorted(rows.items())
    )


def _load_wall_positions() -> dict[str, tuple[float, float]]:
    """Load authoritative room-local wall actor positions as native minimap tile coordinates."""
    with _WALL_POSITION_PATH.open(encoding="utf-8") as position_file:
        position_rows = json.load(position_file)

    wall_locations = {
        location.native_name: location
        for location in locations.ALL_RITUAL_LOCATIONS.values()
        if location.type == locations.LocationType.WALL
    }
    if set(position_rows) != set(wall_locations):
        missing = sorted(set(wall_locations) - set(position_rows))
        unknown = sorted(set(position_rows) - set(wall_locations))
        raise ValueError(f"Wall positions differ from AP locations; missing={missing}, unknown={unknown}")

    positions: dict[str, tuple[float, float]] = {}
    for name, row in position_rows.items():
        if row["room"] != wall_locations[name].region:
            raise ValueError(
                f"Wall position for {name} references {row['room']}, expected {wall_locations[name].region}"
            )
        positions[name] = (float(row["x"]) / _ROOM_WORLD_WIDTH, float(row["z"]) / _ROOM_WORLD_HEIGHT)
    return positions


def _base_native_location_name(name: str) -> str:
    """Collapse expanded AP chest slots onto their single physical actor."""
    if len(name) >= 2 and name[-2] == "." and name[-1].isdigit():
        return name[:-2]
    return name


def _load_chest_positions() -> dict[str, tuple[float, float, bool]]:
    """Load room-local fallback positions for physical chests and non-native capacity pickups."""
    with _CHEST_POSITION_PATH.open(encoding="utf-8") as position_file:
        position_rows = json.load(position_file)

    chest_rooms = {
        _base_native_location_name(location.native_name): location.region
        for location in locations.ALL_RITUAL_LOCATIONS.values()
        if location.type == locations.LocationType.CHEST
    }
    unknown = sorted(set(position_rows) - set(chest_rooms))
    if unknown:
        raise ValueError(f"Chest positions reference unknown AP locations: {unknown}")

    positions: dict[str, tuple[float, float, bool]] = {}
    for name, row in position_rows.items():
        if row["room"] != chest_rooms[name]:
            raise ValueError(f"Chest position for {name} references {row['room']}, expected {chest_rooms[name]}")
        # Most actors project directly into the room's minimap rectangle. A few
        # intentionally offscreen actors sit just beyond the room bounds in
        # world space; those records carry an explicit, room-local map override.
        positions[name] = (
            float(row.get("map_x", float(row["x"]) / _ROOM_WORLD_WIDTH)),
            float(row.get("map_z", float(row["z"]) / _ROOM_WORLD_HEIGHT)),
            bool(row.get("fallback_only", False)),
        )
    return positions


def _cpp_array(element_type: str, name: str, lines: list[str]) -> list[str]:
    return [
        f"inline constexpr std::array<{element_type}, {len(lines)}> {name} = {{{{",
        *lines,
        "}};",
    ]


def main() -> None:
    """Run the Bloodstained tracker exporter from the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_directory", type=Path, help="Directory receiving the generated C++ headers")
    args = parser.parse_args()
    data = export_tracker_headers(args.output_directory)
    regions_without_rooms, missing_room_geometry = get_tracker_coverage(data)
    print(
        f"Exported {len(data.rule_graph.nodes)} rule nodes, {len(data.regions)} regions, {len(data.rooms)} rooms, "
        f"{len(data.entrances)} entrances, {len(data.locations)} tracker locations, "
        f"{len(items.ITEM_NAME_TO_ID)} item bindings, and {len(locations.LOCATION_NAME_TO_ID)} location bindings; "
        f"{len(regions_without_rooms)} check-only regions have no room and "
        f"{len(missing_room_geometry)} referenced rooms lack minimap geometry"
    )
    if missing_room_geometry:
        print("Rooms missing minimap geometry: " + ", ".join(missing_room_geometry))


if __name__ == "__main__":
    main()
