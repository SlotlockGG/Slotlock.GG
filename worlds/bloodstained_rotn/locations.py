from __future__ import annotations

from dataclasses import dataclass
from collections import defaultdict
from typing import TYPE_CHECKING
from enum import Enum

from BaseClasses import Location

from . import items, logic, regions
from .content_expansion import (
    CHEST_LOCATIONS,
    ENEMY_LOCATION_NAMES,
    EQUIPMENT_ITEMS,
    SPECIAL_ENEMY_LOCATIONS,
    WALL_LOCATIONS,
)
from .content_policy import PAID_DLC_NATIVE_ITEM_IDS, enabled_dlc_native_item_ids

if TYPE_CHECKING:
    from .world import RitualWorld


class LocationType(Enum):
    CHEST = 0
    ENEMY = 1
    WALL = 2
    EVENT = 3

@dataclass
class RitualLocationData:
    id: int
    name: str
    region: str
    type: LocationType
    item_count: int = 1
    internal_name: str = ""

    @property
    def native_name(self) -> str:
        return self.internal_name or self.name

"""
Areas Decoded
"SIP": "Galleon Minerva",
"VIL": "Village",
"ENT": "Entrance",
"GDN": "Garden of Silence",
"SAN": "Dian Cecht Cathedral",
"LIB": "Livre Ex Machina",
"TWR": "Tower of Twin Dragons",
"TRN": "Runaway Train",
"TAR": "Secret Sorcery Lab",
"BIG": "Den of Behemoths",
"JPN": "Oriental Sorcery Lab",
"UGD": "Forbidden Underground Waterway",
"RVA": "Inferno Cave",
"SND": "Hidden Desert",
"ARC": "Underground Sorcery Lab",
"ICE": "Glacial Tomb",
"EBT": "8 Bit Nightmare",
"JRN": "The Tunnels",
"LBP": "Bael Arena",
"BKR": "Millionaires Room",
"K2C": "Dead Lands",
"KNG": "Hall of Termination",
"""


