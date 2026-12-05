# Commands

`bgapi_client.commands` is a small command framework for group and private
RongCloud bots. It follows the package's naming rules: IDs are `user_id` and
`group_id`, messages use `send_*`, and network helpers have `async_*` twins
where the underlying operation exposes one.

```python
from bgapi_client import Bot, Context
from bgapi_client.commands import check

bot = Bot(account, prefix="!")

@bot.command(name="ping", aliases=["p"], brief="Check the bot")
async def ping(ctx: Context) -> None:
    await ctx.reply("pong")

@bot.command(name="echo", brief="Echo an integer")
async def echo(ctx: Context, value: int) -> None:
    await ctx.send(str(value))

bot.run()
```

`bot.run()` starts both group and private listeners on the account's shared
RongCloud transport and blocks until interrupted. For an existing event loop,
use `await bot.start()` and `await bot.close()` instead.

## Commands and arguments

A command callback receives one `Context`, followed by positional arguments.
Supported annotations are:

- `str`
- `int`
- `float`
- `bool` (`true`/`false`, `yes`/`no`, `1`/`0`)
- `UserConverter` and `GroupConverter` for numeric IDs
- custom `Converter` subclasses

Text is tokenized with `shlex`, so quoted arguments work; it is not passed to a
shell. Missing or invalid arguments raise the typed command errors and are
delivered to `on_command_error`.

Keyword-only parameters with defaults are supported and passed by name.
Required keyword-only parameters are rejected when the command is registered,
because RongCloud messages do not have a natural `name=value` argument syntax.
`GroupMessage` and `DirectMessage` annotations are injected as the current
message without consuming a positional argument.

```python
@bot.command(name="kick")
async def kick(ctx: Context, user_id: UserConverter, reason: str = "no reason") -> None:
    await ctx.send(f"kick {user_id}: {reason}")
```

## Context

`Context` exposes:

```python
ctx.user_id             # sender user ID, as a string
ctx.author_id           # discord.py-style alias
ctx.group_id            # None in private messages
ctx.conversation_id     # group ID or private peer ID
ctx.is_group
ctx.is_direct
ctx.content
ctx.message_uid
ctx.sent_at
ctx.mentioned_user_ids
ctx.mention_all
```

It also provides:

```python
await ctx.send("text")
await ctx.reply("text", mention_author=True)
await ctx.send_image("https://cdn.example/image.jpg", preview=preview_bytes)
await ctx.send_voice("https://cdn.example/voice.aac", duration=3)
```

`reply()` does not create a native quote; `mention_author=True` adds a visible
`@user_id` and the group mention metadata. Image `preview` is the inline Base64
preview field; raw bytes are encoded automatically.

## Checks and errors

```python
from bgapi_client.commands import check, group_only

def is_allowed(ctx):
    return ctx.author_id == "123"

@bot.command(name="admin", group_only=True)
@check(is_allowed)
async def admin(ctx: Context) -> None:
    ...
```

Use `group_only=True` / `direct_only=True` for conversation checks, or attach
predicates with `@check`. Checks are advisory; the server remains the authority
for group actions.

Register an error handler with the event decorator:

```python
@bot.event
async def on_command_error(ctx, error):
    await ctx.send(str(error))
```

Available events are `on_message`, `on_command`, `on_command_completion`, and
`on_command_error`. If no error handler is registered, the error is logged;
register a handler for user-facing feedback.

## Command groups

```python
@bot.group(name="config")
async def config(ctx: Context) -> None:
    await ctx.send("config commands")

@config.command(name="show")
async def config_show(ctx: Context) -> None:
    await ctx.send("...")
```

`config` invokes the parent callback when no subcommand is given; `config show`
invokes the child.

## Async style

Commands may be sync or async. Sync callbacks run on the bot's event loop, so
keep them short; use `async def` for network work.

The framework is transport-agnostic once the account has a working RongCloud
transport. It does not use Frida, WebViews, `eval`, or a shell.
