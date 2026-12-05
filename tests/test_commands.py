import unittest

from bgapi_client.commands import (
    BadArgument,
    Bot,
    CheckFailure,
    CommandInvokeError,
    CommandNotFound,
    Context,
    MissingRequiredArgument,
    NoDirectMessage,
    NoGroupMessage,
    TooManyArguments,
    check,
    direct_only,
    group_only,
)
from bgapi_client.models import DirectMessage, GroupMessage


class FakeGroupAPI:
    def __init__(self):
        self.text_calls = []
        self.image_calls = []
        self.voice_calls = []

    async def async_send_text(self, group_id, content, **kwargs):
        self.text_calls.append((group_id, content, kwargs))
        return "group-text"

    async def async_send_image(self, group_id, image_url, **kwargs):
        self.image_calls.append((group_id, image_url, kwargs))
        return "group-image"

    async def async_send_voice(self, group_id, voice_url, **kwargs):
        self.voice_calls.append((group_id, voice_url, kwargs))
        return "group-voice"


class FakeDirectAPI:
    def __init__(self):
        self.text_calls = []
        self.image_calls = []
        self.voice_calls = []

    async def async_send_text(self, user_id, content, **kwargs):
        self.text_calls.append((user_id, content, kwargs))
        return "direct-text"

    async def async_send_image(self, user_id, image_url, **kwargs):
        self.image_calls.append((user_id, image_url, kwargs))
        return "direct-image"

    async def async_send_voice(self, user_id, voice_url, **kwargs):
        self.voice_calls.append((user_id, voice_url, kwargs))
        return "direct-voice"


class FakeAccount:
    def __init__(self):
        self.group = FakeGroupAPI()
        self.direct = FakeDirectAPI()


class FakeSubscription:
    def __init__(self):
        self.stopped = False

    def stop(self):
        self.stopped = True


class FakeListener:
    def __init__(self):
        self.calls = []
        self.subscriptions = []

    def listen(self, callback):
        self.calls.append(callback)
        subscription = FakeSubscription()
        self.subscriptions.append(subscription)
        return subscription


class FakeStartAccount:
    def __init__(self):
        self.group = FakeListener()
        self.direct = FakeListener()


def group_message(text="!ping", *, sender="7", is_self=False):
    return GroupMessage(
        group_id="42",
        sender_id=sender,
        object_name="RC:TxtMsg",
        text=text,
        message_uid="M-1",
        sent_at=1796489000000,
        is_self=is_self,
    )


def direct_message(text="!ping", *, sender="7", is_self=False):
    return DirectMessage(
        conversation_id="8",
        sender_id=sender,
        target_id="8",
        object_name="RC:TxtMsg",
        text=text,
        message_uid="D-1",
        sent_at=1796489000000,
        is_self=is_self,
    )