BLUE_AND_GREEN_CHESTS = {
    "Treasurebox_SIP000_Tutorial.0": RitualLocationData(id=0xb100d, name="Treasurebox_SIP000_Tutorial.0", type=LocationType.CHEST, region="m01SIP_000"),
    "Treasurebox_SIP000_Tutorial.1": RitualLocationData(id=0xb100e, name="Treasurebox_SIP000_Tutorial.1", type=LocationType.CHEST, region="m01SIP_000"),
    "Treasurebox_SIP002_1": RitualLocationData(id=0xb100f, name="Treasurebox_SIP002_1", type=LocationType.CHEST, region="m01SIP_002"),
    "Treasurebox_SIP003_1": RitualLocationData(id=0xb1010, name="Treasurebox_SIP003_1", type=LocationType.CHEST, region="m01SIP_003"),
    "Treasurebox_SIP004_1": RitualLocationData(id=0xb1011, name="Treasurebox_SIP004_1", type=LocationType.CHEST, region="m01SIP_004"),
    "Treasurebox_SIP005_1": RitualLocationData(id=0xb1012, name="Treasurebox_SIP005_1", type=LocationType.CHEST, region="m01SIP_005"),
    "Treasurebox_SIP005_2": RitualLocationData(id=0xb1013, name="Treasurebox_SIP005_2", type=LocationType.CHEST, region="m01SIP_005"),
    "Treasurebox_SIP006_1": RitualLocationData(id=0xb1014, name="Treasurebox_SIP006_1", type=LocationType.CHEST, region="m01SIP_006"),
    "Treasurebox_SIP007_1": RitualLocationData(id=0xb1015, name="Treasurebox_SIP007_1", type=LocationType.CHEST, region="m01SIP_007"),
    "Treasurebox_SIP007_2": RitualLocationData(id=0xb1016, name="Treasurebox_SIP007_2", type=LocationType.CHEST, region="m01SIP_007"),
    "Treasurebox_SIP009_1.0": RitualLocationData(id=0xb1017, name="Treasurebox_SIP009_1.0", type=LocationType.CHEST, region="m01SIP_009"),
    "Treasurebox_SIP009_1.1": RitualLocationData(id=0xb1018, name="Treasurebox_SIP009_1.1", type=LocationType.CHEST, region="m01SIP_009"),
    "Treasurebox_SIP009_1.2": RitualLocationData(id=0xb1019, name="Treasurebox_SIP009_1.2", type=LocationType.CHEST, region="m01SIP_009"),
    "Treasurebox_SIP009_1.3": RitualLocationData(id=0xb101a, name="Treasurebox_SIP009_1.3", type=LocationType.CHEST, region="m01SIP_009"),
    "Treasurebox_SIP011_1": RitualLocationData(id=0xb101b, name="Treasurebox_SIP011_1", type=LocationType.CHEST, region="m01SIP_011"),
    "Treasurebox_SIP011_2.0": RitualLocationData(id=0xb101c, name="Treasurebox_SIP011_2.0", type=LocationType.CHEST, region="m01SIP_011"),
    "Treasurebox_SIP011_2.1": RitualLocationData(id=0xb101d, name="Treasurebox_SIP011_2.1", type=LocationType.CHEST, region="m01SIP_011"),
    "Treasurebox_SIP011_2.2": RitualLocationData(id=0xb101e, name="Treasurebox_SIP011_2.2", type=LocationType.CHEST, region="m01SIP_011"),
    "Treasurebox_SIP011_2.3": RitualLocationData(id=0xb101f, name="Treasurebox_SIP011_2.3", type=LocationType.CHEST, region="m01SIP_011"),
    "Treasurebox_SIP011_3": RitualLocationData(id=0xb1020, name="Treasurebox_SIP011_3", type=LocationType.CHEST, region="m01SIP_011"),
    "Treasurebox_SIP011_4": RitualLocationData(id=0xb1021, name="Treasurebox_SIP011_4", type=LocationType.CHEST, region="m01SIP_011"),
    "Treasurebox_SIP012_1.0": RitualLocationData(id=0xb1022, name="Treasurebox_SIP012_1.0", type=LocationType.CHEST, region="m01SIP_012"),
    "Treasurebox_SIP012_1.1": RitualLocationData(id=0xb1023, name="Treasurebox_SIP012_1.1", type=LocationType.CHEST, region="m01SIP_012"),
    "Treasurebox_SIP012_1.2": RitualLocationData(id=0xb1024, name="Treasurebox_SIP012_1.2", type=LocationType.CHEST, region="m01SIP_012"),
    "Treasurebox_SIP012_1.3": RitualLocationData(id=0xb1025, name="Treasurebox_SIP012_1.3", type=LocationType.CHEST, region="m01SIP_012"),
    "Treasurebox_SIP013_1": RitualLocationData(id=0xb1026, name="Treasurebox_SIP013_1", type=LocationType.CHEST, region="m01SIP_013"),
    "Treasurebox_SIP014_1": RitualLocationData(id=0xb1027, name="Treasurebox_SIP014_1", type=LocationType.CHEST, region="m01SIP_014"),
    "Treasurebox_SIP015_1.0": RitualLocationData(id=0xb1028, name="Treasurebox_SIP015_1.0", type=LocationType.CHEST, region="m01SIP_015"),
    "Treasurebox_SIP015_1.1": RitualLocationData(id=0xb1029, name="Treasurebox_SIP015_1.1", type=LocationType.CHEST, region="m01SIP_015"),
    "Treasurebox_SIP015_1.2": RitualLocationData(id=0xb102a, name="Treasurebox_SIP015_1.2", type=LocationType.CHEST, region="m01SIP_015"),
    "Treasurebox_SIP015_1.3": RitualLocationData(id=0xb102b, name="Treasurebox_SIP015_1.3", type=LocationType.CHEST, region="m01SIP_015"),
    "Treasurebox_SIP016_1": RitualLocationData(id=0xb102c, name="Treasurebox_SIP016_1", type=LocationType.CHEST, region="m01SIP_016"),
    "Treasurebox_SIP017_1.0": RitualLocationData(id=0xb102d, name="Treasurebox_SIP017_1.0", type=LocationType.CHEST, region="m01SIP_017"),
    "Treasurebox_SIP017_1.1": RitualLocationData(id=0xb102e, name="Treasurebox_SIP017_1.1", type=LocationType.CHEST, region="m01SIP_017"),
    "Treasurebox_SIP017_1.2": RitualLocationData(id=0xb102f, name="Treasurebox_SIP017_1.2", type=LocationType.CHEST, region="m01SIP_017"),
    "Treasurebox_SIP017_1.3": RitualLocationData(id=0xb1030, name="Treasurebox_SIP017_1.3", type=LocationType.CHEST, region="m01SIP_017"),
    "Treasurebox_SIP018_1": RitualLocationData(id=0xb1031, name="Treasurebox_SIP018_1", type=LocationType.CHEST, region="m01SIP_018"),
    "Treasurebox_SIP020_1": RitualLocationData(id=0xb1032, name="Treasurebox_SIP020_1", type=LocationType.CHEST, region="m01SIP_020"),
    "Treasurebox_SIP024_1": RitualLocationData(id=0xb1033, name="Treasurebox_SIP024_1", type=LocationType.CHEST, region="m01SIP_024"),
    "Treasurebox_SIP024_2": RitualLocationData(id=0xb1034, name="Treasurebox_SIP024_2", type=LocationType.CHEST, region="m01SIP_024"),
    "Treasurebox_SIP025_2": RitualLocationData(id=0xb1035, name="Treasurebox_SIP025_2", type=LocationType.CHEST, region="m01SIP_025"),
    "Treasurebox_SIP026_1": RitualLocationData(id=0xb1036, name="Treasurebox_SIP026_1", type=LocationType.CHEST, region="m01SIP_026"),
    "Treasurebox_VIL003_1": RitualLocationData(id=0xb1037, name="Treasurebox_VIL003_1", type=LocationType.CHEST, region="m02VIL_003"),
    "Treasurebox_VIL005_1": RitualLocationData(id=0xb1038, name="Treasurebox_VIL005_1", type=LocationType.CHEST, region="m02VIL_005"), # Gebels glasses check
    "Treasurebox_VIL006_1": RitualLocationData(id=0xb1039, name="Treasurebox_VIL006_1", type=LocationType.CHEST, region="m02VIL_006"),
    "Treasurebox_VIL006_2": RitualLocationData(id=0xb103a, name="Treasurebox_VIL006_2", type=LocationType.CHEST, region="m02VIL_006"),
    "Treasurebox_VIL006_3": RitualLocationData(id=0xb103b, name="Treasurebox_VIL006_3", type=LocationType.CHEST, region="m02VIL_006"),
    "Treasurebox_VIL006_4": RitualLocationData(id=0xb103c, name="Treasurebox_VIL006_4", type=LocationType.CHEST, region="m02VIL_006"),
    "Treasurebox_VIL007_1": RitualLocationData(id=0xb103d, name="Treasurebox_VIL007_1", type=LocationType.CHEST, region="m02VIL_007"),
    "Treasurebox_VIL008_1": RitualLocationData(id=0xb103e, name="Treasurebox_VIL008_1", type=LocationType.CHEST, region="m02VIL_008"),
    "Treasurebox_VIL008_2": RitualLocationData(id=0xb103f, name="Treasurebox_VIL008_2", type=LocationType.CHEST, region="m02VIL_008"),
    "Treasurebox_VIL010_1": RitualLocationData(id=0xb1040, name="Treasurebox_VIL010_1", type=LocationType.CHEST, region="m02VIL_010"),
    "Treasurebox_ENT002_1": RitualLocationData(id=0xb1042, name="Treasurebox_ENT002_1", type=LocationType.CHEST, region="m03ENT_002"),
    "Treasurebox_ENT002_3": RitualLocationData(id=0xb1292, name="Treasurebox_ENT002_3", type=LocationType.CHEST, region="m03ENT_002"),
    "Treasurebox_ENT005_1": RitualLocationData(id=0xb1046, name="Treasurebox_ENT005_1", type=LocationType.CHEST, region="m03ENT_005"),
    "Treasurebox_ENT005_2": RitualLocationData(id=0xb1047, name="Treasurebox_ENT005_2", type=LocationType.CHEST, region="m03ENT_005"),
    "Treasurebox_ENT007_1": RitualLocationData(id=0xb1048, name="Treasurebox_ENT007_1", type=LocationType.CHEST, region="m03ENT_007"),
    "Treasurebox_ENT007_2.0": RitualLocationData(id=0xb1049, name="Treasurebox_ENT007_2.0", type=LocationType.CHEST, region="m03ENT_007"),
    "Treasurebox_ENT007_2.1": RitualLocationData(id=0xb104a, name="Treasurebox_ENT007_2.1", type=LocationType.CHEST, region="m03ENT_007"),
    "Treasurebox_ENT007_2.2": RitualLocationData(id=0xb104b, name="Treasurebox_ENT007_2.2", type=LocationType.CHEST, region="m03ENT_007"),
    "Treasurebox_ENT007_2.3": RitualLocationData(id=0xb104c, name="Treasurebox_ENT007_2.3", type=LocationType.CHEST, region="m03ENT_007"),
    "Treasurebox_ENT007_3": RitualLocationData(id=0xb104d, name="Treasurebox_ENT007_3", type=LocationType.CHEST, region="m03ENT_007"),
    "Treasurebox_ENT009_1": RitualLocationData(id=0xb104e, name="Treasurebox_ENT009_1", type=LocationType.CHEST, region="m03ENT_009"),
    "Treasurebox_ENT011_1": RitualLocationData(id=0xb104f, name="Treasurebox_ENT011_1", type=LocationType.CHEST, region="m03ENT_011"),
    "Treasurebox_ENT014_1": RitualLocationData(id=0xb1050, name="Treasurebox_ENT014_1", type=LocationType.CHEST, region="m03ENT_014"),
    "Treasurebox_ENT014_2": RitualLocationData(id=0xb1051, name="Treasurebox_ENT014_2", type=LocationType.CHEST, region="m03ENT_014"),
    "Treasurebox_ENT014_3": RitualLocationData(id=0xb1052, name="Treasurebox_ENT014_3", type=LocationType.CHEST, region="m03ENT_014"),
    "Treasurebox_ENT018_1.0": RitualLocationData(id=0xb1053, name="Treasurebox_ENT018_1.0", type=LocationType.CHEST, region="m03ENT_018"),
    "Treasurebox_ENT018_1.1": RitualLocationData(id=0xb1054, name="Treasurebox_ENT018_1.1", type=LocationType.CHEST, region="m03ENT_018"),
    "Treasurebox_ENT018_1.2": RitualLocationData(id=0xb1055, name="Treasurebox_ENT018_1.2", type=LocationType.CHEST, region="m03ENT_018"),
    "Treasurebox_ENT018_1.3": RitualLocationData(id=0xb1056, name="Treasurebox_ENT018_1.3", type=LocationType.CHEST, region="m03ENT_018"),
    "Treasurebox_ENT018_2.0": RitualLocationData(id=0xb1057, name="Treasurebox_ENT018_2.0", type=LocationType.CHEST, region="m03ENT_018"),
    "Treasurebox_ENT018_2.1": RitualLocationData(id=0xb1058, name="Treasurebox_ENT018_2.1", type=LocationType.CHEST, region="m03ENT_018"),
    "Treasurebox_ENT018_2.2": RitualLocationData(id=0xb1059, name="Treasurebox_ENT018_2.2", type=LocationType.CHEST, region="m03ENT_018"),
    "Treasurebox_ENT018_2.3": RitualLocationData(id=0xb105a, name="Treasurebox_ENT018_2.3", type=LocationType.CHEST, region="m03ENT_018"),
    "Treasurebox_ENT020_1": RitualLocationData(id=0xb105b, name="Treasurebox_ENT020_1", type=LocationType.CHEST, region="m03ENT_020"),
    "Treasurebox_ENT020_2": RitualLocationData(id=0xb105c, name="Treasurebox_ENT020_2", type=LocationType.CHEST, region="m03ENT_020"),
    "Treasurebox_ENT021_1": RitualLocationData(id=0xb105d, name="Treasurebox_ENT021_1", type=LocationType.CHEST, region="m03ENT_021"),
    "Treasurebox_ENT022_1": RitualLocationData(id=0xb105e, name="Treasurebox_ENT022_1", type=LocationType.CHEST, region="m03ENT_022"),
    "Treasurebox_ENT024_1": RitualLocationData(id=0xb105f, name="Treasurebox_ENT024_1", type=LocationType.CHEST, region="m03ENT_024"),
    "Treasurebox_ENT024_2": RitualLocationData(id=0xb1060, name="Treasurebox_ENT024_2", type=LocationType.CHEST, region="m03ENT_024"),
    "Treasurebox_ENT024_3.0": RitualLocationData(id=0xb1061, name="Treasurebox_ENT024_3.0", type=LocationType.CHEST, region="m03ENT_024"),
    "Treasurebox_ENT024_3.1": RitualLocationData(id=0xb1062, name="Treasurebox_ENT024_3.1", type=LocationType.CHEST, region="m03ENT_024"),
    "Treasurebox_ENT024_3.2": RitualLocationData(id=0xb1063, name="Treasurebox_ENT024_3.2", type=LocationType.CHEST, region="m03ENT_024"),
    "Treasurebox_ENT024_3.3": RitualLocationData(id=0xb1064, name="Treasurebox_ENT024_3.3", type=LocationType.CHEST, region="m03ENT_024"),
    "Treasurebox_GDN002_1": RitualLocationData(id=0xb1065, name="Treasurebox_GDN002_1", type=LocationType.CHEST, region="m04GDN_002"),
    "Treasurebox_GDN004_1": RitualLocationData(id=0xb1066, name="Treasurebox_GDN004_1", type=LocationType.CHEST, region="m04GDN_004"),
    "Treasurebox_GDN006_1": RitualLocationData(id=0xb1067, name="Treasurebox_GDN006_1", type=LocationType.CHEST, region="m04GDN_006"),
    "Treasurebox_GDN006_2": RitualLocationData(id=0xb1068, name="Treasurebox_GDN006_2", type=LocationType.CHEST, region="m04GDN_006"),
    "Treasurebox_GDN006_3": RitualLocationData(id=0xb1069, name="Treasurebox_GDN006_3", type=LocationType.CHEST, region="m04GDN_006"),
    "Treasurebox_GDN006_4": RitualLocationData(id=0xb106a, name="Treasurebox_GDN006_4", type=LocationType.CHEST, region="m04GDN_006"),
    "Treasurebox_GDN006_5": RitualLocationData(id=0xb106b, name="Treasurebox_GDN006_5", type=LocationType.CHEST, region="m04GDN_006"),
    "Treasurebox_GDN009_1": RitualLocationData(id=0xb106c, name="Treasurebox_GDN009_1", type=LocationType.CHEST, region="m04GDN_009"),
    "Treasurebox_GDN009_2": RitualLocationData(id=0xb106d, name="Treasurebox_GDN009_2", type=LocationType.CHEST, region="m04GDN_009"),
    "Treasurebox_GDN010_1.0": RitualLocationData(id=0xb106e, name="Treasurebox_GDN010_1.0", type=LocationType.CHEST, region="m04GDN_010"),
    "Treasurebox_GDN010_1.1": RitualLocationData(id=0xb106f, name="Treasurebox_GDN010_1.1", type=LocationType.CHEST, region="m04GDN_010"),
    "Treasurebox_GDN010_1.2": RitualLocationData(id=0xb1070, name="Treasurebox_GDN010_1.2", type=LocationType.CHEST, region="m04GDN_010"),
    "Treasurebox_GDN010_1.3": RitualLocationData(id=0xb1071, name="Treasurebox_GDN010_1.3", type=LocationType.CHEST, region="m04GDN_010"),
    "Treasurebox_GDN012_2": RitualLocationData(id=0xb1072, name="Treasurebox_GDN012_2", type=LocationType.CHEST, region="m04GDN_012"),
    "Treasurebox_GDN013_1": RitualLocationData(id=0xb1073, name="Treasurebox_GDN013_1", type=LocationType.CHEST, region="m04GDN_013"),
    "Treasurebox_GDN013_2.0": RitualLocationData(id=0xb1074, name="Treasurebox_GDN013_2.0", type=LocationType.CHEST, region="m04GDN_013"),
    "Treasurebox_GDN013_2.1": RitualLocationData(id=0xb1075, name="Treasurebox_GDN013_2.1", type=LocationType.CHEST, region="m04GDN_013"),
    "Treasurebox_GDN013_2.2": RitualLocationData(id=0xb1076, name="Treasurebox_GDN013_2.2", type=LocationType.CHEST, region="m04GDN_013"),
    "Treasurebox_GDN013_2.3": RitualLocationData(id=0xb1077, name="Treasurebox_GDN013_2.3", type=LocationType.CHEST, region="m04GDN_013"),
    "Treasurebox_GDN013_3": RitualLocationData(id=0xb1078, name="Treasurebox_GDN013_3", type=LocationType.CHEST, region="m04GDN_013"),
    "Treasurebox_GDN013_4": RitualLocationData(id=0xb1079, name="Treasurebox_GDN013_4", type=LocationType.CHEST, region="m04GDN_013"),
    "Treasurebox_GDN014_1": RitualLocationData(id=0xb107a, name="Treasurebox_GDN014_1", type=LocationType.CHEST, region="m04GDN_014"),
    "Treasurebox_SAN003_1": RitualLocationData(id=0xb107b, name="Treasurebox_SAN003_1", type=LocationType.CHEST, region="m05SAN_003"),
    "Treasurebox_SAN003_2": RitualLocationData(id=0xb107c, name="Treasurebox_SAN003_2", type=LocationType.CHEST, region="m05SAN_003"),
    "Treasurebox_SAN003_3": RitualLocationData(id=0xb107d, name="Treasurebox_SAN003_3", type=LocationType.CHEST, region="m05SAN_003"),
    "Treasurebox_SAN003_4": RitualLocationData(id=0xb107e, name="Treasurebox_SAN003_4", type=LocationType.CHEST, region="m05SAN_003"),
    "Treasurebox_SAN003_5": RitualLocationData(id=0xb107f, name="Treasurebox_SAN003_5", type=LocationType.CHEST, region="m05SAN_003"),
    "Treasurebox_SAN003_6": RitualLocationData(id=0xb1080, name="Treasurebox_SAN003_6", type=LocationType.CHEST, region="m05SAN_003"),
    "Treasurebox_SAN003_7.0": RitualLocationData(id=0xb1081, name="Treasurebox_SAN003_7.0", type=LocationType.CHEST, region="m05SAN_003"),
    "Treasurebox_SAN003_7.1": RitualLocationData(id=0xb1082, name="Treasurebox_SAN003_7.1", type=LocationType.CHEST, region="m05SAN_003"),
    "Treasurebox_SAN003_7.2": RitualLocationData(id=0xb1083, name="Treasurebox_SAN003_7.2", type=LocationType.CHEST, region="m05SAN_003"),
    "Treasurebox_SAN003_7.3": RitualLocationData(id=0xb1084, name="Treasurebox_SAN003_7.3", type=LocationType.CHEST, region="m05SAN_003"),
    "Treasurebox_SAN003_8": RitualLocationData(id=0xb1085, name="Treasurebox_SAN003_8", type=LocationType.CHEST, region="m05SAN_003"),
    "Treasurebox_SAN005_1": RitualLocationData(id=0xb1086, name="Treasurebox_SAN005_1", type=LocationType.CHEST, region="m05SAN_005"),
    "Treasurebox_SAN005_2": RitualLocationData(id=0xb1087, name="Treasurebox_SAN005_2", type=LocationType.CHEST, region="m05SAN_005"),
    "Treasurebox_SAN009_1": RitualLocationData(id=0xb1088, name="Treasurebox_SAN009_1", type=LocationType.CHEST, region="m05SAN_009"),
    "Treasurebox_SAN009_2": RitualLocationData(id=0xb1089, name="Treasurebox_SAN009_2", type=LocationType.CHEST, region="m05SAN_009"),
    "Treasurebox_SAN013_1": RitualLocationData(id=0xb108a, name="Treasurebox_SAN013_1", type=LocationType.CHEST, region="m05SAN_013"),
    "Treasurebox_SAN013_2": RitualLocationData(id=0xb108b, name="Treasurebox_SAN013_2", type=LocationType.CHEST, region="m05SAN_013"),
    "Treasurebox_SAN014_1": RitualLocationData(id=0xb108c, name="Treasurebox_SAN014_1", type=LocationType.CHEST, region="m05SAN_014"),
    "Treasurebox_SAN015_2": RitualLocationData(id=0xb108d, name="Treasurebox_SAN015_2", type=LocationType.CHEST, region="m05SAN_015"),
    "Treasurebox_SAN015_3": RitualLocationData(id=0xb108e, name="Treasurebox_SAN015_3", type=LocationType.CHEST, region="m05SAN_015"),
    "Treasurebox_SAN016_1.0": RitualLocationData(id=0xb108f, name="Treasurebox_SAN016_1.0", type=LocationType.CHEST, region="m05SAN_016"),
    "Treasurebox_SAN016_1.1": RitualLocationData(id=0xb1090, name="Treasurebox_SAN016_1.1", type=LocationType.CHEST, region="m05SAN_016"),
    "Treasurebox_SAN016_1.2": RitualLocationData(id=0xb1091, name="Treasurebox_SAN016_1.2", type=LocationType.CHEST, region="m05SAN_016"),
    "Treasurebox_SAN016_1.3": RitualLocationData(id=0xb1092, name="Treasurebox_SAN016_1.3", type=LocationType.CHEST, region="m05SAN_016"),
    "Treasurebox_SAN016_2.0": RitualLocationData(id=0xb1093, name="Treasurebox_SAN016_2.0", type=LocationType.CHEST, region="m05SAN_016"),
    "Treasurebox_SAN016_2.1": RitualLocationData(id=0xb1094, name="Treasurebox_SAN016_2.1", type=LocationType.CHEST, region="m05SAN_016"),
    "Treasurebox_SAN016_2.2": RitualLocationData(id=0xb1095, name="Treasurebox_SAN016_2.2", type=LocationType.CHEST, region="m05SAN_016"),
    "Treasurebox_SAN016_2.3": RitualLocationData(id=0xb1096, name="Treasurebox_SAN016_2.3", type=LocationType.CHEST, region="m05SAN_016"),
    "Treasurebox_SAN016_3": RitualLocationData(id=0xb1097, name="Treasurebox_SAN016_3", type=LocationType.CHEST, region="m05SAN_016"),
    "Treasurebox_SAN016_5": RitualLocationData(id=0xb1098, name="Treasurebox_SAN016_5", type=LocationType.CHEST, region="m05SAN_016"),
    "Treasurebox_SAN017_1": RitualLocationData(id=0xb1099, name="Treasurebox_SAN017_1", type=LocationType.CHEST, region="m05SAN_017"),
    "Treasurebox_SAN019_1": RitualLocationData(id=0xb109a, name="Treasurebox_SAN019_1", type=LocationType.CHEST, region="m05SAN_019"),
    "Treasurebox_SAN019_3": RitualLocationData(id=0xb109b, name="Treasurebox_SAN019_3", type=LocationType.CHEST, region="m05SAN_019"),
    "Treasurebox_SAN020_1.0": RitualLocationData(id=0xb109c, name="Treasurebox_SAN020_1.0", type=LocationType.CHEST, region="m05SAN_020"),
    "Treasurebox_SAN020_1.1": RitualLocationData(id=0xb109d, name="Treasurebox_SAN020_1.1", type=LocationType.CHEST, region="m05SAN_020"),
    "Treasurebox_SAN020_1.2": RitualLocationData(id=0xb109e, name="Treasurebox_SAN020_1.2", type=LocationType.CHEST, region="m05SAN_020"),
    "Treasurebox_SAN020_1.3": RitualLocationData(id=0xb109f, name="Treasurebox_SAN020_1.3", type=LocationType.CHEST, region="m05SAN_020"),
    "Treasurebox_SAN021_1": RitualLocationData(id=0xb10a0, name="Treasurebox_SAN021_1", type=LocationType.CHEST, region="m05SAN_021"),
    "Treasurebox_SAN021_3": RitualLocationData(id=0xb10a1, name="Treasurebox_SAN021_3", type=LocationType.CHEST, region="m05SAN_021"),
    "Treasurebox_SAN021_4": RitualLocationData(id=0xb10a2, name="Treasurebox_SAN021_4", type=LocationType.CHEST, region="m05SAN_021"),
    "Treasurebox_SAN024_1": RitualLocationData(id=0xb10a3, name="Treasurebox_SAN024_1", type=LocationType.CHEST, region="m05SAN_024"),
    "Treasurebox_TWR000_1.0": RitualLocationData(id=0xb10a4, name="Treasurebox_TWR000_1.0", type=LocationType.CHEST, region="m08TWR_000"),
    "Treasurebox_TWR000_1.1": RitualLocationData(id=0xb10a5, name="Treasurebox_TWR000_1.1", type=LocationType.CHEST, region="m08TWR_000"),
    "Treasurebox_TWR000_1.2": RitualLocationData(id=0xb10a6, name="Treasurebox_TWR000_1.2", type=LocationType.CHEST, region="m08TWR_000"),
    "Treasurebox_TWR000_1.3": RitualLocationData(id=0xb10a7, name="Treasurebox_TWR000_1.3", type=LocationType.CHEST, region="m08TWR_000"),
    "Treasurebox_TWR003_1": RitualLocationData(id=0xb10a8, name="Treasurebox_TWR003_1", type=LocationType.CHEST, region="m08TWR_003"),
    "Treasurebox_TWR004_1": RitualLocationData(id=0xb10a9, name="Treasurebox_TWR004_1", type=LocationType.CHEST, region="m08TWR_004"),
    "Treasurebox_TWR005_1": RitualLocationData(id=0xb10aa, name="Treasurebox_TWR005_1", type=LocationType.CHEST, region="m08TWR_005"),
    "Treasurebox_TWR006_1.0": RitualLocationData(id=0xb10ab, name="Treasurebox_TWR006_1.0", type=LocationType.CHEST, region="m08TWR_006"),
    "Treasurebox_TWR006_1.1": RitualLocationData(id=0xb10ac, name="Treasurebox_TWR006_1.1", type=LocationType.CHEST, region="m08TWR_006"),
    "Treasurebox_TWR006_1.2": RitualLocationData(id=0xb10ad, name="Treasurebox_TWR006_1.2", type=LocationType.CHEST, region="m08TWR_006"),
    "Treasurebox_TWR006_1.3": RitualLocationData(id=0xb10ae, name="Treasurebox_TWR006_1.3", type=LocationType.CHEST, region="m08TWR_006"),
    "Treasurebox_TWR008_1": RitualLocationData(id=0xb10af, name="Treasurebox_TWR008_1", type=LocationType.CHEST, region="m08TWR_008"),
    "Treasurebox_TWR009_1": RitualLocationData(id=0xb10b0, name="Treasurebox_TWR009_1", type=LocationType.CHEST, region="m08TWR_009"),
    "Treasurebox_TWR010_1.0": RitualLocationData(id=0xb10b1, name="Treasurebox_TWR010_1.0", type=LocationType.CHEST, region="m08TWR_010"),
    "Treasurebox_TWR010_1.1": RitualLocationData(id=0xb10b2, name="Treasurebox_TWR010_1.1", type=LocationType.CHEST, region="m08TWR_010"),
    "Treasurebox_TWR010_1.2": RitualLocationData(id=0xb10b3, name="Treasurebox_TWR010_1.2", type=LocationType.CHEST, region="m08TWR_010"),
    "Treasurebox_TWR010_1.3": RitualLocationData(id=0xb10b4, name="Treasurebox_TWR010_1.3", type=LocationType.CHEST, region="m08TWR_010"),
    "Treasurebox_TWR012_1.0": RitualLocationData(id=0xb10b5, name="Treasurebox_TWR012_1.0", type=LocationType.CHEST, region="m08TWR_012"),
    "Treasurebox_TWR012_1.1": RitualLocationData(id=0xb10b6, name="Treasurebox_TWR012_1.1", type=LocationType.CHEST, region="m08TWR_012"),
    "Treasurebox_TWR012_1.2": RitualLocationData(id=0xb10b7, name="Treasurebox_TWR012_1.2", type=LocationType.CHEST, region="m08TWR_012"),
    "Treasurebox_TWR012_1.3": RitualLocationData(id=0xb10b8, name="Treasurebox_TWR012_1.3", type=LocationType.CHEST, region="m08TWR_012"),
    "Treasurebox_TWR013_1": RitualLocationData(id=0xb10b9, name="Treasurebox_TWR013_1", type=LocationType.CHEST, region="m08TWR_013"),
    "Treasurebox_TWR016_1": RitualLocationData(id=0xb10ba, name="Treasurebox_TWR016_1", type=LocationType.CHEST, region="m08TWR_016"),
    "Treasurebox_TWR017_1": RitualLocationData(id=0xb10bb, name="Treasurebox_TWR017_1", type=LocationType.CHEST, region="m08TWR_017"),
    "Treasurebox_TWR017_2.0": RitualLocationData(id=0xb10bc, name="Treasurebox_TWR017_2.0", type=LocationType.CHEST, region="m08TWR_017"),
    "Treasurebox_TWR017_2.1": RitualLocationData(id=0xb10bd, name="Treasurebox_TWR017_2.1", type=LocationType.CHEST, region="m08TWR_017"),
    "Treasurebox_TWR017_2.2": RitualLocationData(id=0xb10be, name="Treasurebox_TWR017_2.2", type=LocationType.CHEST, region="m08TWR_017"),
    "Treasurebox_TWR017_2.3": RitualLocationData(id=0xb10bf, name="Treasurebox_TWR017_2.3", type=LocationType.CHEST, region="m08TWR_017"),
    "Treasurebox_TWR017_3": RitualLocationData(id=0xb10c0, name="Treasurebox_TWR017_3", type=LocationType.CHEST, region="m08TWR_017"),
    "Treasurebox_TWR017_4": RitualLocationData(id=0xb10c1, name="Treasurebox_TWR017_4", type=LocationType.CHEST, region="m08TWR_017"),
    "Treasurebox_TWR017_5": RitualLocationData(id=0xb10c2, name="Treasurebox_TWR017_5", type=LocationType.CHEST, region="m08TWR_017"),
    "Treasurebox_TWR017_6": RitualLocationData(id=0xb10c3, name="Treasurebox_TWR017_6", type=LocationType.CHEST, region="m08TWR_017"),
    "Treasurebox_TWR017_7": RitualLocationData(id=0xb10c4, name="Treasurebox_TWR017_7", type=LocationType.CHEST, region="m08TWR_017"),
    "Treasurebox_TWR018_1.0": RitualLocationData(id=0xb10c5, name="Treasurebox_TWR018_1.0", type=LocationType.CHEST, region="m08TWR_018"),
    "Treasurebox_TWR018_1.1": RitualLocationData(id=0xb10c6, name="Treasurebox_TWR018_1.1", type=LocationType.CHEST, region="m08TWR_018"),
    "Treasurebox_TWR018_1.2": RitualLocationData(id=0xb10c7, name="Treasurebox_TWR018_1.2", type=LocationType.CHEST, region="m08TWR_018"),
    "Treasurebox_TWR018_1.3": RitualLocationData(id=0xb10c8, name="Treasurebox_TWR018_1.3", type=LocationType.CHEST, region="m08TWR_018"),
    "Treasurebox_TWR018_2": RitualLocationData(id=0xb10c9, name="Treasurebox_TWR018_2", type=LocationType.CHEST, region="m08TWR_018"),
    "Treasurebox_TWR018_3.0": RitualLocationData(id=0xb10ca, name="Treasurebox_TWR018_3.0", type=LocationType.CHEST, region="m08TWR_018"),
    "Treasurebox_TWR018_3.1": RitualLocationData(id=0xb10cb, name="Treasurebox_TWR018_3.1", type=LocationType.CHEST, region="m08TWR_018"),
    "Treasurebox_TWR018_3.2": RitualLocationData(id=0xb10cc, name="Treasurebox_TWR018_3.2", type=LocationType.CHEST, region="m08TWR_018"),
    "Treasurebox_TWR018_3.3": RitualLocationData(id=0xb10cd, name="Treasurebox_TWR018_3.3", type=LocationType.CHEST, region="m08TWR_018"),
    "Treasurebox_TWR018_4": RitualLocationData(id=0xb10ce, name="Treasurebox_TWR018_4", type=LocationType.CHEST, region="m08TWR_018"),
    "Treasurebox_TWR018_5": RitualLocationData(id=0xb10cf, name="Treasurebox_TWR018_5", type=LocationType.CHEST, region="m08TWR_018"),
    "Treasurebox_TWR018_6": RitualLocationData(id=0xb10d0, name="Treasurebox_TWR018_6", type=LocationType.CHEST, region="m08TWR_018"),
    "Treasurebox_TWR018_7": RitualLocationData(id=0xb10d1, name="Treasurebox_TWR018_7", type=LocationType.CHEST, region="m08TWR_018"),
    "Treasurebox_TWR018_8": RitualLocationData(id=0xb10d2, name="Treasurebox_TWR018_8", type=LocationType.CHEST, region="m08TWR_018"),
    "Treasurebox_TWR019_1": RitualLocationData(id=0xb10d3, name="Treasurebox_TWR019_1", type=LocationType.CHEST, region="m08TWR_019"),
    "Treasurebox_TWR019_2": RitualLocationData(id=0xb10d4, name="Treasurebox_TWR019_2", type=LocationType.CHEST, region="m08TWR_019"),
    "Treasurebox_TWR019_4": RitualLocationData(id=0xb10d5, name="Treasurebox_TWR019_4", type=LocationType.CHEST, region="m08TWR_019"),
    "Treasurebox_LIB001_1.0": RitualLocationData(id=0xb10d6, name="Treasurebox_LIB001_1.0", type=LocationType.CHEST, region="m07LIB_001"),
    "Treasurebox_LIB001_1.1": RitualLocationData(id=0xb10d7, name="Treasurebox_LIB001_1.1", type=LocationType.CHEST, region="m07LIB_001"),
    "Treasurebox_LIB001_1.2": RitualLocationData(id=0xb10d8, name="Treasurebox_LIB001_1.2", type=LocationType.CHEST, region="m07LIB_001"),
    "Treasurebox_LIB001_1.3": RitualLocationData(id=0xb10d9, name="Treasurebox_LIB001_1.3", type=LocationType.CHEST, region="m07LIB_001"),
    "Treasurebox_LIB002_1": RitualLocationData(id=0xb10da, name="Treasurebox_LIB002_1", type=LocationType.CHEST, region="m07LIB_002"),
    "Treasurebox_LIB007_1": RitualLocationData(id=0xb10db, name="Treasurebox_LIB007_1", type=LocationType.CHEST, region="m07LIB_007"),
    "Treasurebox_LIB009_1": RitualLocationData(id=0xb10dc, name="Treasurebox_LIB009_1", type=LocationType.CHEST, region="m07LIB_009"),
    "Treasurebox_LIB009_2": RitualLocationData(id=0xb10dd, name="Treasurebox_LIB009_2", type=LocationType.CHEST, region="m07LIB_009"),
    "Treasurebox_LIB011_1": RitualLocationData(id=0xb10de, name="Treasurebox_LIB011_1", type=LocationType.CHEST, region="m07LIB_011"),
    "Treasurebox_LIB012_1": RitualLocationData(id=0xb10df, name="Treasurebox_LIB012_1", type=LocationType.CHEST, region="m07LIB_012"),
    "Treasurebox_LIB017_1.0": RitualLocationData(id=0xb10e0, name="Treasurebox_LIB017_1.0", type=LocationType.CHEST, region="m07LIB_017"),
    "Treasurebox_LIB017_1.1": RitualLocationData(id=0xb10e1, name="Treasurebox_LIB017_1.1", type=LocationType.CHEST, region="m07LIB_017"),
    "Treasurebox_LIB017_1.2": RitualLocationData(id=0xb10e2, name="Treasurebox_LIB017_1.2", type=LocationType.CHEST, region="m07LIB_017"),
    "Treasurebox_LIB017_1.3": RitualLocationData(id=0xb10e3, name="Treasurebox_LIB017_1.3", type=LocationType.CHEST, region="m07LIB_017"),
    "Treasurebox_LIB019_1": RitualLocationData(id=0xb10e4, name="Treasurebox_LIB019_1", type=LocationType.CHEST, region="m07LIB_019"),
    "Treasurebox_LIB022_1": RitualLocationData(id=0xb10e5, name="Treasurebox_LIB022_1", type=LocationType.CHEST, region="m07LIB_022"),
    "Treasurebox_LIB030_1.0": RitualLocationData(id=0xb10e6, name="Treasurebox_LIB030_1.0", type=LocationType.CHEST, region="m07LIB_030"),
    "Treasurebox_LIB030_1.1": RitualLocationData(id=0xb10e7, name="Treasurebox_LIB030_1.1", type=LocationType.CHEST, region="m07LIB_030"),
    "Treasurebox_LIB030_1.2": RitualLocationData(id=0xb10e8, name="Treasurebox_LIB030_1.2", type=LocationType.CHEST, region="m07LIB_030"),
    "Treasurebox_LIB030_1.3": RitualLocationData(id=0xb10e9, name="Treasurebox_LIB030_1.3", type=LocationType.CHEST, region="m07LIB_030"),
    "Treasurebox_LIB032_1": RitualLocationData(id=0xb10ea, name="Treasurebox_LIB032_1", type=LocationType.CHEST, region="m07LIB_032"),
    "Treasurebox_LIB033_1.0": RitualLocationData(id=0xb10eb, name="Treasurebox_LIB033_1.0", type=LocationType.CHEST, region="m07LIB_033"),
    "Treasurebox_LIB033_1.1": RitualLocationData(id=0xb10ec, name="Treasurebox_LIB033_1.1", type=LocationType.CHEST, region="m07LIB_033"),
    "Treasurebox_LIB033_1.2": RitualLocationData(id=0xb10ed, name="Treasurebox_LIB033_1.2", type=LocationType.CHEST, region="m07LIB_033"),
    "Treasurebox_LIB033_1.3": RitualLocationData(id=0xb10ee, name="Treasurebox_LIB033_1.3", type=LocationType.CHEST, region="m07LIB_033"),
    "Treasurebox_LIB040_1": RitualLocationData(id=0xb10ef, name="Treasurebox_LIB040_1", type=LocationType.CHEST, region="m07LIB_040"),
    "Treasurebox_LIB043_1": RitualLocationData(id=0xb10f0, name="Treasurebox_LIB043_1", type=LocationType.CHEST, region="m07LIB_043"),
    "Treasurebox_TRN002_1": RitualLocationData(id=0xb10f1, name="Treasurebox_TRN002_1", type=LocationType.CHEST, region="m09TRN_002"),
    "Treasurebox_TRN002_2": RitualLocationData(id=0xb10f2, name="Treasurebox_TRN002_2", type=LocationType.CHEST, region="m09TRN_002"),
    "Treasurebox_TRN002_3": RitualLocationData(id=0xb10f3, name="Treasurebox_TRN002_3", type=LocationType.CHEST, region="m09TRN_002"),
    "Treasurebox_TRN002_4": RitualLocationData(id=0xb10f4, name="Treasurebox_TRN002_4", type=LocationType.CHEST, region="m09TRN_002"),
    "Treasurebox_KNG002_1.0": RitualLocationData(id=0xb10f5, name="Treasurebox_KNG002_1.0", type=LocationType.CHEST, region="m06KNG_002"),
    "Treasurebox_KNG002_1.1": RitualLocationData(id=0xb10f6, name="Treasurebox_KNG002_1.1", type=LocationType.CHEST, region="m06KNG_002"),
    "Treasurebox_KNG002_1.2": RitualLocationData(id=0xb10f7, name="Treasurebox_KNG002_1.2", type=LocationType.CHEST, region="m06KNG_002"),
    "Treasurebox_KNG002_1.3": RitualLocationData(id=0xb10f8, name="Treasurebox_KNG002_1.3", type=LocationType.CHEST, region="m06KNG_002"),
    "Treasurebox_KNG002_2": RitualLocationData(id=0xb10f9, name="Treasurebox_KNG002_2", type=LocationType.CHEST, region="m06KNG_002"),
    "Treasurebox_KNG003_1.0": RitualLocationData(id=0xb10fa, name="Treasurebox_KNG003_1.0", type=LocationType.CHEST, region="m06KNG_003"),
    "Treasurebox_KNG003_1.1": RitualLocationData(id=0xb10fb, name="Treasurebox_KNG003_1.1", type=LocationType.CHEST, region="m06KNG_003"),
    "Treasurebox_KNG003_1.2": RitualLocationData(id=0xb10fc, name="Treasurebox_KNG003_1.2", type=LocationType.CHEST, region="m06KNG_003"),
    "Treasurebox_KNG003_1.3": RitualLocationData(id=0xb10fd, name="Treasurebox_KNG003_1.3", type=LocationType.CHEST, region="m06KNG_003"),
    "Treasurebox_KNG006_1.0": RitualLocationData(id=0xb10fe, name="Treasurebox_KNG006_1.0", type=LocationType.CHEST, region="m06KNG_006"),
    "Treasurebox_KNG006_1.1": RitualLocationData(id=0xb10ff, name="Treasurebox_KNG006_1.1", type=LocationType.CHEST, region="m06KNG_006"),
    "Treasurebox_KNG006_1.2": RitualLocationData(id=0xb1100, name="Treasurebox_KNG006_1.2", type=LocationType.CHEST, region="m06KNG_006"),
    "Treasurebox_KNG006_1.3": RitualLocationData(id=0xb1101, name="Treasurebox_KNG006_1.3", type=LocationType.CHEST, region="m06KNG_006"),
    "Treasurebox_KNG010_1.0": RitualLocationData(id=0xb1102, name="Treasurebox_KNG010_1.0", type=LocationType.CHEST, region="m06KNG_010"),
    "Treasurebox_KNG010_1.1": RitualLocationData(id=0xb1103, name="Treasurebox_KNG010_1.1", type=LocationType.CHEST, region="m06KNG_010"),
    "Treasurebox_KNG010_1.2": RitualLocationData(id=0xb1104, name="Treasurebox_KNG010_1.2", type=LocationType.CHEST, region="m06KNG_010"),
    "Treasurebox_KNG010_1.3": RitualLocationData(id=0xb1105, name="Treasurebox_KNG010_1.3", type=LocationType.CHEST, region="m06KNG_010"),
    "Treasurebox_KNG011_1": RitualLocationData(id=0xb1106, name="Treasurebox_KNG011_1", type=LocationType.CHEST, region="m06KNG_011"),
    "Treasurebox_KNG012_1": RitualLocationData(id=0xb1107, name="Treasurebox_KNG012_1", type=LocationType.CHEST, region="m06KNG_012"),
    "Treasurebox_KNG012_2.0": RitualLocationData(id=0xb1108, name="Treasurebox_KNG012_2.0", type=LocationType.CHEST, region="m06KNG_012"),
    "Treasurebox_KNG012_2.1": RitualLocationData(id=0xb1109, name="Treasurebox_KNG012_2.1", type=LocationType.CHEST, region="m06KNG_012"),
    "Treasurebox_KNG012_2.2": RitualLocationData(id=0xb110a, name="Treasurebox_KNG012_2.2", type=LocationType.CHEST, region="m06KNG_012"),
    "Treasurebox_KNG012_2.3": RitualLocationData(id=0xb110b, name="Treasurebox_KNG012_2.3", type=LocationType.CHEST, region="m06KNG_012"),
    "Treasurebox_KNG016_1": RitualLocationData(id=0xb110c, name="Treasurebox_KNG016_1", type=LocationType.CHEST, region="m06KNG_016"),
    "Treasurebox_KNG017_1": RitualLocationData(id=0xb110d, name="Treasurebox_KNG017_1", type=LocationType.CHEST, region="m06KNG_017"),
    "Treasurebox_KNG017_2": RitualLocationData(id=0xb110e, name="Treasurebox_KNG017_2", type=LocationType.CHEST, region="m06KNG_017"),
    "Treasurebox_KNG017_4": RitualLocationData(id=0xb110f, name="Treasurebox_KNG017_4", type=LocationType.CHEST, region="m06KNG_017"),
    "Treasurebox_KNG017_5": RitualLocationData(id=0xb1110, name="Treasurebox_KNG017_5", type=LocationType.CHEST, region="m06KNG_017"),
    "Treasurebox_KNG018_2": RitualLocationData(id=0xb1111, name="Treasurebox_KNG018_2", type=LocationType.CHEST, region="m06KNG_018"),
    "Treasurebox_KNG018_3": RitualLocationData(id=0xb1112, name="Treasurebox_KNG018_3", type=LocationType.CHEST, region="m06KNG_018"),
    "Treasurebox_KNG018_4": RitualLocationData(id=0xb1113, name="Treasurebox_KNG018_4", type=LocationType.CHEST, region="m06KNG_018"),
    "Treasurebox_KNG021_1": RitualLocationData(id=0xb1114, name="Treasurebox_KNG021_1", type=LocationType.CHEST, region="m06KNG_021"),
    "Treasurebox_KNG022_1": RitualLocationData(id=0xb1115, name="Treasurebox_KNG022_1", type=LocationType.CHEST, region="m06KNG_022"),
    "Treasurebox_UGD001_1": RitualLocationData(id=0xb1116, name="Treasurebox_UGD001_1", type=LocationType.CHEST, region="m11UGD_001"),
    "Treasurebox_UGD003_1.0": RitualLocationData(id=0xb1117, name="Treasurebox_UGD003_1.0", type=LocationType.CHEST, region="m11UGD_003"),
    "Treasurebox_UGD003_1.1": RitualLocationData(id=0xb1118, name="Treasurebox_UGD003_1.1", type=LocationType.CHEST, region="m11UGD_003"),
    "Treasurebox_UGD003_1.2": RitualLocationData(id=0xb1119, name="Treasurebox_UGD003_1.2", type=LocationType.CHEST, region="m11UGD_003"),
    "Treasurebox_UGD003_1.3": RitualLocationData(id=0xb111a, name="Treasurebox_UGD003_1.3", type=LocationType.CHEST, region="m11UGD_003"),
    "Treasurebox_UGD003_2": RitualLocationData(id=0xb111b, name="Treasurebox_UGD003_2", type=LocationType.CHEST, region="m11UGD_003"),
    "Treasurebox_UGD003_3": RitualLocationData(id=0xb111c, name="Treasurebox_UGD003_3", type=LocationType.CHEST, region="m11UGD_003"),
    "Treasurebox_UGD003_4": RitualLocationData(id=0xb111d, name="Treasurebox_UGD003_4", type=LocationType.CHEST, region="m11UGD_003"),
    "Treasurebox_UGD005_1.0": RitualLocationData(id=0xb111e, name="Treasurebox_UGD005_1.0", type=LocationType.CHEST, region="m11UGD_005"),
    "Treasurebox_UGD005_1.1": RitualLocationData(id=0xb111f, name="Treasurebox_UGD005_1.1", type=LocationType.CHEST, region="m11UGD_005"),
    "Treasurebox_UGD005_1.2": RitualLocationData(id=0xb1120, name="Treasurebox_UGD005_1.2", type=LocationType.CHEST, region="m11UGD_005"),
    "Treasurebox_UGD005_1.3": RitualLocationData(id=0xb1121, name="Treasurebox_UGD005_1.3", type=LocationType.CHEST, region="m11UGD_005"),
    "Treasurebox_UGD005_2.0": RitualLocationData(id=0xb1122, name="Treasurebox_UGD005_2.0", type=LocationType.CHEST, region="m11UGD_005"),
    "Treasurebox_UGD005_2.1": RitualLocationData(id=0xb1123, name="Treasurebox_UGD005_2.1", type=LocationType.CHEST, region="m11UGD_005"),
    "Treasurebox_UGD005_2.2": RitualLocationData(id=0xb1124, name="Treasurebox_UGD005_2.2", type=LocationType.CHEST, region="m11UGD_005"),
    "Treasurebox_UGD005_2.3": RitualLocationData(id=0xb1125, name="Treasurebox_UGD005_2.3", type=LocationType.CHEST, region="m11UGD_005"),
    "Treasurebox_UGD007_1": RitualLocationData(id=0xb1126, name="Treasurebox_UGD007_1", type=LocationType.CHEST, region="m11UGD_007"),
    "Treasurebox_UGD009_1.0": RitualLocationData(id=0xb1127, name="Treasurebox_UGD009_1.0", type=LocationType.CHEST, region="m11UGD_009"),
    "Treasurebox_UGD009_1.1": RitualLocationData(id=0xb1128, name="Treasurebox_UGD009_1.1", type=LocationType.CHEST, region="m11UGD_009"),
    "Treasurebox_UGD009_1.2": RitualLocationData(id=0xb1129, name="Treasurebox_UGD009_1.2", type=LocationType.CHEST, region="m11UGD_009"),
    "Treasurebox_UGD009_1.3": RitualLocationData(id=0xb112a, name="Treasurebox_UGD009_1.3", type=LocationType.CHEST, region="m11UGD_009"),
    "Treasurebox_UGD009_2": RitualLocationData(id=0xb112b, name="Treasurebox_UGD009_2", type=LocationType.CHEST, region="m11UGD_009"),
    "Treasurebox_UGD009_3.0": RitualLocationData(id=0xb112c, name="Treasurebox_UGD009_3.0", type=LocationType.CHEST, region="m11UGD_009"),
    "Treasurebox_UGD009_3.1": RitualLocationData(id=0xb112d, name="Treasurebox_UGD009_3.1", type=LocationType.CHEST, region="m11UGD_009"),
    "Treasurebox_UGD009_3.2": RitualLocationData(id=0xb112e, name="Treasurebox_UGD009_3.2", type=LocationType.CHEST, region="m11UGD_009"),
    "Treasurebox_UGD009_3.3": RitualLocationData(id=0xb112f, name="Treasurebox_UGD009_3.3", type=LocationType.CHEST, region="m11UGD_009"),
    "Treasurebox_UGD010_1": RitualLocationData(id=0xb1130, name="Treasurebox_UGD010_1", type=LocationType.CHEST, region="m11UGD_010"),
    "Treasurebox_UGD011_1": RitualLocationData(id=0xb1131, name="Treasurebox_UGD011_1", type=LocationType.CHEST, region="m11UGD_011"),
    "Treasurebox_UGD021_1.0": RitualLocationData(id=0xb1132, name="Treasurebox_UGD021_1.0", type=LocationType.CHEST, region="m11UGD_021"),
    "Treasurebox_UGD021_1.1": RitualLocationData(id=0xb1133, name="Treasurebox_UGD021_1.1", type=LocationType.CHEST, region="m11UGD_021"),
    "Treasurebox_UGD021_1.2": RitualLocationData(id=0xb1134, name="Treasurebox_UGD021_1.2", type=LocationType.CHEST, region="m11UGD_021"),
    "Treasurebox_UGD021_1.3": RitualLocationData(id=0xb1135, name="Treasurebox_UGD021_1.3", type=LocationType.CHEST, region="m11UGD_021"),
    "Treasurebox_UGD024_1.0": RitualLocationData(id=0xb1136, name="Treasurebox_UGD024_1.0", type=LocationType.CHEST, region="m11UGD_024"),
    "Treasurebox_UGD024_1.1": RitualLocationData(id=0xb1137, name="Treasurebox_UGD024_1.1", type=LocationType.CHEST, region="m11UGD_024"),
    "Treasurebox_UGD024_1.2": RitualLocationData(id=0xb1138, name="Treasurebox_UGD024_1.2", type=LocationType.CHEST, region="m11UGD_024"),
    "Treasurebox_UGD024_1.3": RitualLocationData(id=0xb1139, name="Treasurebox_UGD024_1.3", type=LocationType.CHEST, region="m11UGD_024"),
    "Treasurebox_UGD024_2.0": RitualLocationData(id=0xb113a, name="Treasurebox_UGD024_2.0", type=LocationType.CHEST, region="m11UGD_024"),
    "Treasurebox_UGD024_2.1": RitualLocationData(id=0xb113b, name="Treasurebox_UGD024_2.1", type=LocationType.CHEST, region="m11UGD_024"),
    "Treasurebox_UGD024_2.2": RitualLocationData(id=0xb113c, name="Treasurebox_UGD024_2.2", type=LocationType.CHEST, region="m11UGD_024"),
    "Treasurebox_UGD024_2.3": RitualLocationData(id=0xb113d, name="Treasurebox_UGD024_2.3", type=LocationType.CHEST, region="m11UGD_024"),
    "Treasurebox_UGD024_3": RitualLocationData(id=0xb113e, name="Treasurebox_UGD024_3", type=LocationType.CHEST, region="m11UGD_024"),
    "Treasurebox_UGD025_2": RitualLocationData(id=0xb113f, name="Treasurebox_UGD025_2", type=LocationType.CHEST, region="m11UGD_025"),
    "Treasurebox_UGD025_3.0": RitualLocationData(id=0xb1140, name="Treasurebox_UGD025_3.0", type=LocationType.CHEST, region="m11UGD_025"),
    "Treasurebox_UGD025_3.1": RitualLocationData(id=0xb1141, name="Treasurebox_UGD025_3.1", type=LocationType.CHEST, region="m11UGD_025"),
    "Treasurebox_UGD025_3.2": RitualLocationData(id=0xb1142, name="Treasurebox_UGD025_3.2", type=LocationType.CHEST, region="m11UGD_025"),
    "Treasurebox_UGD025_3.3": RitualLocationData(id=0xb1143, name="Treasurebox_UGD025_3.3", type=LocationType.CHEST, region="m11UGD_025"),
    "Treasurebox_UGD027_1.0": RitualLocationData(id=0xb1144, name="Treasurebox_UGD027_1.0", type=LocationType.CHEST, region="m11UGD_027"),
    "Treasurebox_UGD027_1.1": RitualLocationData(id=0xb1145, name="Treasurebox_UGD027_1.1", type=LocationType.CHEST, region="m11UGD_027"),
    "Treasurebox_UGD027_1.2": RitualLocationData(id=0xb1146, name="Treasurebox_UGD027_1.2", type=LocationType.CHEST, region="m11UGD_027"),
    "Treasurebox_UGD027_1.3": RitualLocationData(id=0xb1147, name="Treasurebox_UGD027_1.3", type=LocationType.CHEST, region="m11UGD_027"),
    "Treasurebox_UGD030_1.0": RitualLocationData(id=0xb1148, name="Treasurebox_UGD030_1.0", type=LocationType.CHEST, region="m11UGD_030"),
    "Treasurebox_UGD030_1.1": RitualLocationData(id=0xb1149, name="Treasurebox_UGD030_1.1", type=LocationType.CHEST, region="m11UGD_030"),
    "Treasurebox_UGD030_1.2": RitualLocationData(id=0xb114a, name="Treasurebox_UGD030_1.2", type=LocationType.CHEST, region="m11UGD_030"),
    "Treasurebox_UGD030_1.3": RitualLocationData(id=0xb114b, name="Treasurebox_UGD030_1.3", type=LocationType.CHEST, region="m11UGD_030"),
    "Treasurebox_UGD031_1": RitualLocationData(id=0xb114c, name="Treasurebox_UGD031_1", type=LocationType.CHEST, region="m11UGD_031"),
    "Treasurebox_UGD031_2.0": RitualLocationData(id=0xb114d, name="Treasurebox_UGD031_2.0", type=LocationType.CHEST, region="m11UGD_031"),
    "Treasurebox_UGD031_2.1": RitualLocationData(id=0xb114e, name="Treasurebox_UGD031_2.1", type=LocationType.CHEST, region="m11UGD_031"),
    "Treasurebox_UGD031_2.2": RitualLocationData(id=0xb114f, name="Treasurebox_UGD031_2.2", type=LocationType.CHEST, region="m11UGD_031"),
    "Treasurebox_UGD031_2.3": RitualLocationData(id=0xb1150, name="Treasurebox_UGD031_2.3", type=LocationType.CHEST, region="m11UGD_031"),
    "Treasurebox_UGD036_1.0": RitualLocationData(id=0xb1151, name="Treasurebox_UGD036_1.0", type=LocationType.CHEST, region="m11UGD_036"),
    "Treasurebox_UGD036_1.1": RitualLocationData(id=0xb1152, name="Treasurebox_UGD036_1.1", type=LocationType.CHEST, region="m11UGD_036"),
    "Treasurebox_UGD036_1.2": RitualLocationData(id=0xb1153, name="Treasurebox_UGD036_1.2", type=LocationType.CHEST, region="m11UGD_036"),
    "Treasurebox_UGD036_1.3": RitualLocationData(id=0xb1154, name="Treasurebox_UGD036_1.3", type=LocationType.CHEST, region="m11UGD_036"),
    "Treasurebox_UGD036_2": RitualLocationData(id=0xb1155, name="Treasurebox_UGD036_2", type=LocationType.CHEST, region="m11UGD_036"),
    "Treasurebox_UGD038_1.0": RitualLocationData(id=0xb1156, name="Treasurebox_UGD038_1.0", type=LocationType.CHEST, region="m11UGD_038"),
    "Treasurebox_UGD038_1.1": RitualLocationData(id=0xb1157, name="Treasurebox_UGD038_1.1", type=LocationType.CHEST, region="m11UGD_038"),
    "Treasurebox_UGD038_1.2": RitualLocationData(id=0xb1158, name="Treasurebox_UGD038_1.2", type=LocationType.CHEST, region="m11UGD_038"),
    "Treasurebox_UGD038_1.3": RitualLocationData(id=0xb1159, name="Treasurebox_UGD038_1.3", type=LocationType.CHEST, region="m11UGD_038"),
    "Treasurebox_UGD040_1.0": RitualLocationData(id=0xb115a, name="Treasurebox_UGD040_1.0", type=LocationType.CHEST, region="m11UGD_040"),
    "Treasurebox_UGD040_1.1": RitualLocationData(id=0xb115b, name="Treasurebox_UGD040_1.1", type=LocationType.CHEST, region="m11UGD_040"),
    "Treasurebox_UGD040_1.2": RitualLocationData(id=0xb115c, name="Treasurebox_UGD040_1.2", type=LocationType.CHEST, region="m11UGD_040"),
    "Treasurebox_UGD040_1.3": RitualLocationData(id=0xb115d, name="Treasurebox_UGD040_1.3", type=LocationType.CHEST, region="m11UGD_040"),
    "Treasurebox_UGD041_1.0": RitualLocationData(id=0xb115e, name="Treasurebox_UGD041_1.0", type=LocationType.CHEST, region="m11UGD_041"),
    "Treasurebox_UGD041_1.1": RitualLocationData(id=0xb115f, name="Treasurebox_UGD041_1.1", type=LocationType.CHEST, region="m11UGD_041"),
    "Treasurebox_UGD041_1.2": RitualLocationData(id=0xb1160, name="Treasurebox_UGD041_1.2", type=LocationType.CHEST, region="m11UGD_041"),
    "Treasurebox_UGD041_1.3": RitualLocationData(id=0xb1161, name="Treasurebox_UGD041_1.3", type=LocationType.CHEST, region="m11UGD_041"),
    "Treasurebox_UGD042_1.0": RitualLocationData(id=0xb1162, name="Treasurebox_UGD042_1.0", type=LocationType.CHEST, region="m11UGD_042"),
    "Treasurebox_UGD042_1.1": RitualLocationData(id=0xb1163, name="Treasurebox_UGD042_1.1", type=LocationType.CHEST, region="m11UGD_042"),
    "Treasurebox_UGD042_1.2": RitualLocationData(id=0xb1164, name="Treasurebox_UGD042_1.2", type=LocationType.CHEST, region="m11UGD_042"),
    "Treasurebox_UGD042_1.3": RitualLocationData(id=0xb1165, name="Treasurebox_UGD042_1.3", type=LocationType.CHEST, region="m11UGD_042"),
    "Treasurebox_UGD044_1": RitualLocationData(id=0xb1166, name="Treasurebox_UGD044_1", type=LocationType.CHEST, region="m11UGD_044"),
    "Treasurebox_UGD046_1": RitualLocationData(id=0xb1167, name="Treasurebox_UGD046_1", type=LocationType.CHEST, region="m11UGD_046"),
    "Treasurebox_UGD046_2.0": RitualLocationData(id=0xb1168, name="Treasurebox_UGD046_2.0", type=LocationType.CHEST, region="m11UGD_046"),
    "Treasurebox_UGD046_2.1": RitualLocationData(id=0xb1169, name="Treasurebox_UGD046_2.1", type=LocationType.CHEST, region="m11UGD_046"),
    "Treasurebox_UGD046_2.2": RitualLocationData(id=0xb116a, name="Treasurebox_UGD046_2.2", type=LocationType.CHEST, region="m11UGD_046"),
    "Treasurebox_UGD046_2.3": RitualLocationData(id=0xb116b, name="Treasurebox_UGD046_2.3", type=LocationType.CHEST, region="m11UGD_046"),
    "Treasurebox_UGD047_2": RitualLocationData(id=0xb116c, name="Treasurebox_UGD047_2", type=LocationType.CHEST, region="m11UGD_047"),
    "Treasurebox_UGD048_1": RitualLocationData(id=0xb116d, name="Treasurebox_UGD048_1", type=LocationType.CHEST, region="m11UGD_048"),
    "Treasurebox_UGD050_1": RitualLocationData(id=0xb116e, name="Treasurebox_UGD050_1", type=LocationType.CHEST, region="m11UGD_050"),
    "Treasurebox_UGD051_1": RitualLocationData(id=0xb116f, name="Treasurebox_UGD051_1", type=LocationType.CHEST, region="m11UGD_051"),
    "Treasurebox_UGD052_1.0": RitualLocationData(id=0xb1170, name="Treasurebox_UGD052_1.0", type=LocationType.CHEST, region="m11UGD_052"),
    "Treasurebox_UGD052_1.1": RitualLocationData(id=0xb1171, name="Treasurebox_UGD052_1.1", type=LocationType.CHEST, region="m11UGD_052"),
    "Treasurebox_UGD052_1.2": RitualLocationData(id=0xb1172, name="Treasurebox_UGD052_1.2", type=LocationType.CHEST, region="m11UGD_052"),
    "Treasurebox_UGD052_1.3": RitualLocationData(id=0xb1173, name="Treasurebox_UGD052_1.3", type=LocationType.CHEST, region="m11UGD_052"),
    "Treasurebox_UGD052_2.0": RitualLocationData(id=0xb1174, name="Treasurebox_UGD052_2.0", type=LocationType.CHEST, region="m11UGD_052"),
    "Treasurebox_UGD052_2.1": RitualLocationData(id=0xb1175, name="Treasurebox_UGD052_2.1", type=LocationType.CHEST, region="m11UGD_052"),
    "Treasurebox_UGD052_2.2": RitualLocationData(id=0xb1176, name="Treasurebox_UGD052_2.2", type=LocationType.CHEST, region="m11UGD_052"),
    "Treasurebox_UGD052_2.3": RitualLocationData(id=0xb1177, name="Treasurebox_UGD052_2.3", type=LocationType.CHEST, region="m11UGD_052"),
    "Treasurebox_UGD053_1": RitualLocationData(id=0xb1178, name="Treasurebox_UGD053_1", type=LocationType.CHEST, region="m11UGD_053"),
    "Treasurebox_UGD054_1.0": RitualLocationData(id=0xb1179, name="Treasurebox_UGD054_1.0", type=LocationType.CHEST, region="m11UGD_054"),
    "Treasurebox_UGD054_1.1": RitualLocationData(id=0xb117a, name="Treasurebox_UGD054_1.1", type=LocationType.CHEST, region="m11UGD_054"),
    "Treasurebox_UGD054_1.2": RitualLocationData(id=0xb117b, name="Treasurebox_UGD054_1.2", type=LocationType.CHEST, region="m11UGD_054"),
    "Treasurebox_UGD054_1.3": RitualLocationData(id=0xb117c, name="Treasurebox_UGD054_1.3", type=LocationType.CHEST, region="m11UGD_054"),
    "Treasurebox_UGD056_1": RitualLocationData(id=0xb117d, name="Treasurebox_UGD056_1", type=LocationType.CHEST, region="m11UGD_056"),
    "Treasurebox_SND002_1.0": RitualLocationData(id=0xb117e, name="Treasurebox_SND002_1.0", type=LocationType.CHEST, region="m12SND_002"),
    "Treasurebox_SND002_1.1": RitualLocationData(id=0xb117f, name="Treasurebox_SND002_1.1", type=LocationType.CHEST, region="m12SND_002"),
    "Treasurebox_SND002_1.2": RitualLocationData(id=0xb1180, name="Treasurebox_SND002_1.2", type=LocationType.CHEST, region="m12SND_002"),
    "Treasurebox_SND002_1.3": RitualLocationData(id=0xb1181, name="Treasurebox_SND002_1.3", type=LocationType.CHEST, region="m12SND_002"),
    "Treasurebox_SND003_1": RitualLocationData(id=0xb1182, name="Treasurebox_SND003_1", type=LocationType.CHEST, region="m12SND_003"),
    "Treasurebox_SND004_1.0": RitualLocationData(id=0xb1183, name="Treasurebox_SND004_1.0", type=LocationType.CHEST, region="m12SND_004"),
    "Treasurebox_SND004_1.1": RitualLocationData(id=0xb1184, name="Treasurebox_SND004_1.1", type=LocationType.CHEST, region="m12SND_004"),
    "Treasurebox_SND004_1.2": RitualLocationData(id=0xb1185, name="Treasurebox_SND004_1.2", type=LocationType.CHEST, region="m12SND_004"),
    "Treasurebox_SND004_1.3": RitualLocationData(id=0xb1186, name="Treasurebox_SND004_1.3", type=LocationType.CHEST, region="m12SND_004"),
    "Treasurebox_SND006_1": RitualLocationData(id=0xb1187, name="Treasurebox_SND006_1", type=LocationType.CHEST, region="m12SND_006"),
    "Treasurebox_SND008_1": RitualLocationData(id=0xb1188, name="Treasurebox_SND008_1", type=LocationType.CHEST, region="m12SND_008"),
    "Treasurebox_SND008_2": RitualLocationData(id=0xb1189, name="Treasurebox_SND008_2", type=LocationType.CHEST, region="m12SND_008"),
    "Treasurebox_SND009_1.0": RitualLocationData(id=0xb118a, name="Treasurebox_SND009_1.0", type=LocationType.CHEST, region="m12SND_009"),
    "Treasurebox_SND009_1.1": RitualLocationData(id=0xb118b, name="Treasurebox_SND009_1.1", type=LocationType.CHEST, region="m12SND_009"),
    "Treasurebox_SND009_1.2": RitualLocationData(id=0xb118c, name="Treasurebox_SND009_1.2", type=LocationType.CHEST, region="m12SND_009"),
    "Treasurebox_SND009_1.3": RitualLocationData(id=0xb118d, name="Treasurebox_SND009_1.3", type=LocationType.CHEST, region="m12SND_009"),
    "Treasurebox_SND010_1.0": RitualLocationData(id=0xb118e, name="Treasurebox_SND010_1.0", type=LocationType.CHEST, region="m12SND_010"),
    "Treasurebox_SND010_1.1": RitualLocationData(id=0xb118f, name="Treasurebox_SND010_1.1", type=LocationType.CHEST, region="m12SND_010"),
    "Treasurebox_SND010_1.2": RitualLocationData(id=0xb1190, name="Treasurebox_SND010_1.2", type=LocationType.CHEST, region="m12SND_010"),
    "Treasurebox_SND010_1.3": RitualLocationData(id=0xb1191, name="Treasurebox_SND010_1.3", type=LocationType.CHEST, region="m12SND_010"),
    "Treasurebox_SND010_2": RitualLocationData(id=0xb1192, name="Treasurebox_SND010_2", type=LocationType.CHEST, region="m12SND_010"),
    "Treasurebox_SND013_1.0": RitualLocationData(id=0xb1193, name="Treasurebox_SND013_1.0", type=LocationType.CHEST, region="m12SND_013"),
    "Treasurebox_SND013_1.1": RitualLocationData(id=0xb1194, name="Treasurebox_SND013_1.1", type=LocationType.CHEST, region="m12SND_013"),
    "Treasurebox_SND013_1.2": RitualLocationData(id=0xb1195, name="Treasurebox_SND013_1.2", type=LocationType.CHEST, region="m12SND_013"),
    "Treasurebox_SND013_1.3": RitualLocationData(id=0xb1196, name="Treasurebox_SND013_1.3", type=LocationType.CHEST, region="m12SND_013"),
    "Treasurebox_SND015_1.0": RitualLocationData(id=0xb1197, name="Treasurebox_SND015_1.0", type=LocationType.CHEST, region="m12SND_015"),
    "Treasurebox_SND015_1.1": RitualLocationData(id=0xb1198, name="Treasurebox_SND015_1.1", type=LocationType.CHEST, region="m12SND_015"),
    "Treasurebox_SND015_1.2": RitualLocationData(id=0xb1199, name="Treasurebox_SND015_1.2", type=LocationType.CHEST, region="m12SND_015"),
    "Treasurebox_SND015_1.3": RitualLocationData(id=0xb119a, name="Treasurebox_SND015_1.3", type=LocationType.CHEST, region="m12SND_015"),
    "Treasurebox_SND016_1": RitualLocationData(id=0xb119b, name="Treasurebox_SND016_1", type=LocationType.CHEST, region="m12SND_016"),
    "Treasurebox_SND017_1.0": RitualLocationData(id=0xb119c, name="Treasurebox_SND017_1.0", type=LocationType.CHEST, region="m12SND_017"),
    "Treasurebox_SND017_1.1": RitualLocationData(id=0xb119d, name="Treasurebox_SND017_1.1", type=LocationType.CHEST, region="m12SND_017"),
    "Treasurebox_SND017_1.2": RitualLocationData(id=0xb119e, name="Treasurebox_SND017_1.2", type=LocationType.CHEST, region="m12SND_017"),
    "Treasurebox_SND017_1.3": RitualLocationData(id=0xb119f, name="Treasurebox_SND017_1.3", type=LocationType.CHEST, region="m12SND_017"),
    "Treasurebox_SND018_1.0": RitualLocationData(id=0xb11a0, name="Treasurebox_SND018_1.0", type=LocationType.CHEST, region="m12SND_018"),
    "Treasurebox_SND018_1.1": RitualLocationData(id=0xb11a1, name="Treasurebox_SND018_1.1", type=LocationType.CHEST, region="m12SND_018"),
    "Treasurebox_SND018_1.2": RitualLocationData(id=0xb11a2, name="Treasurebox_SND018_1.2", type=LocationType.CHEST, region="m12SND_018"),
    "Treasurebox_SND018_1.3": RitualLocationData(id=0xb11a3, name="Treasurebox_SND018_1.3", type=LocationType.CHEST, region="m12SND_018"),
    "Treasurebox_SND019_1.0": RitualLocationData(id=0xb11a4, name="Treasurebox_SND019_1.0", type=LocationType.CHEST, region="m12SND_019"),
    "Treasurebox_SND019_1.1": RitualLocationData(id=0xb11a5, name="Treasurebox_SND019_1.1", type=LocationType.CHEST, region="m12SND_019"),
    "Treasurebox_SND019_1.2": RitualLocationData(id=0xb11a6, name="Treasurebox_SND019_1.2", type=LocationType.CHEST, region="m12SND_019"),
    "Treasurebox_SND019_1.3": RitualLocationData(id=0xb11a7, name="Treasurebox_SND019_1.3", type=LocationType.CHEST, region="m12SND_019"),
    "Treasurebox_SND020_1.0": RitualLocationData(id=0xb11a8, name="Treasurebox_SND020_1.0", type=LocationType.CHEST, region="m12SND_020"),
    "Treasurebox_SND020_1.1": RitualLocationData(id=0xb11a9, name="Treasurebox_SND020_1.1", type=LocationType.CHEST, region="m12SND_020"),
    "Treasurebox_SND020_1.2": RitualLocationData(id=0xb11aa, name="Treasurebox_SND020_1.2", type=LocationType.CHEST, region="m12SND_020"),
    "Treasurebox_SND020_1.3": RitualLocationData(id=0xb11ab, name="Treasurebox_SND020_1.3", type=LocationType.CHEST, region="m12SND_020"),
    "Treasurebox_SND024_1.0": RitualLocationData(id=0xb11ac, name="Treasurebox_SND024_1.0", type=LocationType.CHEST, region="m12SND_024"),
    "Treasurebox_SND024_1.1": RitualLocationData(id=0xb11ad, name="Treasurebox_SND024_1.1", type=LocationType.CHEST, region="m12SND_024"),
    "Treasurebox_SND024_1.2": RitualLocationData(id=0xb11ae, name="Treasurebox_SND024_1.2", type=LocationType.CHEST, region="m12SND_024"),
    "Treasurebox_SND024_1.3": RitualLocationData(id=0xb11af, name="Treasurebox_SND024_1.3", type=LocationType.CHEST, region="m12SND_024"),
    "Treasurebox_SND025_1.0": RitualLocationData(id=0xb11b0, name="Treasurebox_SND025_1.0", type=LocationType.CHEST, region="m12SND_025"),
    "Treasurebox_SND025_1.1": RitualLocationData(id=0xb11b1, name="Treasurebox_SND025_1.1", type=LocationType.CHEST, region="m12SND_025"),
    "Treasurebox_SND025_1.2": RitualLocationData(id=0xb11b2, name="Treasurebox_SND025_1.2", type=LocationType.CHEST, region="m12SND_025"),
    "Treasurebox_SND025_1.3": RitualLocationData(id=0xb11b3, name="Treasurebox_SND025_1.3", type=LocationType.CHEST, region="m12SND_025"),
    "Treasurebox_ARC000_1.0": RitualLocationData(id=0xb11b4, name="Treasurebox_ARC000_1.0", type=LocationType.CHEST, region="m13ARC_000"),
    "Treasurebox_ARC000_1.1": RitualLocationData(id=0xb11b5, name="Treasurebox_ARC000_1.1", type=LocationType.CHEST, region="m13ARC_000"),
    "Treasurebox_ARC000_1.2": RitualLocationData(id=0xb11b6, name="Treasurebox_ARC000_1.2", type=LocationType.CHEST, region="m13ARC_000"),
    "Treasurebox_ARC000_1.3": RitualLocationData(id=0xb11b7, name="Treasurebox_ARC000_1.3", type=LocationType.CHEST, region="m13ARC_000"),
    "Treasurebox_ARC002_1.0": RitualLocationData(id=0xb11b8, name="Treasurebox_ARC002_1.0", type=LocationType.CHEST, region="m13ARC_002"),
    "Treasurebox_ARC002_1.1": RitualLocationData(id=0xb11b9, name="Treasurebox_ARC002_1.1", type=LocationType.CHEST, region="m13ARC_002"),
    "Treasurebox_ARC002_1.2": RitualLocationData(id=0xb11ba, name="Treasurebox_ARC002_1.2", type=LocationType.CHEST, region="m13ARC_002"),
    "Treasurebox_ARC002_1.3": RitualLocationData(id=0xb11bb, name="Treasurebox_ARC002_1.3", type=LocationType.CHEST, region="m13ARC_002"),
    "Treasurebox_ARC003_1": RitualLocationData(id=0xb11bc, name="Treasurebox_ARC003_1", type=LocationType.CHEST, region="m13ARC_003"),
    "Treasurebox_ARC004_1": RitualLocationData(id=0xb11bd, name="Treasurebox_ARC004_1", type=LocationType.CHEST, region="m13ARC_004"),
    "Treasurebox_ARC006_1": RitualLocationData(id=0xb11be, name="Treasurebox_ARC006_1", type=LocationType.CHEST, region="m13ARC_006"),
    "Treasurebox_ARC006_2": RitualLocationData(id=0xb11bf, name="Treasurebox_ARC006_2", type=LocationType.CHEST, region="m13ARC_006"),
    "Treasurebox_ARC007_1": RitualLocationData(id=0xb11c0, name="Treasurebox_ARC007_1", type=LocationType.CHEST, region="m13ARC_007"),
    "Treasurebox_ARC007_2": RitualLocationData(id=0xb11c1, name="Treasurebox_ARC007_2", type=LocationType.CHEST, region="m13ARC_007"),
    "Treasurebox_TAR001_1.0": RitualLocationData(id=0xb11c2, name="Treasurebox_TAR001_1.0", type=LocationType.CHEST, region="m14TAR_001"),
    "Treasurebox_TAR001_1.1": RitualLocationData(id=0xb11c3, name="Treasurebox_TAR001_1.1", type=LocationType.CHEST, region="m14TAR_001"),
    "Treasurebox_TAR001_1.2": RitualLocationData(id=0xb11c4, name="Treasurebox_TAR001_1.2", type=LocationType.CHEST, region="m14TAR_001"),
    "Treasurebox_TAR001_1.3": RitualLocationData(id=0xb11c5, name="Treasurebox_TAR001_1.3", type=LocationType.CHEST, region="m14TAR_001"),
    "Treasurebox_TAR002_1.0": RitualLocationData(id=0xb11c6, name="Treasurebox_TAR002_1.0", type=LocationType.CHEST, region="m14TAR_002"),
    "Treasurebox_TAR002_1.1": RitualLocationData(id=0xb11c7, name="Treasurebox_TAR002_1.1", type=LocationType.CHEST, region="m14TAR_002"),
    "Treasurebox_TAR002_1.2": RitualLocationData(id=0xb11c8, name="Treasurebox_TAR002_1.2", type=LocationType.CHEST, region="m14TAR_002"),
    "Treasurebox_TAR002_1.3": RitualLocationData(id=0xb11c9, name="Treasurebox_TAR002_1.3", type=LocationType.CHEST, region="m14TAR_002"),
    "Treasurebox_TAR006_1": RitualLocationData(id=0xb11ca, name="Treasurebox_TAR006_1", type=LocationType.CHEST, region="m14TAR_006"),
    "Treasurebox_TAR007_1.0": RitualLocationData(id=0xb11cb, name="Treasurebox_TAR007_1.0", type=LocationType.CHEST, region="m14TAR_007"),
    "Treasurebox_TAR007_1.1": RitualLocationData(id=0xb11cc, name="Treasurebox_TAR007_1.1", type=LocationType.CHEST, region="m14TAR_007"),
    "Treasurebox_TAR007_1.2": RitualLocationData(id=0xb11cd, name="Treasurebox_TAR007_1.2", type=LocationType.CHEST, region="m14TAR_007"),
    "Treasurebox_TAR007_1.3": RitualLocationData(id=0xb11ce, name="Treasurebox_TAR007_1.3", type=LocationType.CHEST, region="m14TAR_007"),
    "Treasurebox_TAR010_1.0": RitualLocationData(id=0xb11cf, name="Treasurebox_TAR010_1.0", type=LocationType.CHEST, region="m14TAR_010"),
    "Treasurebox_TAR010_1.1": RitualLocationData(id=0xb11d0, name="Treasurebox_TAR010_1.1", type=LocationType.CHEST, region="m14TAR_010"),
    "Treasurebox_TAR010_1.2": RitualLocationData(id=0xb11d1, name="Treasurebox_TAR010_1.2", type=LocationType.CHEST, region="m14TAR_010"),
    "Treasurebox_TAR010_1.3": RitualLocationData(id=0xb11d2, name="Treasurebox_TAR010_1.3", type=LocationType.CHEST, region="m14TAR_010"),
    "Treasurebox_JPN002_1": RitualLocationData(id=0xb11d3, name="Treasurebox_JPN002_1", type=LocationType.CHEST, region="m15JPN_002"),
    "Treasurebox_JPN004_1": RitualLocationData(id=0xb11d4, name="Treasurebox_JPN004_1", type=LocationType.CHEST, region="m15JPN_004"),
    "Treasurebox_JPN005_1": RitualLocationData(id=0xb11d5, name="Treasurebox_JPN005_1", type=LocationType.CHEST, region="m15JPN_005"),
    "Treasurebox_JPN009_1": RitualLocationData(id=0xb11d6, name="Treasurebox_JPN009_1", type=LocationType.CHEST, region="m15JPN_009"),
    "Treasurebox_JPN010_1.0": RitualLocationData(id=0xb11d7, name="Treasurebox_JPN010_1.0", type=LocationType.CHEST, region="m15JPN_010"),
    "Treasurebox_JPN010_1.1": RitualLocationData(id=0xb11d8, name="Treasurebox_JPN010_1.1", type=LocationType.CHEST, region="m15JPN_010"),
    "Treasurebox_JPN010_1.2": RitualLocationData(id=0xb11d9, name="Treasurebox_JPN010_1.2", type=LocationType.CHEST, region="m15JPN_010"),
    "Treasurebox_JPN010_1.3": RitualLocationData(id=0xb11da, name="Treasurebox_JPN010_1.3", type=LocationType.CHEST, region="m15JPN_010"),
    "Treasurebox_JPN013_1.0": RitualLocationData(id=0xb11db, name="Treasurebox_JPN013_1.0", type=LocationType.CHEST, region="m15JPN_013"),
    "Treasurebox_JPN013_1.1": RitualLocationData(id=0xb11dc, name="Treasurebox_JPN013_1.1", type=LocationType.CHEST, region="m15JPN_013"),
    "Treasurebox_JPN013_1.2": RitualLocationData(id=0xb11dd, name="Treasurebox_JPN013_1.2", type=LocationType.CHEST, region="m15JPN_013"),
    "Treasurebox_JPN013_1.3": RitualLocationData(id=0xb11de, name="Treasurebox_JPN013_1.3", type=LocationType.CHEST, region="m15JPN_013"),
    "Treasurebox_JPN015_1.0": RitualLocationData(id=0xb11df, name="Treasurebox_JPN015_1.0", type=LocationType.CHEST, region="m15JPN_015"),
    "Treasurebox_JPN015_1.1": RitualLocationData(id=0xb11e0, name="Treasurebox_JPN015_1.1", type=LocationType.CHEST, region="m15JPN_015"),
    "Treasurebox_JPN015_1.2": RitualLocationData(id=0xb11e1, name="Treasurebox_JPN015_1.2", type=LocationType.CHEST, region="m15JPN_015"),
    "Treasurebox_JPN015_1.3": RitualLocationData(id=0xb11e2, name="Treasurebox_JPN015_1.3", type=LocationType.CHEST, region="m15JPN_015"),
    "Treasurebox_JPN017_1": RitualLocationData(id=0xb11e3, name="Treasurebox_JPN017_1", type=LocationType.CHEST, region="m15JPN_017"),
    "Treasurebox_JPN018_1": RitualLocationData(id=0xb11e4, name="Treasurebox_JPN018_1", type=LocationType.CHEST, region="m15JPN_018"),
    "Treasurebox_RVA001_1.0": RitualLocationData(id=0xb11e5, name="Treasurebox_RVA001_1.0", type=LocationType.CHEST, region="m17RVA_001"),
    "Treasurebox_RVA001_1.1": RitualLocationData(id=0xb11e6, name="Treasurebox_RVA001_1.1", type=LocationType.CHEST, region="m17RVA_001"),
    "Treasurebox_RVA001_1.2": RitualLocationData(id=0xb11e7, name="Treasurebox_RVA001_1.2", type=LocationType.CHEST, region="m17RVA_001"),
    "Treasurebox_RVA001_1.3": RitualLocationData(id=0xb11e8, name="Treasurebox_RVA001_1.3", type=LocationType.CHEST, region="m17RVA_001"),
    "Treasurebox_RVA001_2": RitualLocationData(id=0xb11e9, name="Treasurebox_RVA001_2", type=LocationType.CHEST, region="m17RVA_001"),
    "Treasurebox_RVA002_1.0": RitualLocationData(id=0xb11ea, name="Treasurebox_RVA002_1.0", type=LocationType.CHEST, region="m17RVA_002"),
    "Treasurebox_RVA002_1.1": RitualLocationData(id=0xb11eb, name="Treasurebox_RVA002_1.1", type=LocationType.CHEST, region="m17RVA_002"),
    "Treasurebox_RVA002_1.2": RitualLocationData(id=0xb11ec, name="Treasurebox_RVA002_1.2", type=LocationType.CHEST, region="m17RVA_002"),
    "Treasurebox_RVA002_1.3": RitualLocationData(id=0xb11ed, name="Treasurebox_RVA002_1.3", type=LocationType.CHEST, region="m17RVA_002"),
    "Treasurebox_RVA004_1": RitualLocationData(id=0xb11ee, name="Treasurebox_RVA004_1", type=LocationType.CHEST, region="m17RVA_004"),
    "Treasurebox_RVA006_1": RitualLocationData(id=0xb11ef, name="Treasurebox_RVA006_1", type=LocationType.CHEST, region="m17RVA_006"),
    "Treasurebox_RVA010_1.0": RitualLocationData(id=0xb11f0, name="Treasurebox_RVA010_1.0", type=LocationType.CHEST, region="m17RVA_010"),
    "Treasurebox_RVA010_1.1": RitualLocationData(id=0xb11f1, name="Treasurebox_RVA010_1.1", type=LocationType.CHEST, region="m17RVA_010"),
    "Treasurebox_RVA010_1.2": RitualLocationData(id=0xb11f2, name="Treasurebox_RVA010_1.2", type=LocationType.CHEST, region="m17RVA_010"),
    "Treasurebox_RVA010_1.3": RitualLocationData(id=0xb11f3, name="Treasurebox_RVA010_1.3", type=LocationType.CHEST, region="m17RVA_010"),
    "Treasurebox_RVA011_1": RitualLocationData(id=0xb11f4, name="Treasurebox_RVA011_1", type=LocationType.CHEST, region="m17RVA_011"),
    "Treasurebox_RVA011_2.0": RitualLocationData(id=0xb11f5, name="Treasurebox_RVA011_2.0", type=LocationType.CHEST, region="m17RVA_011"),
    "Treasurebox_RVA011_2.1": RitualLocationData(id=0xb11f6, name="Treasurebox_RVA011_2.1", type=LocationType.CHEST, region="m17RVA_011"),
    "Treasurebox_RVA011_2.2": RitualLocationData(id=0xb11f7, name="Treasurebox_RVA011_2.2", type=LocationType.CHEST, region="m17RVA_011"),
    "Treasurebox_RVA011_2.3": RitualLocationData(id=0xb11f8, name="Treasurebox_RVA011_2.3", type=LocationType.CHEST, region="m17RVA_011"),
    "Treasurebox_RVA012_1.0": RitualLocationData(id=0xb11f9, name="Treasurebox_RVA012_1.0", type=LocationType.CHEST, region="m17RVA_012"),
    "Treasurebox_RVA012_1.1": RitualLocationData(id=0xb11fa, name="Treasurebox_RVA012_1.1", type=LocationType.CHEST, region="m17RVA_012"),
    "Treasurebox_RVA012_1.2": RitualLocationData(id=0xb11fb, name="Treasurebox_RVA012_1.2", type=LocationType.CHEST, region="m17RVA_012"),
    "Treasurebox_RVA012_1.3": RitualLocationData(id=0xb11fc, name="Treasurebox_RVA012_1.3", type=LocationType.CHEST, region="m17RVA_012"),
    "Treasurebox_RVA015_1": RitualLocationData(id=0xb11fd, name="Treasurebox_RVA015_1", type=LocationType.CHEST, region="m17RVA_015"),
    "Treasurebox_BIG002_1.0": RitualLocationData(id=0xb11fe, name="Treasurebox_BIG002_1.0", type=LocationType.CHEST, region="m10BIG_002"),
    "Treasurebox_BIG002_1.1": RitualLocationData(id=0xb11ff, name="Treasurebox_BIG002_1.1", type=LocationType.CHEST, region="m10BIG_002"),
    "Treasurebox_BIG002_1.2": RitualLocationData(id=0xb1200, name="Treasurebox_BIG002_1.2", type=LocationType.CHEST, region="m10BIG_002"),
    "Treasurebox_BIG002_1.3": RitualLocationData(id=0xb1201, name="Treasurebox_BIG002_1.3", type=LocationType.CHEST, region="m10BIG_002"),
    "Treasurebox_BIG005_1.0": RitualLocationData(id=0xb1202, name="Treasurebox_BIG005_1.0", type=LocationType.CHEST, region="m10BIG_005"),
    "Treasurebox_BIG005_1.1": RitualLocationData(id=0xb1203, name="Treasurebox_BIG005_1.1", type=LocationType.CHEST, region="m10BIG_005"),
    "Treasurebox_BIG005_1.2": RitualLocationData(id=0xb1204, name="Treasurebox_BIG005_1.2", type=LocationType.CHEST, region="m10BIG_005"),
    "Treasurebox_BIG005_1.3": RitualLocationData(id=0xb1205, name="Treasurebox_BIG005_1.3", type=LocationType.CHEST, region="m10BIG_005"),
    "Treasurebox_BIG006_1.0": RitualLocationData(id=0xb1206, name="Treasurebox_BIG006_1.0", type=LocationType.CHEST, region="m10BIG_006"),
    "Treasurebox_BIG006_1.1": RitualLocationData(id=0xb1207, name="Treasurebox_BIG006_1.1", type=LocationType.CHEST, region="m10BIG_006"),
    "Treasurebox_BIG006_1.2": RitualLocationData(id=0xb1208, name="Treasurebox_BIG006_1.2", type=LocationType.CHEST, region="m10BIG_006"),
    "Treasurebox_BIG006_1.3": RitualLocationData(id=0xb1209, name="Treasurebox_BIG006_1.3", type=LocationType.CHEST, region="m10BIG_006"),
    "Treasurebox_BIG006_2": RitualLocationData(id=0xb120a, name="Treasurebox_BIG006_2", type=LocationType.CHEST, region="m10BIG_006"),
    "Treasurebox_BIG006_4.0": RitualLocationData(id=0xb120b, name="Treasurebox_BIG006_4.0", type=LocationType.CHEST, region="m10BIG_006"),
    "Treasurebox_BIG006_4.1": RitualLocationData(id=0xb120c, name="Treasurebox_BIG006_4.1", type=LocationType.CHEST, region="m10BIG_006"),
    "Treasurebox_BIG006_4.2": RitualLocationData(id=0xb120d, name="Treasurebox_BIG006_4.2", type=LocationType.CHEST, region="m10BIG_006"),
    "Treasurebox_BIG006_4.3": RitualLocationData(id=0xb120e, name="Treasurebox_BIG006_4.3", type=LocationType.CHEST, region="m10BIG_006"),
    "Treasurebox_BIG006_5": RitualLocationData(id=0xb120f, name="Treasurebox_BIG006_5", type=LocationType.CHEST, region="m10BIG_006"),
    "Treasurebox_BIG006_6": RitualLocationData(id=0xb1210, name="Treasurebox_BIG006_6", type=LocationType.CHEST, region="m10BIG_006"),
    "Treasurebox_BIG007_1.0": RitualLocationData(id=0xb1211, name="Treasurebox_BIG007_1.0", type=LocationType.CHEST, region="m10BIG_007"),
    "Treasurebox_BIG007_1.1": RitualLocationData(id=0xb1212, name="Treasurebox_BIG007_1.1", type=LocationType.CHEST, region="m10BIG_007"),
    "Treasurebox_BIG007_1.2": RitualLocationData(id=0xb1213, name="Treasurebox_BIG007_1.2", type=LocationType.CHEST, region="m10BIG_007"),
    "Treasurebox_BIG007_1.3": RitualLocationData(id=0xb1214, name="Treasurebox_BIG007_1.3", type=LocationType.CHEST, region="m10BIG_007"),
    "Treasurebox_BIG008_1.0": RitualLocationData(id=0xb1215, name="Treasurebox_BIG008_1.0", type=LocationType.CHEST, region="m10BIG_008"),
    "Treasurebox_BIG008_1.1": RitualLocationData(id=0xb1216, name="Treasurebox_BIG008_1.1", type=LocationType.CHEST, region="m10BIG_008"),
    "Treasurebox_BIG008_1.2": RitualLocationData(id=0xb1217, name="Treasurebox_BIG008_1.2", type=LocationType.CHEST, region="m10BIG_008"),
    "Treasurebox_BIG008_1.3": RitualLocationData(id=0xb1218, name="Treasurebox_BIG008_1.3", type=LocationType.CHEST, region="m10BIG_008"),
    "Treasurebox_BIG010_1": RitualLocationData(id=0xb1219, name="Treasurebox_BIG010_1", type=LocationType.CHEST, region="m10BIG_010"),
    "Treasurebox_BIG012_1.0": RitualLocationData(id=0xb121a, name="Treasurebox_BIG012_1.0", type=LocationType.CHEST, region="m10BIG_012"),
    "Treasurebox_BIG012_1.1": RitualLocationData(id=0xb121b, name="Treasurebox_BIG012_1.1", type=LocationType.CHEST, region="m10BIG_012"),
    "Treasurebox_BIG012_1.2": RitualLocationData(id=0xb121c, name="Treasurebox_BIG012_1.2", type=LocationType.CHEST, region="m10BIG_012"),
    "Treasurebox_BIG012_1.3": RitualLocationData(id=0xb121d, name="Treasurebox_BIG012_1.3", type=LocationType.CHEST, region="m10BIG_012"),
    "Treasurebox_BIG012_2.0": RitualLocationData(id=0xb121e, name="Treasurebox_BIG012_2.0", type=LocationType.CHEST, region="m10BIG_012"),
    "Treasurebox_BIG012_2.1": RitualLocationData(id=0xb121f, name="Treasurebox_BIG012_2.1", type=LocationType.CHEST, region="m10BIG_012"),
    "Treasurebox_BIG012_2.2": RitualLocationData(id=0xb1220, name="Treasurebox_BIG012_2.2", type=LocationType.CHEST, region="m10BIG_012"),
    "Treasurebox_BIG012_2.3": RitualLocationData(id=0xb1221, name="Treasurebox_BIG012_2.3", type=LocationType.CHEST, region="m10BIG_012"),
    "Treasurebox_BIG012_3": RitualLocationData(id=0xb1222, name="Treasurebox_BIG012_3", type=LocationType.CHEST, region="m10BIG_012"),
    "Treasurebox_BIG013_1.0": RitualLocationData(id=0xb1223, name="Treasurebox_BIG013_1.0", type=LocationType.CHEST, region="m10BIG_013"),
    "Treasurebox_BIG013_1.1": RitualLocationData(id=0xb1224, name="Treasurebox_BIG013_1.1", type=LocationType.CHEST, region="m10BIG_013"),
    "Treasurebox_BIG013_1.2": RitualLocationData(id=0xb1225, name="Treasurebox_BIG013_1.2", type=LocationType.CHEST, region="m10BIG_013"),
    "Treasurebox_BIG013_1.3": RitualLocationData(id=0xb1226, name="Treasurebox_BIG013_1.3", type=LocationType.CHEST, region="m10BIG_013"),
    "Treasurebox_BIG014_1": RitualLocationData(id=0xb1227, name="Treasurebox_BIG014_1", type=LocationType.CHEST, region="m10BIG_014"),
    "Treasurebox_BIG016_1.0": RitualLocationData(id=0xb1228, name="Treasurebox_BIG016_1.0", type=LocationType.CHEST, region="m10BIG_016"),
    "Treasurebox_BIG016_1.1": RitualLocationData(id=0xb1229, name="Treasurebox_BIG016_1.1", type=LocationType.CHEST, region="m10BIG_016"),
    "Treasurebox_BIG016_1.2": RitualLocationData(id=0xb122a, name="Treasurebox_BIG016_1.2", type=LocationType.CHEST, region="m10BIG_016"),
    "Treasurebox_BIG016_1.3": RitualLocationData(id=0xb122b, name="Treasurebox_BIG016_1.3", type=LocationType.CHEST, region="m10BIG_016"),
    "Treasurebox_BIG016_2.0": RitualLocationData(id=0xb122c, name="Treasurebox_BIG016_2.0", type=LocationType.CHEST, region="m10BIG_016"),
    "Treasurebox_BIG016_2.1": RitualLocationData(id=0xb122d, name="Treasurebox_BIG016_2.1", type=LocationType.CHEST, region="m10BIG_016"),
    "Treasurebox_BIG016_2.2": RitualLocationData(id=0xb122e, name="Treasurebox_BIG016_2.2", type=LocationType.CHEST, region="m10BIG_016"),
    "Treasurebox_BIG016_2.3": RitualLocationData(id=0xb122f, name="Treasurebox_BIG016_2.3", type=LocationType.CHEST, region="m10BIG_016"),
    "Treasurebox_BIG016_3.0": RitualLocationData(id=0xb1230, name="Treasurebox_BIG016_3.0", type=LocationType.CHEST, region="m10BIG_016"),
    "Treasurebox_BIG016_3.1": RitualLocationData(id=0xb1231, name="Treasurebox_BIG016_3.1", type=LocationType.CHEST, region="m10BIG_016"),
    "Treasurebox_BIG016_3.2": RitualLocationData(id=0xb1232, name="Treasurebox_BIG016_3.2", type=LocationType.CHEST, region="m10BIG_016"),
    "Treasurebox_BIG016_3.3": RitualLocationData(id=0xb1233, name="Treasurebox_BIG016_3.3", type=LocationType.CHEST, region="m10BIG_016"),
    "Treasurebox_ICE001_1.0": RitualLocationData(id=0xb1234, name="Treasurebox_ICE001_1.0", type=LocationType.CHEST, region="m18ICE_001"),
    "Treasurebox_ICE001_1.1": RitualLocationData(id=0xb1235, name="Treasurebox_ICE001_1.1", type=LocationType.CHEST, region="m18ICE_001"),
    "Treasurebox_ICE001_1.2": RitualLocationData(id=0xb1236, name="Treasurebox_ICE001_1.2", type=LocationType.CHEST, region="m18ICE_001"),
    "Treasurebox_ICE001_1.3": RitualLocationData(id=0xb1237, name="Treasurebox_ICE001_1.3", type=LocationType.CHEST, region="m18ICE_001"),
    "Treasurebox_ICE001_2.0": RitualLocationData(id=0xb1238, name="Treasurebox_ICE001_2.0", type=LocationType.CHEST, region="m18ICE_001"),
    "Treasurebox_ICE001_2.1": RitualLocationData(id=0xb1239, name="Treasurebox_ICE001_2.1", type=LocationType.CHEST, region="m18ICE_001"),
    "Treasurebox_ICE001_2.2": RitualLocationData(id=0xb123a, name="Treasurebox_ICE001_2.2", type=LocationType.CHEST, region="m18ICE_001"),
    "Treasurebox_ICE001_2.3": RitualLocationData(id=0xb123b, name="Treasurebox_ICE001_2.3", type=LocationType.CHEST, region="m18ICE_001"),
    "Treasurebox_ICE002_1.0": RitualLocationData(id=0xb123c, name="Treasurebox_ICE002_1.0", type=LocationType.CHEST, region="m18ICE_002"),
    "Treasurebox_ICE002_1.1": RitualLocationData(id=0xb123d, name="Treasurebox_ICE002_1.1", type=LocationType.CHEST, region="m18ICE_002"),
    "Treasurebox_ICE002_1.2": RitualLocationData(id=0xb123e, name="Treasurebox_ICE002_1.2", type=LocationType.CHEST, region="m18ICE_002"),
    "Treasurebox_ICE002_1.3": RitualLocationData(id=0xb123f, name="Treasurebox_ICE002_1.3", type=LocationType.CHEST, region="m18ICE_002"),
    "Treasurebox_ICE003_1": RitualLocationData(id=0xb1240, name="Treasurebox_ICE003_1", type=LocationType.CHEST, region="m18ICE_003"),
    "Treasurebox_ICE003_2": RitualLocationData(id=0xb1241, name="Treasurebox_ICE003_2", type=LocationType.CHEST, region="m18ICE_003"),
    "Treasurebox_ICE006_1.0": RitualLocationData(id=0xb1242, name="Treasurebox_ICE006_1.0", type=LocationType.CHEST, region="m18ICE_006"),
    "Treasurebox_ICE006_1.1": RitualLocationData(id=0xb1243, name="Treasurebox_ICE006_1.1", type=LocationType.CHEST, region="m18ICE_006"),
    "Treasurebox_ICE006_1.2": RitualLocationData(id=0xb1244, name="Treasurebox_ICE006_1.2", type=LocationType.CHEST, region="m18ICE_006"),
    "Treasurebox_ICE006_1.3": RitualLocationData(id=0xb1245, name="Treasurebox_ICE006_1.3", type=LocationType.CHEST, region="m18ICE_006"),
    "Treasurebox_ICE008_1": RitualLocationData(id=0xb1246, name="Treasurebox_ICE008_1", type=LocationType.CHEST, region="m18ICE_008"),
    "Treasurebox_ICE008_2.0": RitualLocationData(id=0xb1247, name="Treasurebox_ICE008_2.0", type=LocationType.CHEST, region="m18ICE_008"),
    "Treasurebox_ICE008_2.1": RitualLocationData(id=0xb1248, name="Treasurebox_ICE008_2.1", type=LocationType.CHEST, region="m18ICE_008"),
    "Treasurebox_ICE008_2.2": RitualLocationData(id=0xb1249, name="Treasurebox_ICE008_2.2", type=LocationType.CHEST, region="m18ICE_008"),
    "Treasurebox_ICE008_2.3": RitualLocationData(id=0xb124a, name="Treasurebox_ICE008_2.3", type=LocationType.CHEST, region="m18ICE_008"),
    "Treasurebox_ICE010_1.0": RitualLocationData(id=0xb124b, name="Treasurebox_ICE010_1.0", type=LocationType.CHEST, region="m18ICE_010"),
    "Treasurebox_ICE010_1.1": RitualLocationData(id=0xb124c, name="Treasurebox_ICE010_1.1", type=LocationType.CHEST, region="m18ICE_010"),
    "Treasurebox_ICE010_1.2": RitualLocationData(id=0xb124d, name="Treasurebox_ICE010_1.2", type=LocationType.CHEST, region="m18ICE_010"),
    "Treasurebox_ICE010_1.3": RitualLocationData(id=0xb124e, name="Treasurebox_ICE010_1.3", type=LocationType.CHEST, region="m18ICE_010"),
    "Treasurebox_ICE011_1.0": RitualLocationData(id=0xb124f, name="Treasurebox_ICE011_1.0", type=LocationType.CHEST, region="m18ICE_011"),
    "Treasurebox_ICE011_1.1": RitualLocationData(id=0xb1250, name="Treasurebox_ICE011_1.1", type=LocationType.CHEST, region="m18ICE_011"),
    "Treasurebox_ICE011_1.2": RitualLocationData(id=0xb1251, name="Treasurebox_ICE011_1.2", type=LocationType.CHEST, region="m18ICE_011"),
    "Treasurebox_ICE011_1.3": RitualLocationData(id=0xb1252, name="Treasurebox_ICE011_1.3", type=LocationType.CHEST, region="m18ICE_011"),
    "Treasurebox_ICE013_1": RitualLocationData(id=0xb1253, name="Treasurebox_ICE013_1", type=LocationType.CHEST, region="m18ICE_013"),
    "Treasurebox_ICE014_1.0": RitualLocationData(id=0xb1254, name="Treasurebox_ICE014_1.0", type=LocationType.CHEST, region="m18ICE_014"),
    "Treasurebox_ICE014_1.1": RitualLocationData(id=0xb1255, name="Treasurebox_ICE014_1.1", type=LocationType.CHEST, region="m18ICE_014"),
    "Treasurebox_ICE014_1.2": RitualLocationData(id=0xb1256, name="Treasurebox_ICE014_1.2", type=LocationType.CHEST, region="m18ICE_014"),
    "Treasurebox_ICE014_1.3": RitualLocationData(id=0xb1257, name="Treasurebox_ICE014_1.3", type=LocationType.CHEST, region="m18ICE_014"),
    "Treasurebox_JRN001_1.0": RitualLocationData(id=0xb1280, name="Treasurebox_JRN001_1.0", type=LocationType.CHEST, region="m20JRN_001"),
    "Treasurebox_JRN001_1.1": RitualLocationData(id=0xb1281, name="Treasurebox_JRN001_1.1", type=LocationType.CHEST, region="m20JRN_001"),
    "Treasurebox_JRN001_1.2": RitualLocationData(id=0xb1282, name="Treasurebox_JRN001_1.2", type=LocationType.CHEST, region="m20JRN_001"),
    "Treasurebox_JRN001_1.3": RitualLocationData(id=0xb1283, name="Treasurebox_JRN001_1.3", type=LocationType.CHEST, region="m20JRN_001"),
    "Treasurebox_JRN001_2.0": RitualLocationData(id=0xb1284, name="Treasurebox_JRN001_2.0", type=LocationType.CHEST, region="m20JRN_001"),
    "Treasurebox_JRN001_2.1": RitualLocationData(id=0xb1285, name="Treasurebox_JRN001_2.1", type=LocationType.CHEST, region="m20JRN_001"),
    "Treasurebox_JRN001_2.2": RitualLocationData(id=0xb1286, name="Treasurebox_JRN001_2.2", type=LocationType.CHEST, region="m20JRN_001"),
    "Treasurebox_JRN001_2.3": RitualLocationData(id=0xb1287, name="Treasurebox_JRN001_2.3", type=LocationType.CHEST, region="m20JRN_001"),
    "Treasurebox_JRN001_3.0": RitualLocationData(id=0xb1288, name="Treasurebox_JRN001_3.0", type=LocationType.CHEST, region="m20JRN_001"),
    "Treasurebox_JRN001_3.1": RitualLocationData(id=0xb1289, name="Treasurebox_JRN001_3.1", type=LocationType.CHEST, region="m20JRN_001"),
    "Treasurebox_JRN001_3.2": RitualLocationData(id=0xb128a, name="Treasurebox_JRN001_3.2", type=LocationType.CHEST, region="m20JRN_001"),
    "Treasurebox_JRN001_3.3": RitualLocationData(id=0xb128b, name="Treasurebox_JRN001_3.3", type=LocationType.CHEST, region="m20JRN_001"),
    "Treasurebox_JRN002_1": RitualLocationData(id=0xb128c, name="Treasurebox_JRN002_1", type=LocationType.CHEST, region="m20JRN_002"),
    "Treasurebox_JRN004_1": RitualLocationData(id=0xb128d, name="Treasurebox_JRN004_1", type=LocationType.CHEST, region="m20JRN_004"),
}

