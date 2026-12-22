import unittest

from MultiServer import ServerCommandProcessor


class TestCommandUsage(unittest.TestCase):
    def test_missing_arguments_show_the_usage(self) -> None:
        lines: list[str] = []
        processor = ServerCommandProcessor.__new__(ServerCommandProcessor)
        processor.output = lines.append
        for command, usage in (("/release", "Usage: /release <player_name>"),
                               ("/send_multiple 3", "Usage: /send_multiple <amount> <player_name> [item_name]"),
                               ("/countdown 1 2", "Usage: /countdown [seconds]")):
            lines.clear()
            processor(command)
            self.assertEqual(lines, [usage])