class CommandTests(unittest.IsolatedAsyncioTestCase):
    def bot(self, *, help_command=False):
        return Bot(FakeAccount(), prefix="!", help_command=help_command)

    async def test_prefix_command_with_converted_argument(self):
        bot = self.bot()
        seen = []

        @bot.command(name="echo", aliases=["say"])
        async def echo(ctx: Context, count: int) -> None:
            seen.append((ctx.is_group, count))
            await ctx.reply(str(count))

        ctx = await bot.process_message(group_message("!echo 42"))
        self.assertIsNotNone(ctx)
        self.assertEqual(seen, [(True, 42)])
        self.assertEqual(bot.account.group.text_calls[0][1], "42")

    async def test_direct_reply_and_quoted_arguments(self):
        bot = self.bot()
        seen = []

        @bot.command(name="say")
        async def say(ctx: Context, *words: str) -> None:
            seen.append(words)
            await ctx.reply(" ".join(words))

        await bot.process_message(direct_message('!say "hello world" again'))
        self.assertEqual(seen, [("hello world", "again")])
        self.assertEqual(bot.account.direct.text_calls[0][1], "hello world again")

    async def test_aliases_and_case_insensitive_lookup(self):
        bot = self.bot()
        called = []

        @bot.command(name="ping", aliases=["p"])
        async def ping(ctx: Context) -> None:
            called.append(True)

        await bot.process_message(group_message("!P"))
        self.assertEqual(called, [True])

    async def test_missing_and_invalid_arguments_are_reported(self):
        bot = self.bot()
        errors = []

        @bot.event
        async def on_command_error(ctx, error):
            errors.append(error)

        @bot.command(name="need")
        async def need(ctx: Context, value: int) -> None:
            pass

        await bot.process_message(group_message("!need"))
        await bot.process_message(group_message("!need nope"))
        self.assertIsInstance(errors[0], MissingRequiredArgument)
        self.assertIsInstance(errors[1], BadArgument)

    async def test_too_many_arguments(self):
        bot = self.bot()
        errors = []

        @bot.event
        async def on_command_error(ctx, error):
            errors.append(error)

        @bot.command(name="one")
        async def one(ctx: Context, value: str) -> None:
            pass

        await bot.process_message(group_message("!one a b"))
        self.assertIsInstance(errors[0], TooManyArguments)

    async def test_command_not_found(self):
        bot = self.bot()
        errors = []

        @bot.event
        async def on_command_error(ctx, error):
            errors.append(error)

        await bot.process_message(group_message("!missing"))
        self.assertIsInstance(errors[0], CommandNotFound)

    async def test_group_and_direct_restrictions(self):
        bot = self.bot()
        errors = []

        @bot.event
        async def on_command_error(ctx, error):
            errors.append(error)

        @bot.command(name="group", group_only=True)
        async def group(ctx: Context) -> None:
            pass

        @bot.command(name="direct", direct_only=True)
        async def direct(ctx: Context) -> None:
            pass

        await bot.process_message(direct_message("!group"))
        await bot.process_message(group_message("!direct"))
        self.assertIsInstance(errors[0], NoGroupMessage)
        self.assertIsInstance(errors[1], NoDirectMessage)

    async def test_custom_check(self):
        bot = self.bot()
        errors = []

        @bot.event
        async def on_command_error(ctx, error):
            errors.append(error)

        def allowed(ctx):
            return ctx.author_id == "7"

        @bot.command(name="checked")
        @check(allowed)
        async def checked(ctx: Context) -> None:
            pass

        await bot.process_message(group_message("!checked"))
        await bot.process_message(group_message("!checked", sender="8"))
        self.assertIsInstance(errors[-1], CheckFailure)

    async def test_command_group_subcommands(self):
        bot = self.bot()
        seen = []

        @bot.group(name="admin")
        async def admin(ctx: Context) -> None:
            seen.append("group")

        @admin.command(name="ping")
        async def admin_ping(ctx: Context) -> None:
            seen.append("ping")

        await bot.process_message(group_message("!admin"))
        await bot.process_message(group_message("!admin ping"))
        self.assertEqual(seen, ["group", "ping"])

    async def test_help_command(self):
        bot = self.bot(help_command=True)
        await bot.process_message(group_message("!help"))
        self.assertIn("Commands:", bot.account.group.text_calls[0][1])

    async def test_context_media_sends_preview(self):
        bot = self.bot()
        seen = []

        @bot.command(name="image")
        async def image(ctx: Context) -> None:
            seen.append(await ctx.send_image("https://cdn.example/x.jpg", preview=b"preview"))

        @bot.command(name="voice")
        async def voice(ctx: Context) -> None:
            seen.append(await ctx.send_voice("https://cdn.example/x.aac", duration=3))

        await bot.process_message(group_message("!image"))
        await bot.process_message(group_message("!voice"))
        self.assertEqual(seen, ["group-image", "group-voice"])
        self.assertEqual(bot.account.group.image_calls[0][2]["preview"], b"preview")

    async def test_self_messages_are_ignored(self):
        bot = self.bot()
        called = []

        @bot.command(name="ping")
        async def ping(ctx: Context) -> None:
            called.append(True)

        self.assertIsNone(await bot.process_message(group_message("!ping", is_self=True)))
        self.assertEqual(called, [])

    async def test_exception_wrapped_as_invoke_error(self):
        bot = self.bot()
        errors = []

        @bot.event
        async def on_command_error(ctx, error):
            errors.append(error)

        @bot.command(name="boom")
        async def boom(ctx: Context) -> None:
            raise RuntimeError("bad")

        await bot.process_message(group_message("!boom"))
        self.assertIsInstance(errors[0], CommandInvokeError)

    async def test_callback_exception_is_wrapped(self):
        bot = self.bot()
        errors = []

        @bot.event
        async def on_command_error(ctx, error):
            errors.append(error)

        @bot.command(name="syncboom")
        def syncboom(ctx: Context) -> None:
            raise ValueError("bad")

        await bot.process_message(group_message("!syncboom"))
        self.assertIsInstance(errors[0], CommandInvokeError)

    async def test_bool_float_and_user_conversion(self):
        from bgapi_client.commands import UserConverter

        bot = self.bot()
        seen = []

        @bot.command(name="types")
        async def types(ctx: Context, enabled: bool, amount: float, user_id: UserConverter) -> None:
            seen.append((enabled, amount, user_id))

        await bot.process_message(group_message("!types yes 2.5 123"))
        self.assertEqual(seen, [(True, 2.5, 123)])

    async def test_events_fire_in_order(self):
        bot = self.bot()
        seen = []

        @bot.event
        async def on_message(message):
            seen.append("message")

        @bot.event
        async def on_command(ctx):
            seen.append("command")

        @bot.event
        async def on_command_completion(ctx):
            seen.append("completion")

        @bot.command(name="ping")
        async def ping(ctx: Context) -> None:
            pass

        await bot.process_message(group_message("!ping"))
        self.assertEqual(seen, ["message", "command", "completion"])

    async def test_case_sensitive_mode(self):
        bot = Bot(FakeAccount(), prefix="!", case_insensitive=False, help_command=False)
        called = []

        @bot.command(name="Ping")
        async def ping(ctx: Context) -> None:
            called.append(True)

        await bot.process_message(group_message("!ping"))
        await bot.process_message(group_message("!Ping"))
        self.assertEqual(called, [True])

    async def test_duplicate_subcommand_is_rejected(self):
        bot = self.bot()

        @bot.group(name="admin")
        async def admin(ctx: Context) -> None:
            pass

        @admin.command(name="ping")
        async def ping(ctx: Context) -> None:
            pass

        with self.assertRaises(ValueError):
            @admin.command(name="ping")
            async def duplicate(ctx: Context) -> None:
                pass

    async def test_start_is_idempotent_and_close_stops(self):
        account = FakeStartAccount()
        bot = Bot(account, help_command=False)
        await bot.start()
        await bot.start()
        self.assertEqual(len(account.group.calls), 1)
        self.assertEqual(len(account.direct.calls), 1)
        await bot.close()
        self.assertTrue(all(sub.stopped for sub in account.group.subscriptions))
        self.assertTrue(all(sub.stopped for sub in account.direct.subscriptions))

    async def test_prefix_list(self):
        bot = Bot(FakeAccount(), prefix=("!", "?"), help_command=False)
        called = []

        @bot.command(name="ping")
        async def ping(ctx: Context) -> None:
            called.append(True)

        await bot.process_message(group_message("?ping"))
        self.assertEqual(called, [True])

    async def test_callable_prefix_help_property(self):
        bot = Bot(FakeAccount(), prefix=lambda bot, message: "!", help_command=False)
        self.assertEqual(bot.command_prefix, "<prefix>")
        called = []

        @bot.command(name="ping")
        async def ping(ctx: Context) -> None:
            called.append(True)

        await bot.process_message(group_message("!ping"))
        self.assertEqual(called, [True])

    async def test_message_annotation_injection(self):
        bot = self.bot()
        seen = []

        @bot.command(name="raw")
        async def raw(ctx: Context, message: GroupMessage) -> None:
            seen.append(message is ctx.message)

        await bot.process_message(group_message("!raw"))
        self.assertEqual(seen, [True])

    async def test_keyword_only_default_is_passed_as_keyword(self):
        bot = self.bot()
        seen = []

        @bot.command(name="kw")
        async def kw(ctx: Context, *, count: int = 3) -> None:
            seen.append(count)

        await bot.process_message(group_message("!kw"))
        self.assertEqual(seen, [3])

    def test_required_keyword_only_is_rejected(self):
        bot = self.bot()
        with self.assertRaises(TypeError):
            @bot.command(name="badkw")
            async def badkw(ctx: Context, *, count: int) -> None:
                pass


if __name__ == "__main__":
    unittest.main()