BREAKABLE_WALLS = {
    "Wall_SIP004_1": RitualLocationData(id=0xb1258, name="Wall_SIP004_1", type=LocationType.CHEST, region="m01SIP_004"),
    "Wall_SIP009_1": RitualLocationData(id=0xb1259, name="Wall_SIP009_1", type=LocationType.CHEST, region="m01SIP_009"),
    "Wall_SIP014_1": RitualLocationData(id=0xb125a, name="Wall_SIP014_1", type=LocationType.CHEST, region="m01SIP_014"),
    "Wall_SIP016_1": RitualLocationData(id=0xb125b, name="Wall_SIP016_1", type=LocationType.CHEST, region="m01SIP_016"),
    "Wall_ENT002_1": RitualLocationData(id=0xb125c, name="Wall_ENT002_1", type=LocationType.CHEST, region="m03ENT_002"),
    "Wall_ENT012_1": RitualLocationData(id=0xb125d, name="Wall_ENT012_1", type=LocationType.CHEST, region="m03ENT_012"),
    "Wall_GDN006_1": RitualLocationData(id=0xb125e, name="Wall_GDN006_1", type=LocationType.CHEST, region="m04GDN_006"),
    "Wall_SAN000_1": RitualLocationData(id=0xb125f, name="Wall_SAN000_1", type=LocationType.CHEST, region="m05SAN_000"),
    "Wall_SAN005_1": RitualLocationData(id=0xb1260, name="Wall_SAN005_1", type=LocationType.CHEST, region="m05SAN_005"),
    "Wall_SAN019_1": RitualLocationData(id=0xb1261, name="Wall_SAN019_1", type=LocationType.CHEST, region="m05SAN_019"),
    "Wall_KNG000_1": RitualLocationData(id=0xb1262, name="Wall_KNG000_1", type=LocationType.CHEST, region="m06KNG_000"),
    "Wall_KNG007_1": RitualLocationData(id=0xb1263, name="Wall_KNG007_1", type=LocationType.CHEST, region="m06KNG_007"),
    "Wall_LIB004_1": RitualLocationData(id=0xb1264, name="Wall_LIB004_1", type=LocationType.CHEST, region="m07LIB_004"),
    "Wall_LIB019_1": RitualLocationData(id=0xb1265, name="Wall_LIB019_1", type=LocationType.CHEST, region="m07LIB_019"),
    "Wall_LIB025_1": RitualLocationData(id=0xb1266, name="Wall_LIB025_1", type=LocationType.CHEST, region="m07LIB_025"),
    "Wall_TWR006_1": RitualLocationData(id=0xb1267, name="Wall_TWR006_1", type=LocationType.CHEST, region="m08TWR_006"),
    "Wall_TWR013_1": RitualLocationData(id=0xb1268, name="Wall_TWR013_1", type=LocationType.CHEST, region="m08TWR_013"),
    "Wall_TWR016_1": RitualLocationData(id=0xb1269, name="Wall_TWR016_1", type=LocationType.CHEST, region="m08TWR_016"),
    "Wall_TRN005_1": RitualLocationData(id=0xb126a, name="Wall_TRN005_1", type=LocationType.CHEST, region="m09TRN_005"),
    "Wall_UGD000_1": RitualLocationData(id=0xb126b, name="Wall_UGD000_1", type=LocationType.CHEST, region="m11UGD_000"),
    "Wall_UGD003_1": RitualLocationData(id=0xb126c, name="Wall_UGD003_1", type=LocationType.CHEST, region="m11UGD_003"),
    "Wall_UGD006_1": RitualLocationData(id=0xb126d, name="Wall_UGD006_1", type=LocationType.CHEST, region="m11UGD_006"),
    "Wall_UGD012_1": RitualLocationData(id=0xb126e, name="Wall_UGD012_1", type=LocationType.CHEST, region="m11UGD_012"),
    "Wall_UGD020_1": RitualLocationData(id=0xb126f, name="Wall_UGD020_1", type=LocationType.CHEST, region="m11UGD_020"),
    "Wall_UGD031_1": RitualLocationData(id=0xb1270, name="Wall_UGD031_1", type=LocationType.CHEST, region="m11UGD_031"),
    "Wall_UGD037_1": RitualLocationData(id=0xb1271, name="Wall_UGD037_1", type=LocationType.CHEST, region="m11UGD_037"),
    "Wall_UGD046_1": RitualLocationData(id=0xb1272, name="Wall_UGD046_1", type=LocationType.CHEST, region="m11UGD_046"),
    "Wall_UGD056_1": RitualLocationData(id=0xb1273, name="Wall_UGD056_1", type=LocationType.CHEST, region="m11UGD_056"),
    "Wall_SND001_1": RitualLocationData(id=0xb1274, name="Wall_SND001_1", type=LocationType.CHEST, region="m12SND_001"),
    "Wall_SND019_1": RitualLocationData(id=0xb1275, name="Wall_SND019_1", type=LocationType.CHEST, region="m12SND_019"),
    "Wall_TAR007_1": RitualLocationData(id=0xb1276, name="Wall_TAR007_1", type=LocationType.CHEST, region="m14TAR_007"),
    "Wall_JPN011_1": RitualLocationData(id=0xb1277, name="Wall_JPN011_1", type=LocationType.CHEST, region="m15JPN_011"),
    "Wall_JPN013_1": RitualLocationData(id=0xb1278, name="Wall_JPN013_1", type=LocationType.CHEST, region="m15JPN_013"),
    "Wall_RVA011_1": RitualLocationData(id=0xb1279, name="Wall_RVA011_1", type=LocationType.CHEST, region="m17RVA_011"),
    "Wall_BIG002_1": RitualLocationData(id=0xb127a, name="Wall_BIG002_1", type=LocationType.CHEST, region="m10BIG_002"),
    "Wall_BIG012_1": RitualLocationData(id=0xb127b, name="Wall_BIG012_1", type=LocationType.CHEST, region="m10BIG_012"),
    "Wall_BIG016_1": RitualLocationData(id=0xb127c, name="Wall_BIG016_1", type=LocationType.CHEST, region="m10BIG_016"),
    "Wall_ICE003_1": RitualLocationData(id=0xb127d, name="Wall_ICE003_1", type=LocationType.CHEST, region="m18ICE_003"),
    "Wall_ICE010_1": RitualLocationData(id=0xb127e, name="Wall_ICE010_1", type=LocationType.CHEST, region="m18ICE_010"),
    "Wall_ICE017_1": RitualLocationData(id=0xb127f, name="Wall_ICE017_1", type=LocationType.CHEST, region="m18ICE_017"),
}

