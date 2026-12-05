"""Small command framework for Blockman GO group and private bots.

The public surface follows the same conventions as the rest of the package:
``user_id``, ``group_id``, explicit ``send_*`` methods, and sync/async twins.
It intentionally has no dependency on Discord or on a WebSocket library beyond
the RongCloud transport already used by :class:`~bgapi_client.BmgAccount`.

Example::

    bot = Bot(account, prefix="!")

    @bot.command(name="ping", brief="Check the bot")
    async def ping(ctx: Context) -> None:
        await ctx.reply("pong")

    bot.run()

Commands are ordinary functions. A command receives one :class:`Context`,
followed by parsed positional arguments. ``str``, ``int``, ``float``, ``bool``
and :class:`Converter` annotations are supported. Invalid arguments are
reported through ``on_command_error``; they never fall back to ``eval`` or a
shell.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import shlex
import types
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Union, get_args, get_origin, get_type_hints

from .models import DirectMessage, GroupMessage

if TYPE_CHECKING:
    from .account import BmgAccount

Check = Callable[["Context"], bool | Awaitable[bool]]
_LOGGER = logging.getLogger(__name__)


class CommandError(Exception):
    """Base class for command parsing and execution errors."""


class CommandNotFound(CommandError):
    def __init__(self, name: str):
        self.name = name
        super().__init__(f"command not found: {name}")


class CheckFailure(CommandError):
    """A command check returned false or raised."""


class NoGroupMessage(CheckFailure):
    def __init__(self) -> None:
        super().__init__("this command can only be used in a group")


class NoDirectMessage(CheckFailure):
    def __init__(self) -> None:
        super().__init__("this command can only be used in a private message")


class MissingRequiredArgument(CommandError):
    def __init__(self, parameter: str):
        self.parameter = parameter
        super().__init__(f"missing required argument: {parameter}")


class TooManyArguments(CommandError):
    def __init__(self) -> None:
        super().__init__("too many arguments")


class BadArgument(CommandError):
    def __init__(self, parameter: str, value: str, reason: str | None = None):
        self.parameter = parameter
        self.value = value
        message = f"invalid value for {parameter}: {value!r}"
        if reason:
            message += f" ({reason})"
        super().__init__(message)


class CommandInvokeError(CommandError):
    """Wrap an exception raised by a command callback."""

    def __init__(self, original: BaseException):
        self.original = original
        super().__init__(f"{type(original).__name__}: {original}")


class Converter:
    """Base class for a custom argument converter."""

    async def convert(self, ctx: "Context", argument: str) -> Any:
        raise NotImplementedError


class UserConverter(Converter):
    """Convert a numeric user argument to ``int`` without network access."""

    async def convert(self, ctx: "Context", argument: str) -> int:
        text = argument.strip()
        if not text.isdigit():
            raise BadArgument("user_id", argument, "expected a numeric user ID")
        return int(text)


class GroupConverter(Converter):
    """Convert a numeric group argument to ``int`` without network access."""

    async def convert(self, ctx: "Context", argument: str) -> int:
        text = argument.strip()
        if not text.isdigit():
            raise BadArgument("group_id", argument, "expected a numeric group ID")
        return int(text)


def check(predicate: Check) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Attach a predicate to a command callback."""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        checks = list(getattr(func, "__command_checks__", ()))
        checks.append(predicate)
        setattr(func, "__command_checks__", tuple(checks))
        return func

    return decorator


def group_only() -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Restrict a command to group conversations."""

    async def predicate(ctx: "Context") -> bool:
        return ctx.is_group

    return check(predicate)


def has_group_role(*roles: Any) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Require one of the supplied group roles.

    Roles may be ``GroupRole`` values, their integer values, or names such as
    ``"owner"`` and ``"manager"``. The server remains authoritative; this is a
    convenient pre-check and may make a group-info request.
    """

    wanted = {
        str(getattr(role, "name", role)).lower()
        for role in roles
    }
    wanted_values = {str(getattr(role, "value", role)) for role in roles}

    async def predicate(ctx: "Context") -> bool:
        if not ctx.is_group:
            return False
        try:
            role = await asyncio.to_thread(
                ctx.bot.account.group.my_role,
                int(ctx.group_id or 0),
            )
        except Exception:
            return False
        return (
            str(getattr(role, "name", role)).lower() in wanted
            or str(getattr(role, "value", role)) in wanted_values
        )

    return check(predicate)


