"""Skip tests whose fixture games are not installed.

Slotlock.GG ships without bundled worlds, but parts of the inherited test suite use real
games (APQuest, A Link to the Past, the hidden "debug" world) as fixtures. Those tests run
again automatically once the world is added to /worlds or installed as an .apworld.

The check runs when the test runs, not at import, so importing a test module never loads
the worlds package (some tests assert that it stays unloaded).
"""
import functools
import inspect
import typing
import unittest


def installed_games() -> set[str]:
    import worlds
    worlds.ensure_worlds_loaded(write_launcher_cache=False)
    return set(worlds.AutoWorldRegister.world_types)


def _skip_reason_for_games(games: tuple[str, ...]) -> str | None:
    installed = installed_games()
    missing = [game for game in games if game not in installed]
    return f"requires world(s) not installed: {', '.join(missing)}" if missing else None


def _skip_reason_for_listed_game() -> str | None:
    import worlds
    installed_games()
    listed = [game for game, world in worlds.AutoWorldRegister.world_types.items()
              if not world.hidden and game != "Archipelago"]
    return None if listed else "requires at least one installed, non-hidden world"


def _skip_when(get_reason: typing.Callable[[], str | None]):
    def decorator(target):
        if inspect.isclass(target):
            original_setup = target.setUp

            @functools.wraps(original_setup)
            def setUp(self, *args, **kwargs):
                reason = get_reason()
                if reason:
                    self.skipTest(reason)
                return original_setup(self, *args, **kwargs)

            target.setUp = setUp
            return target

        @functools.wraps(target)
        def wrapper(self, *args, **kwargs):
            reason = get_reason()
            if reason:
                self.skipTest(reason)
            return target(self, *args, **kwargs)

        return wrapper

    return decorator


def requires_games(*games: str):
    """Skip the test (method or TestCase class) unless every named game is installed."""
    return _skip_when(lambda: _skip_reason_for_games(games))


def requires_listed_game():
    """Skip the test unless at least one non-hidden game is installed, e.g. for pages that list games."""
    return _skip_when(_skip_reason_for_listed_game)