RED_CHESTS = {
    "Treasurebox_SIP019_1": RitualLocationData(id=0xb128e, name="Treasurebox_SIP019_1", type=LocationType.CHEST, region="m01SIP_019"),
    "Treasurebox_SIP021_2": RitualLocationData(id=0xb128f, name="Treasurebox_SIP021_2", type=LocationType.CHEST, region="m01SIP_021"),
    "Treasurebox_SIP025_1": RitualLocationData(id=0xb1290, name="Treasurebox_SIP025_1", type=LocationType.CHEST, region="m01SIP_025"),
    "Treasurebox_VIL001_1": RitualLocationData(id=0xb1291, name="Treasurebox_VIL001_1", type=LocationType.CHEST, region="m02VIL_001"),
    "Treasurebox_ENT002_2": RitualLocationData(id=0xb1041, name="Treasurebox_ENT002_2", type=LocationType.CHEST, region="m03ENT_002"),
    "Treasurebox_ENT004_1": RitualLocationData(id=0xb1293, name="Treasurebox_ENT004_1", type=LocationType.CHEST, region="m03ENT_004"),
    "Treasurebox_GDN007_1": RitualLocationData(id=0xb1294, name="Treasurebox_GDN007_1", type=LocationType.CHEST, region="m04GDN_007"),
    "Treasurebox_GDN012_1": RitualLocationData(id=0xb1295, name="Treasurebox_GDN012_1", type=LocationType.CHEST, region="m04GDN_012"),
    "Treasurebox_SAN016_4": RitualLocationData(id=0xb1296, name="Treasurebox_SAN016_4", type=LocationType.CHEST, region="m05SAN_016"),
    "Treasurebox_SAN019_2": RitualLocationData(id=0xb1297, name="Treasurebox_SAN019_2", type=LocationType.CHEST, region="m05SAN_019"),
    "Treasurebox_SAN021_5": RitualLocationData(id=0xb1298, name="Treasurebox_SAN021_5", type=LocationType.CHEST, region="m05SAN_021"),
    "Treasurebox_SAN021_2": RitualLocationData(id=0xb1299, name="Treasurebox_SAN021_2", type=LocationType.CHEST, region="m05SAN_021"),
    "Treasurebox_TRN002_5": RitualLocationData(id=0xb129a, name="Treasurebox_TRN002_5", type=LocationType.CHEST, region="m09TRN_002"),
    "Treasurebox_KNG017_3": RitualLocationData(id=0xb129b, name="Treasurebox_KNG017_3", type=LocationType.CHEST, region="m06KNG_017"),
    "Treasurebox_UGD009_4": RitualLocationData(id=0xb129c, name="Treasurebox_UGD009_4", type=LocationType.CHEST, region="m11UGD_009"),
    "Treasurebox_UGD025_1": RitualLocationData(id=0xb129d, name="Treasurebox_UGD025_1", type=LocationType.CHEST, region="m11UGD_025"),
    "Treasurebox_UGD044_2": RitualLocationData(id=0xb129e, name="Treasurebox_UGD044_2", type=LocationType.CHEST, region="m11UGD_044"),
    "Treasurebox_JPN002_2": RitualLocationData(id=0xb129f, name="Treasurebox_JPN002_2", type=LocationType.CHEST, region="m15JPN_002"),
    "Treasurebox_JPN010_2": RitualLocationData(id=0xb12a0, name="Treasurebox_JPN010_2", type=LocationType.CHEST, region="m15JPN_010"),
    "Treasurebox_BIG006_3": RitualLocationData(id=0xb12a1, name="Treasurebox_BIG006_3", type=LocationType.CHEST, region="m10BIG_006"),
    "Treasurebox_BIG011_1": RitualLocationData(id=0xb12a2, name="Treasurebox_BIG011_1", type=LocationType.CHEST, region="m10BIG_011"),
}