def direct_only() -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Restrict a command to private conversations."""

    async def predicate(ctx: "Context") -> bool:
        return ctx.is_direct

    return check(predicate)


class Context:
    """The command invocation context."""

    __slots__ = ("bot", "message", "prefix", "command", "invoked_with", "args", "kwargs")

    def __init__(
        self,
        bot: "Bot",
        message: "GroupMessage | DirectMessage",
        *,
        prefix: str = "",
        command: "Command | CommandGroup | None" = None,
        invoked_with: str | None = None,
        args: Sequence[str] = (),
        kwargs: Mapping[str, Any] | None = None,
    ) -> None:
        self.bot = bot
        self.message = message
        self.prefix = prefix
        self.command = command
        self.invoked_with = invoked_with
        self.args = list(args)
        self.kwargs = dict(kwargs or {})

    @property
    def author_id(self) -> str:
        """The sender's user ID, named like ``discord.py``'s ``author.id``."""
        return str(self.message.sender_id)

    @property
    def user_id(self) -> str:
        """Style-guide alias for :attr:`author_id`."""
        return self.author_id

    @property
    def group_id(self) -> str | None:
        return getattr(self.message, "group_id", None)

    @property
    def conversation_id(self) -> str:
        return self.group_id or str(getattr(self.message, "conversation_id", ""))

    @property
    def is_group(self) -> bool:
        return self.group_id is not None

    @property
    def is_direct(self) -> bool:
        return not self.is_group

    @property
    def content(self) -> str:
        return self.message.text or ""

    @property
    def text(self) -> str:
        """Style-guide alias for :attr:`content`."""
        return self.content

    @property
    def message_uid(self) -> str | None:
        return self.message.message_uid

    @property
    def sent_at(self) -> int | None:
        return self.message.sent_at

    @property
    def mentioned_user_ids(self) -> tuple[str, ...]:
        return tuple(getattr(self.message, "mentioned_user_ids", ()))

    @property
    def mentions(self) -> tuple[str, ...]:
        """Compatibility alias for :attr:`mentioned_user_ids`."""
        return self.mentioned_user_ids

    @property
    def mention_all(self) -> bool:
        return bool(getattr(self.message, "mention_all", False))

    async def send(
        self,
        content: str,
        *,
        mentions: Iterable[int | str] | None = None,
        mention_all: bool = False,
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> Any:
        """Send a text message to the current conversation.

        Group-only mention options are rejected for private conversations
        rather than being silently dropped.
        """

        if self.is_group:
            return await self.bot.account.group.async_send_text(
                self.group_id or "",
                content,
                mentions=mentions,
                mention_all=mention_all,
                ext_content=ext_content,
                timeout=timeout,
            )
        if mentions is not None or mention_all:
            raise ValueError("mentions are only supported in group conversations")
        return await self.bot.account.direct.async_send_text(
            self.conversation_id,
            content,
            ext_content=ext_content,
            timeout=timeout,
        )

    async def reply(
        self,
        content: str,
        *,
        mention_author: bool = False,
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> Any:
        """Send a reply; RongCloud has no native quote for this helper.

        ``mention_author=True`` adds a visible ``@user_id`` and the group
        mention metadata. It is ignored for private conversations.
        """

        if mention_author and self.is_group:
            return await self.bot.account.group.async_send_text(
                self.group_id or "",
                f"@{self.author_id} {content}",
                mentions=[self.author_id],
                ext_content=ext_content,
                timeout=timeout,
            )
        return await self.send(content, ext_content=ext_content, timeout=timeout)

    async def send_image(
        self,
        image_url: str,
        *,
        preview: bytes | bytearray | str | None = None,
        thumbnail: bytes | bytearray | str | None = None,
        width: int | None = None,
        height: int | None = None,
        is_full: bool = False,
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> Any:
        if self.is_group:
            return await self.bot.account.group.async_send_image(
                self.group_id or "",
                image_url,
                preview=preview,
                thumbnail=thumbnail,
                width=width,
                height=height,
                is_full=is_full,
                ext_content=ext_content,
                timeout=timeout,
            )
        return await self.bot.account.direct.async_send_image(
            self.conversation_id,
            image_url,
            preview=preview,
            thumbnail=thumbnail,
            width=width,
            height=height,
            is_full=is_full,
            ext_content=ext_content,
            timeout=timeout,
        )

    async def send_voice(
        self,
        voice_url: str,
        *,
        duration: int,
        codec: str = "aac",
        ext_content: Mapping[str, str] | None = None,
        timeout: float = 10.0,
    ) -> Any:
        if self.is_group:
            return await self.bot.account.group.async_send_voice(
                self.group_id or "",
                voice_url,
                duration=duration,
                codec=codec,
                ext_content=ext_content,
                timeout=timeout,
            )
        return await self.bot.account.direct.async_send_voice(
            self.conversation_id,
            voice_url,
            duration=duration,
            codec=codec,
            ext_content=ext_content,
            timeout=timeout,
        )

    async def reply_image(self, image_url: str, **kwargs: Any) -> Any:
        """Alias for :meth:`send_image`; there is no native quote image."""
        return await self.send_image(image_url, **kwargs)

    async def reply_voice(self, voice_url: str, **kwargs: Any) -> Any:
        """Alias for :meth:`send_voice`; there is no native quote voice."""
        return await self.send_voice(voice_url, **kwargs)


class Command:
    """One message command."""

    __slots__ = (
        "bot", "name", "callback", "aliases", "brief", "help", "usage",
        "enabled", "hidden", "checks", "group_only", "direct_only", "parent",
        "signature", "parameters", "required_parameters", "injected_parameters",
    )

    def __init__(
        self,
        callback: Callable[..., Any] | None,
        *,
        name: str | None = None,
        aliases: Iterable[str] = (),
        brief: str | None = None,
        help: str | None = None,
        usage: str | None = None,
        enabled: bool = True,
        hidden: bool = False,
        checks: Iterable[Check] = (),
        group_only: bool = False,
        direct_only: bool = False,
        parent: "CommandGroup | None" = None,
        bot: "Bot | None" = None,
    ) -> None:
        if callback is None:
            raise TypeError("a command requires a callback")
        self.bot = bot
        self.name = (name or callback.__name__).strip()
        if not self.name:
            raise ValueError("command name must not be empty")
        self.callback = callback
        self.aliases = tuple(str(alias) for alias in aliases if str(alias))
        self.brief = brief
        self.help = help or inspect.getdoc(callback)
        self.enabled = bool(enabled)
        self.hidden = bool(hidden)
        inherited = tuple(getattr(callback, "__command_checks__", ()))
        self.checks = tuple(checks) + inherited
        self.group_only = bool(group_only)
        self.direct_only = bool(direct_only)
        if self.group_only and self.direct_only:
            raise ValueError("a command cannot be group_only and direct_only")
        self.parent = parent
        self.signature = inspect.signature(callback)
        parameters = list(self.signature.parameters.values())[1:]
        self.parameters = tuple(parameters)
        try:
            hints = get_type_hints(callback)
        except Exception:
            hints = {}
        self.injected_parameters = {
            parameter.name
            for parameter in parameters
            if hints.get(parameter.name, parameter.annotation) in (GroupMessage, DirectMessage)
        }
        for parameter in parameters:
            if parameter.kind == parameter.VAR_KEYWORD:
                raise TypeError("command **kwargs parameters are not supported")
            if (
                parameter.kind == parameter.KEYWORD_ONLY
                and parameter.default is parameter.empty
                and parameter.name not in self.injected_parameters
            ):
                raise TypeError("keyword-only command arguments must have defaults")
        self.required_parameters = tuple(
            p for p in parameters
            if p.name not in self.injected_parameters
            and p.default is inspect.Parameter.empty
            and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
        )
        self.usage = usage or self._default_usage()

    def _default_usage(self) -> str:
        parts = []
        for parameter in self.required_parameters:
            parts.append(f"<{parameter.name}>")
        for parameter in self.parameters:
            if (
                parameter not in self.required_parameters
                and parameter.name not in self.injected_parameters
                and parameter.kind != parameter.VAR_POSITIONAL
            ):
                parts.append(f"[{parameter.name}]")
        return " ".join(parts)

    @property
    def qualified_name(self) -> str:
        names = [self.name]
        parent = self.parent
        while parent is not None:
            names.append(parent.name)
            parent = parent.parent
        return " ".join(reversed(names))

    async def _run_checks(self, ctx: Context) -> None:
        if self.group_only and not ctx.is_group:
            raise NoGroupMessage()
        if self.direct_only and not ctx.is_direct:
            raise NoDirectMessage()
        for predicate in self.checks:
            try:
                result = predicate(ctx)
                if inspect.isawaitable(result):
                    result = await result
            except CheckFailure:
                raise
            except Exception as exc:
                raise CheckFailure(str(exc)) from exc
            if not result:
                raise CheckFailure("a command check failed")

    async def _convert_arguments(
        self,
        ctx: Context,
        raw_args: Sequence[str],
    ) -> tuple[list[Any], dict[str, Any]]:
        arguments = list(raw_args)
        if len(arguments) < len(self.required_parameters):
            missing = self.required_parameters[len(arguments)]
            raise MissingRequiredArgument(missing.name)
        positional_parameters = [
            p for p in self.parameters
            if p.name not in self.injected_parameters
            and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL)
        ]
        if len(arguments) > len(positional_parameters) and not any(
            p.kind == p.VAR_POSITIONAL for p in self.parameters
        ):
            raise TooManyArguments()
        converted: list[Any] = []
        keywords: dict[str, Any] = {}
        index = 0
        for parameter in self.parameters:
            if parameter.name in self.injected_parameters:
                converted.append(ctx.message)
                continue
            if parameter.kind == parameter.VAR_POSITIONAL:
                converted.extend(arguments[index:])
                index = len(arguments)
                continue
            if parameter.kind == parameter.KEYWORD_ONLY:
                keywords[parameter.name] = parameter.default
                continue
            if index < len(arguments):
                raw = arguments[index]
                index += 1
            elif parameter.default is not parameter.empty:
                converted.append(parameter.default)
                continue
            else:
                raise MissingRequiredArgument(parameter.name)
            converted.append(await _convert_value(ctx, parameter, raw))
        if index < len(arguments):
            raise TooManyArguments()
        return converted, keywords

    async def invoke(self, ctx: Context, args: Sequence[str]) -> Any:
        if not self.enabled:
            raise CommandError(f"command {self.name} is disabled")
        await self._run_checks(ctx)
        converted, keywords = await self._convert_arguments(ctx, args)
        try:
            result = self.callback(ctx, *converted, **keywords)
            if inspect.isawaitable(result):
                result = await result
            return result
        except CommandError:
            raise
        except Exception as exc:
            raise CommandInvokeError(exc) from exc


class CommandGroup(Command):
    """A command with named subcommands."""

    __slots__ = ("commands",)

    def __init__(
        self,
        callback: Callable[..., Any] | None = None,
        *,
        name: str | None = None,
        aliases: Iterable[str] = (),
        brief: str | None = None,
        help: str | None = None,
        usage: str | None = None,
        enabled: bool = True,
        hidden: bool = False,
        checks: Iterable[Check] = (),
        group_only: bool = False,
        direct_only: bool = False,
        parent: "CommandGroup | None" = None,
        bot: "Bot | None" = None,
    ) -> None:
        if callback is None:
            callback = _empty_group_callback
        super().__init__(
            callback,
            name=name or callback.__name__,
            aliases=aliases,
            brief=brief,
            help=help,
            usage=usage,
            enabled=enabled,
            hidden=hidden,
            checks=checks,
            group_only=group_only,
            direct_only=direct_only,
            parent=parent,
            bot=bot,
        )
        self.commands: dict[str, Command] = {}

    def add_command(self, command: Command) -> Command:
        for name in (command.name, *command.aliases):
            existing = self.get_command(name)
            if existing is not None and existing is not command:
                raise ValueError(f"duplicate subcommand name or alias: {name}")
        command.parent = self
        command.bot = self.bot
        self.commands[command.name.casefold()] = command
        return command

    def get_command(self, name: str) -> Command | None:
        target = name.casefold() if (self.bot is None or self.bot.case_insensitive) else name
        for command in self.commands.values():
            candidates = (command.name, *command.aliases)
            for candidate in candidates:
                value = candidate.casefold() if (self.bot is None or self.bot.case_insensitive) else candidate
                if value == target:
                    return command
        return None

    def command(
        self,
        name: str | None = None,
        *,
        cls: type[Command] = Command,
        **kwargs: Any,
    ) -> Callable[[Callable[..., Any]], Command]:
        def decorator(func: Callable[..., Any]) -> Command:
            command = cls(func, name=name or func.__name__, bot=self.bot, **kwargs)
            return self.add_command(command)

        return decorator

    def group(
        self,
        name: str | None = None,
        *,
        cls: type[CommandGroup] | None = None,
        **kwargs: Any,
    ) -> Callable[[Callable[..., Any] | None], CommandGroup]:
        if cls is None:
            cls = CommandGroup

        def decorator(func: Callable[..., Any] | None = None) -> CommandGroup:
            group = cls(func, name=name or (func.__name__ if func else "group"), bot=self.bot, **kwargs)
            return self.add_command(group)  # type: ignore[return-value]

        return decorator

    async def invoke(self, ctx: Context, args: Sequence[str]) -> Any:
        if not args:
            if self.callback is not _empty_group_callback:
                return await super().invoke(ctx, args)
            if self.bot and self.bot.help_command:
                return await self.bot.help_command.send_help(ctx, self)
            return None
        await self._run_checks(ctx)
        subcommand = self.get_command(args[0])
        if subcommand is None:
            raise CommandNotFound(f"{self.qualified_name} {args[0]}")
        ctx.command = subcommand
        ctx.invoked_with = args[0]
        return await subcommand.invoke(ctx, args[1:])


async def _empty_group_callback(ctx: Context) -> None:
    return None


async def _convert_value(ctx: Context, parameter: inspect.Parameter, raw: str) -> Any:
    annotation = parameter.annotation
    if annotation is inspect.Parameter.empty:
        return raw
    # ``get_type_hints`` needs a callable/class, not a parameter annotation.
    # The annotations from ``from __future__`` are normally strings; resolve
    # them against the callback's module through the command when available.
    if isinstance(annotation, str):
        callback = ctx.command.callback if ctx.command else None
        if callback is not None:
            try:
                hints = get_type_hints(callback)
                annotation = hints.get(parameter.name, annotation)
            except Exception:
                pass
    origin = get_origin(annotation)
    if origin in (Union, types.UnionType):
        options = [item for item in get_args(annotation) if item is not type(None)]
        if raw.strip().lower() in ("none", "null"):
            return None
        if options:
            annotation = options[0]
    if annotation in (inspect.Parameter.empty, str, Any):
        return raw
    if annotation is int:
        try:
            return int(raw)
        except ValueError as exc:
            raise BadArgument(parameter.name, raw, "expected an integer") from exc
    if annotation is float:
        try:
            return float(raw)
        except ValueError as exc:
            raise BadArgument(parameter.name, raw, "expected a number") from exc
    if annotation is bool:
        lowered = raw.strip().lower()
        if lowered in ("1", "true", "yes", "on"):
            return True
        if lowered in ("0", "false", "no", "off"):
            return False
        raise BadArgument(parameter.name, raw, "expected true or false")
    if annotation in (GroupMessage, DirectMessage):
        return ctx.message
    if isinstance(annotation, type) and issubclass(annotation, Converter):
        converter = annotation()
        try:
            return await converter.convert(ctx, raw)
        except CommandError:
            raise
        except Exception as exc:
            raise BadArgument(parameter.name, raw, str(exc)) from exc
    if isinstance(annotation, Converter):
        return await annotation.convert(ctx, raw)
    if callable(annotation):
        try:
            return annotation(raw)
        except Exception as exc:
            raise BadArgument(parameter.name, raw, str(exc)) from exc
    return raw


class HelpCommand(Command):
    """The default ``help`` command."""

    def __init__(self, bot: "Bot") -> None:
        super().__init__(self._help, name="help", brief="Show commands", bot=bot, usage="[command]")
        self.bot = bot

    async def _help(self, ctx: Context, command: str | None = None) -> None:
        await self.send_help(ctx, command)

    async def invoke(self, ctx: Context, args: Sequence[str]) -> Any:
        target = None
        if args:
            target = self.bot.get_command(args[0])
        return await self.send_help(ctx, target)

    async def send_help(self, ctx: Context, target: Command | CommandGroup | str | None = None) -> None:
        if isinstance(target, str):
            target = self.bot.get_command(target) if self.bot else None
        if target is None:
            visible = [
                c for c in self.bot.walk_commands()
                if not c.hidden and c.parent is None
            ]
            lines = ["Commands:"]
            for command in visible:
                brief = command.brief or ""
                lines.append(f"  {command.name} - {brief}" if brief else f"  {command.name}")
            await ctx.send("\n".join(lines))
            return
        lines = [target.qualified_name]
        if target.brief:
            lines.append(target.brief)
        if target.help:
            lines.append(target.help)
        if target.usage:
            lines.append(f"Usage: {ctx.bot.command_prefix}{target.qualified_name} {target.usage}".rstrip())
        if isinstance(target, CommandGroup) and target.commands:
            lines.append("Subcommands:")
            for command in target.commands.values():
                if not command.hidden:
                    lines.append(f"  {command.name}")
        await ctx.send("\n".join(lines))


class Bot:
    """A small command runner for group and private RongCloud messages."""

    __slots__ = (
        "account", "prefix", "case_insensitive", "ignore_self", "commands",
        "help_command", "_events", "_loop", "_subscriptions", "_closed",
    )

    def __init__(
        self,
        account: "BmgAccount",
        *,
        prefix: str | Sequence[str] | Callable[..., str] = "!",
        case_insensitive: bool = True,
        ignore_self: bool = True,
        help_command: bool = True,
    ) -> None:
        self.account = account
        self.prefix = prefix
        self.case_insensitive = bool(case_insensitive)
        self.ignore_self = bool(ignore_self)
        self.commands: dict[str, Command] = {}
        self.help_command: HelpCommand | None = None
        self._events: dict[str, list[Callable[..., Any]]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._subscriptions: list[Any] = []
        self._closed = False
        if help_command:
            self.help_command = HelpCommand(self)
            self.add_command(self.help_command)

    @property
    def command_prefix(self) -> str:
        if isinstance(self.prefix, str):
            return self.prefix
        if callable(self.prefix):
            return "<prefix>"
        return str(next(iter(self.prefix), ""))

    def command(
        self,
        name: str | None = None,
        *,
        aliases: Iterable[str] = (),
        brief: str | None = None,
        help: str | None = None,
        usage: str | None = None,
        enabled: bool = True,
        hidden: bool = False,
        checks: Iterable[Check] = (),
        group_only: bool = False,
        direct_only: bool = False,
    ) -> Callable[[Callable[..., Any]], Command]:
        def decorator(func: Callable[..., Any]) -> Command:
            command = Command(
                func,
                name=name or func.__name__,
                aliases=aliases,
                brief=brief,
                help=help,
                usage=usage,
                enabled=enabled,
                hidden=hidden,
                checks=checks,
                group_only=group_only,
                direct_only=direct_only,
                bot=self,
            )
            return self.add_command(command)

        return decorator

    def group(
        self,
        name: str | None = None,
        *,
        aliases: Iterable[str] = (),
        brief: str | None = None,
        help: str | None = None,
        usage: str | None = None,
        enabled: bool = True,
        hidden: bool = False,
        checks: Iterable[Check] = (),
        group_only: bool = False,
        direct_only: bool = False,
    ) -> Callable[[Callable[..., Any] | None], CommandGroup]:
        def decorator(func: Callable[..., Any] | None = None) -> CommandGroup:
            command_group = CommandGroup(
                func,
                name=name or (func.__name__ if func else "group"),
                aliases=aliases,
                brief=brief,
                help=help,
                usage=usage,
                enabled=enabled,
                hidden=hidden,
                checks=checks,
                group_only=group_only,
                direct_only=direct_only,
                bot=self,
            )
            return self.add_command(command_group)  # type: ignore[return-value]

        return decorator

    def add_command(self, command: Command) -> Command:
        names = (command.name, *command.aliases)
        for name in names:
            key = name.casefold() if self.case_insensitive else name
            existing = self.get_command(name)
            if existing is not None and existing is not command:
                raise ValueError(f"duplicate command name or alias: {name}")
        self.commands[command.name.casefold() if self.case_insensitive else command.name] = command
        return command

    def remove_command(self, name: str) -> Command | None:
        command = self.get_command(name)
        if command is None:
            return None
        key = command.name.casefold() if self.case_insensitive else command.name
        return self.commands.pop(key, None)

    def get_command(self, name: str) -> Command | None:
        target = name.casefold() if self.case_insensitive else name
        for command in self.commands.values():
            candidates = (command.name, *command.aliases)
            for candidate in candidates:
                value = candidate.casefold() if self.case_insensitive else candidate
                if value == target:
                    return command
        return None

    def walk_commands(self) -> Iterable[Command]:
        def walk(command: Command) -> Iterable[Command]:
            yield command
            if isinstance(command, CommandGroup):
                for child in tuple(command.commands.values()):
                    yield from walk(child)

        for command in tuple(self.commands.values()):
            yield from walk(command)

    async def dispatch(self, event_name: str, *args: Any, **kwargs: Any) -> None:
        """Dispatch a named event to handlers registered with :meth:`event`."""
        await self._dispatch(event_name, *args, **kwargs)

    def event(self, func: Callable[..., Any]) -> Callable[..., Any]:
        self._events.setdefault(func.__name__, []).append(func)
        return func

    async def _dispatch(self, event_name: str, *args: Any, **kwargs: Any) -> None:
        for handler in self._events.get(event_name, ()):  # exact event names
            result = handler(*args, **kwargs)
            if inspect.isawaitable(result):
                await result

    async def _report_command_error(self, ctx: Context, error: CommandError) -> None:
        handlers = self._events.get("on_command_error", ())
        if handlers:
            await self._dispatch("on_command_error", ctx, error)
            return
        _LOGGER.warning("command %s failed: %s", ctx.invoked_with or "", error)

    async def process_message(self, message: "GroupMessage | DirectMessage") -> Context | None:
        if self.ignore_self and message.is_self:
            return None
        await self._dispatch("on_message", message)
        text = message.text or ""
        if not text:
            return None
        prefix = self._prefix_for(message, text)
        if prefix is None:
            return None
        body = text[len(prefix):].lstrip()
        if not body:
            return None
        try:
            lexer = shlex.shlex(body, posix=True)
            lexer.whitespace_split = True
            lexer.commenters = ""
            parts = list(lexer)
        except ValueError as exc:
            ctx = Context(self, message, prefix=prefix)
            await self._report_command_error(ctx, BadArgument("command", body, str(exc)))
            return ctx
        if not parts:
            return None
        invoked = parts[0]
        ctx = Context(self, message, prefix=prefix, invoked_with=invoked, args=parts[1:])
        command = self.get_command(invoked)
        if command is None:
            error = CommandNotFound(invoked)
            await self._report_command_error(ctx, error)
            return ctx
        ctx.command = command
        await self._dispatch("on_command", ctx)
        try:
            await command.invoke(ctx, parts[1:])
        except CommandError as exc:
            await self._report_command_error(ctx, exc)
        except Exception as exc:
            await self._report_command_error(ctx, CommandInvokeError(exc))
        else:
            await self._dispatch("on_command_completion", ctx)
        return ctx

    def _prefix_for(self, message: "GroupMessage | DirectMessage", text: str) -> str | None:
        prefix = self.prefix
        if callable(prefix):
            prefix = prefix(self, message)
        if isinstance(prefix, str):
            values = (prefix,)
        else:
            values = tuple(prefix)
        for value in sorted((str(v) for v in values if v), key=len, reverse=True):
            if text.startswith(value):
                return value
        return None

    async def start(self) -> "Bot":
        if self._subscriptions and not self._closed:
            return self
        self._loop = asyncio.get_running_loop()
        self._closed = False
        self._subscriptions.append(self.account.group.listen(self._on_message))
        self._subscriptions.append(self.account.direct.listen(self._on_message))
        return self

    def _on_message(self, message: "GroupMessage | DirectMessage") -> None:
        loop = self._loop
        if loop is not None and loop.is_running():
            future = asyncio.run_coroutine_threadsafe(
                self.process_message(message),
                loop,
            )
            future.add_done_callback(_consume_future_exception)
        else:
            asyncio.run(self.process_message(message))

    async def close(self) -> None:
        self._closed = True
        for subscription in self._subscriptions:
            try:
                subscription.stop()
            except Exception:
                pass
        self._subscriptions.clear()

    def run(self) -> None:
        """Start listening and block until interrupted."""

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self.start())
            loop.run_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if not loop.is_closed():
                loop.run_until_complete(self.close())
                loop.close()


def _consume_future_exception(future: Any) -> None:
    try:
        future.result()
    except Exception:
        pass


# ``discord.py``-style short aliases for callers that prefer them.
Group = CommandGroup
NoPrivateMessage = NoGroupMessage
