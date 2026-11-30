import asyncio
import unittest

from CommonClient import CommonContext, logger


class TestPasswordPrompt(unittest.TestCase):
    """With slot passwords, a client asks for the slot name before that slot's password."""

    def run_auth(self, context_class, answers):
        prompts, given = [], list(answers)

        async def scenario():
            ctx = context_class(None, None)

            async def console_input():
                return given.pop(0)
            ctx.console_input = console_input
            with self.assertLogs(logger, "INFO") as logs:
                await ctx.server_auth(password_requested=True)
            prompts.extend(record.getMessage() for record in logs.records)
            return ctx

        return asyncio.run(scenario()), prompts

    def test_slot_name_then_password(self) -> None:
        ctx, prompts = self.run_auth(CommonContext, ["Player1", "hunter2"])
        self.assertEqual((ctx.auth, ctx.password), ("Player1", "hunter2"))
        self.assertEqual(prompts, ["Enter slot name:",
                                   'Enter the password for slot "Player1" (leave it empty if it has none):'])

    def test_no_name_prompt_when_the_game_provides_it(self) -> None:
        class GameNamedContext(CommonContext):
            asks_for_slot_name = False
        ctx, prompts = self.run_auth(GameNamedContext, ["hunter2"])
        self.assertEqual((ctx.auth, ctx.password), (None, "hunter2"))
        self.assertEqual(len(prompts), 1)
        self.assertNotIn("slot name", prompts[0])