PURE_MIRIAM_CHESTS = {
    "Treasurebox_PureMiriam_Tiare": RitualLocationData(id=0xb12a3, name="Treasurebox_PureMiriam_Tiare", type=LocationType.CHEST, region="m10BIG_011"),
    "Treasurebox_PureMiriam_Hair": RitualLocationData(id=0xb12a4, name="Treasurebox_PureMiriam_Hair", type=LocationType.CHEST, region="m01SIP_003"),
    "Treasurebox_PureMiriam_Dress": RitualLocationData(id=0xb12a5, name="Treasurebox_PureMiriam_Dress", type=LocationType.CHEST, region="m08TWR_019"),
    "Treasurebox_PureMiriam_Sword": RitualLocationData(id=0xb12a6, name="Treasurebox_PureMiriam_Sword", type=LocationType.CHEST, region="m08TWR_016"),
}


ENEMY_LOCATIONS = {}

last_index = list(PURE_MIRIAM_CHESTS.values())[-1].id
for i, region in enumerate(regions.ENEMY_FLATTENED_REGIONS, start=last_index + 1):
    enemy = region.split("_")[0]
    location_name = f"{enemy}_Shard"
    ENEMY_LOCATIONS[location_name] = RitualLocationData(
        id=i,
        name=location_name,
        type=LocationType.ENEMY,
        region=region
    )

