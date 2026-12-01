"""
Classes and functions related to AP items for Pokemon Emerald
"""
from BaseClasses import Item, ItemClassification

from .data import BASE_OFFSET, GAME_NAME, PokemonSource, data


class PokemonEmeraldItem(Item):
    game: str = GAME_NAME
    tags: frozenset[str]

    def __init__(self, name: str, classification: ItemClassification, code: int | None, player: int) -> None:
        super().__init__(name, classification, code, player)

        if code is None:
            self.tags = frozenset(["Event"])
        else:
            self.tags = data.items[code - BASE_OFFSET].tags


class PokemonEmeraldObtainPokemonEventItem(PokemonEmeraldItem):
    source: PokemonSource
    species: int

    def __init__(self, player: int, source: PokemonSource, species: int) -> None:
        super().__init__("", ItemClassification.progression, None, player)
        self.replace_species(species)
        self.source = source
    
    def replace_species(self, new_species: int):
        self.species = new_species
        self.name = f"OBTAIN_{data.species[new_species].name}"


def create_item_label_to_code_map() -> dict[str, int]:
    """
    Creates a map from item labels to their AP item id (code)
    """
    label_to_code_map: dict[str, int] = {}
    for item_value, attributes in data.items.items():
        label_to_code_map[attributes.label] = item_value + BASE_OFFSET

    return label_to_code_map


def get_item_classification(item_code: int) -> ItemClassification:
    """
    Returns the item classification for a given AP item id (code)
    """
    return data.items[item_code - BASE_OFFSET].classification