_LEGACY_CHEST_LOCATIONS = BLUE_AND_GREEN_CHESTS | RED_CHESTS | PURE_MIRIAM_CHESTS
_LEGACY_ENEMY_LOCATIONS = ENEMY_LOCATIONS

CHEST_CANDIDATES = {
    name: RitualLocationData(
        id=location_id,
        name=name,
        type=LocationType.CHEST,
        region=region,
        internal_name=internal_name,
    )
    for location_id, name, internal_name, region in CHEST_LOCATIONS
}

BREAKABLE_WALLS = {
    name: RitualLocationData(
        id=location_id,
        name=name,
        type=LocationType.WALL,
        region=region,
        internal_name=internal_name,
    )
    for location_id, name, internal_name, region in WALL_LOCATIONS
}

ENEMY_LOCATIONS = {
    ENEMY_LOCATION_NAMES[internal_name]: RitualLocationData(
        id=data.id,
        name=ENEMY_LOCATION_NAMES[internal_name],
        type=LocationType.ENEMY,
        region=data.region,
        internal_name=internal_name,
    )
    for internal_name, data in _LEGACY_ENEMY_LOCATIONS.items()
    if internal_name in ENEMY_LOCATION_NAMES
}
ENEMY_LOCATIONS.update({
    name: RitualLocationData(
        id=location_id,
        name=name,
        type=LocationType.ENEMY,
        region=region,
        internal_name=internal_name,
    )
    for location_id, name, internal_name, region in SPECIAL_ENEMY_LOCATIONS
})

INTERNAL_LOCATION_NAMES = {
    data.native_name: name
    for name, data in (CHEST_CANDIDATES | BREAKABLE_WALLS | ENEMY_LOCATIONS).items()
}

# Preserve the previous total item/location balance while adding one copy of
# every newly admitted equipment item. Candidate slots are always four per
# physical chest, but each seed activates a different subset.
LEGACY_ACTIVE_CHEST_COUNT = len(_LEGACY_CHEST_LOCATIONS)
ACTIVE_CHEST_COUNT = LEGACY_ACTIVE_CHEST_COUNT + sum(
    native_id not in PAID_DLC_NATIVE_ITEM_IDS
    for _item_id, _name, native_id, _category, _buy_price in EQUIPMENT_ITEMS
)


def active_chest_count(world: RitualWorld) -> int:
    enabled_equipment = enabled_dlc_native_item_ids(world.options, include_shards=False)
    return ACTIVE_CHEST_COUNT + sum(
        native_id in enabled_equipment
        for _item_id, _name, native_id, _category, _buy_price in EQUIPMENT_ITEMS
    )

WALL_AND_CHEST_LOCATIONS = CHEST_CANDIDATES | BREAKABLE_WALLS
ALL_RITUAL_LOCATIONS = WALL_AND_CHEST_LOCATIONS | ENEMY_LOCATIONS


LOCATION_NAME_TO_ID = {name: data.id for name, data in ALL_RITUAL_LOCATIONS.items()}

class RitualLocation(Location):
    game = "Bloodstained: Ritual of the Night"


def get_location_names_with_ids(location_names: list[str]) -> dict[str, int | None]:
    return {location_name: LOCATION_NAME_TO_ID[location_name] for location_name in location_names}


def create_all_locations(world: RitualWorld) -> None:
    create_chest_and_wall_locations(world)
    if world.options.shuffle_shards:
        create_enemy_locations(world)
    create_events_locations(world)


def create_chest_and_wall_locations(world: RitualWorld) -> None:
    chest_groups = defaultdict(list)
    for location, data in CHEST_CANDIDATES.items():
        chest_groups[data.native_name.rsplit(".", 1)[0]].append(location)

    ordered_groups = {
        native_name: sorted(group, key=lambda name: CHEST_CANDIDATES[name].native_name)
        for native_name, group in sorted(chest_groups.items())
    }
    selected_counts = {native_name: 1 for native_name in ordered_groups}
    remaining_slots = active_chest_count(world) - len(ordered_groups)
    while remaining_slots:
        expandable_groups = sorted(
            native_name
            for native_name, group in ordered_groups.items()
            if selected_counts[native_name] < len(group)
        )
        if not expandable_groups:
            raise ValueError("Active chest count exceeds the available candidate slots")
        selected_counts[world.random.choice(expandable_groups)] += 1
        remaining_slots -= 1

    selected_chests = {
        location
        for native_name, group in ordered_groups.items()
        for location in group[:selected_counts[native_name]]
    }
    world.active_chest_locations = selected_chests

    for location in sorted(selected_chests) + sorted(BREAKABLE_WALLS):
        data = ALL_RITUAL_LOCATIONS[location]
        tmp_region = world.get_region(logic.location_check_region(data.native_name, enemy=False))
        tmp_locations = get_location_names_with_ids([location])
        tmp_region.add_locations(tmp_locations)
        

def create_events_locations(world: RitualWorld) -> None:
    for event in world.logic_model.events:
        world.get_region(event.source).add_event(
            f"Logic Event: {event.name}",
            event.name,
            event.rule,
            location_type=RitualLocation,
            item_type=items.RitualItem,
        )

def create_enemy_locations(world: RitualWorld) -> None:
    for location_name, data in sorted(ENEMY_LOCATIONS.items()):
        if data.native_name == "N2013_Shard" and not world.options.iga_back_pack:
            continue
        check_region = logic.location_check_region(data.native_name, enemy=True)
        if check_region not in world.logic_model.generated_checks:
            continue
        tmp_region = world.get_region(check_region)
        tmp_locations = get_location_names_with_ids([location_name])
        tmp_region.add_locations(tmp_locations)
