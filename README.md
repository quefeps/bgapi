<p align="center">
  <img src="assets/banner.png" alt="BGApi, a Blockman GO, Blockmango, and BMGO API wrapper for Python, with a voxel hill banner" width="100%">
</p>

<div align="center">
  <h1>BGApi</h1>
  <p><strong>An unofficial Blockman GO API wrapper for Python.</strong></p>
  <p>
    <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-2fbf87"></a>
    <a href="https://discord.gg/KWumB8hkBp"><img alt="Discord" src="https://img.shields.io/badge/Discord-join%20us-5865F2?logo=discord&logoColor=white"></a>
  </p>
  <p>
    <a href="#install">Install</a> ·
    <a href="#quick-start">Quick start</a> ·
    <a href="#common-calls">Common calls</a> ·
    <a href="#documentation">Docs</a> ·
    <a href="https://discord.gg/KWumB8hkBp">Discord</a>
  </p>
</div>

BGApi is an unofficial **Blockman GO API wrapper for Python**. It is also
searched as **Blockmango**, **BlockmanGO**, **BMGO**, and **bgapi**; the import
package is `bgapi_client` and the PyPI distribution is `bgapi-client`. It
handles login and request signing, then gives you typed helpers for profiles,
clans, games, leaderboards, social snapshots, and RongCloud group/private chat. Sync
and async variants are included. It is built for scripts, bots, and small
tools that want a predictable Python client instead of copied request code.

> **Beta:** version `0.3.0b1` is an early release. Public API names, command
> syntax, and helper behavior may change before the stable `1.0.0` release.
> The package targets Blockman GO **3.31.1**; the live client was also tested
> against **3.33.1**. This project is not affiliated with Sandbox Network or
> GVERSE.

## Install

The import package is `bgapi_client` and the PyPI distribution is
`bgapi-client`. Both use the qualified name because `bgapi` is already used by
an unrelated PyPI package and Python module.

From a checkout:

```bash
git clone https://github.com/quefeps/bgapi.git
cd bgapi
python -m pip install -e ".[all]"
```

Optional features stay out of the base install:

```bash
python -m pip install -e ".[async]"    # httpx, for async_* methods
python -m pip install -e ".[social]"   # websocket-client, for RongCloud chat
```

When a PyPI release is available, the same extras apply to that distribution:

```bash
python -m pip install bgapi-client
python -m pip install "bgapi-client[all]"
```

## Quick start

BGApi reads the same `BMG_*` variables as the original wrapper. Copy the
example file and fill in the device values from your own app installation:

```bash
cp .env.example .env
python tools/get_device_values.py --waydroid --output-env .env
```

Many of the required values can also be found by inspecting requests from the
app while using your own account. A request-inspection tool such as HttpCanary
can show the relevant headers and device fields, depending on the app version
and your setup. Only capture traffic from devices and accounts you control, and
keep the captured values private.

The default app identity is the global 3.31.1 profile. For the official
Android build, set `BMG_APP_PROFILE=official-3.33.1` and supply the Android
version and device headers from the same install:

```bash
BMG_APP_HEADERS_JSON='{"androidversion":"28"}'
BMG_DEVICE_HEADERS_JSON='{"devicemodel":"<device model>","model":"<device model>"}'
```

See `docs/authentication.md` for the full profile and precedence rules.

Then log in:

```python
from bgapi_client import BmgAccount

account = BmgAccount.from_env()
try:
    if not account.login():
        raise SystemExit(
            f"login failed (code {account.last_login_code}): "
            f"{account.last_login_message or 'no server message'}"
        )

    print(account.uid, account.region)
    print(account.get_own_profile())
finally:
    account.close()
```

`login()` only signs in. It does not fetch friends or groups and does not
start a background thread. That keeps profile and leaderboard scripts cheap.

## Common calls

Using the account from the quick start:

```python
rows = account.ranking.get_game_leaderboard_entries(
    "g1019", period="week", page=0, size=10
)
for row in rows:
    print(row.rank, row.nick_name, row.score, row.display_value)

player = account.user.lookup(123456789)
if player:
    print(player.nick_name, player.clan_name)

# Registration time for any account (raw ms and a UTC datetime)
registration = account.user.get_registration(123456789)
if registration:
    print(registration.registered_at.isoformat())  # 2017-12-25T10:49:58+00:00
    print(registration.register_time_ms)           # 1514198998000

# Or just the datetime
joined = account.user.get_registration_time(123456789)

clan = account.clan.get_info(clan_id=12345)
```

Use `account.request()` for an endpoint that does not have a typed helper:

```python
response = account.request(
    "GET",
    "/game/api/v1/games/g1019/rank",
    params={"type": "all", "pageNo": 0, "pageSize": 10},
)
```

## Social state and chat

Friend and group snapshots are opt-in. Load them when you need them:

```python
account.login()
account.initialize_social(start=True, interval=60)

print(account.social.groups)
print(account.social.friends)
```

For a one-shot snapshot with no polling thread:

```python
account.initialize_social(start=False)
```

Group chat uses RongCloud and needs the social extra:

```python
group = account.group.list_all_groups()[0]
result = account.group.send_text(group.group_id, "Hello group!")
print(result.message_uid)

# Mention specific members, or the whole group.
account.group.send_text(group.group_id, "@Alice hello", mentions=[alice_id])
account.group.send_text(group.group_id, "hello everyone", mention_all=True)

# Images and voice use hosted URLs. The wrapper never fetches them.
account.group.send_image(
    group.group_id,
    "https://cdn.example/photo.jpg",
    preview=thumbnail_jpeg_bytes,
    width=128,
    height=96,
)
account.group.send_voice(
    group.group_id,
    "https://cdn.example/voice.aac",
    duration=3,
)
```

Incoming messages are supported through `account.group.listen(...)`. See
[Social and chat](docs/social.md) for filters, async callbacks, media parsing,
and transport details.

> Security research only: `account.group.send_group_notification(...,
> forged=True)` can publish a forged `RC:GrpNtf` notice that the tested client
> renders for non-admin senders. `account.direct.send_info_notification(...,
> forged=True)` does the same for DM information notices, and
> `account.clan.send_notification(..., forged=True)` does it for clan chat
> notices. None are recommended for normal bots. See
> [RongCloud protocol](docs/rongcloud.md#forged-group-notifications-security-research-only).
> Reported 12/02/27 05:47pm EST; remove all three helpers once patched.

Private messages share the same RongCloud session and use the same social
extra:

```python
result = account.direct.send_text(123456789, "Hello in private!")
account.direct.send_to_friend("Alice", "hi Alice")

def on_private(message):
    print(message.conversation_id, message.sender_id, message.text)

subscription = account.direct.listen(on_private, friends_only=True)

account.direct.send_image(
    123456789,
    "https://cdn.example/photo.jpg",
    preview=thumbnail_jpeg_bytes,
)
account.direct.send_voice(
    123456789,
    "https://cdn.example/voice.aac",
    duration=3,
)
```

Incoming images and voice expose typed, read-only metadata through
`message.media`, `message.image`, and `message.voice`; the wrapper never
downloads a URL or executes message content.

`friends_only=True` follows the live cached friend list; `account.direct`
also exposes `list_friends()`, `friend_ids()`, `is_friend()`, and
`refresh_friends()`. See [Private messages](docs/direct.md).

For command-style bots, `bgapi_client.commands` provides decorators, a typed
`Context`, argument conversion, checks, command groups, and error events:

```python
from bgapi_client import Bot, Context

bot = Bot(account, prefix="!")

@bot.command(name="ping", brief="Check the bot")
async def ping(ctx: Context) -> None:
    await ctx.reply("pong")

bot.run()
```

See [Commands](docs/commands.md).

For cards, leaderboards, shop entries, and announcements, the optional text
layer renders the same document for both platforms:

```python
from bgapi_client.text import Card, KeyValue, Section, Table

card = Card(
    title="Player",
    sections=[
        Section(KeyValue("Level", 42), KeyValue("Clan", "Nova")),
        Section("Stats", Table(["Rank", "Score"], [[1, "9,420"]])),
    ],
)

game_text = card.render("rongcloud", width=32)
discord_embed = card.render("discord", mode="embed")
```

See [Text layouts](docs/text.md).

## Async

Install the async extra and use the `async_*` methods:

```python
import asyncio
from bgapi_client import BmgAccount


async def main():
    account = BmgAccount.from_env()
    try:
        if not await account.async_login():
            raise SystemExit("login failed")

        rows = await account.ranking.async_get_game_leaderboard_entries(
            "g1019", period="all", page=0, size=5
        )
        print(len(rows))
    finally:
        await account.async_close()


asyncio.run(main())
```

## Modules

Typed modules cover the wrapped parts of the Blockman GO API.

| Module | What it covers |
| --- | --- |
| `account.user` | Profiles, display name, avatar URL, settings, VIP |
| `account.friends` | Friends, add/remove, requests, aliases, blocklist |
| `account.clan` | Clans, members, applications, donations |
| `account.ranking` | Global, game, gold, diamond, and clan leaderboards |
| `account.game` | Catalogue, details, auth, rooms, revisions |
| `account.group` | Group discovery, roles/permissions, membership, sending, listening |
| `account.direct` | Private messages and friend-aware direct listeners |
| `account.social` | Cached friend and group snapshots with diffs |
| `account.mailbox` | Mail and CD-key redemption |
| `account.shop` | Shop data |
| `account.backpack` | Backpack and mining balances |
| `account.pay` | Payment and Xsolla data |
| `account.activity` | Home page, events, ads, red packets |
| `account.remote_config` | Remote configuration resources |
| `account.extended` | Additional 3.31.x endpoints |

The full method index is in [API reference](docs/api-reference.md).

## Documentation

| Guide | Use it for |
| --- | --- |
| [Authentication](docs/authentication.md) | Device values, signing, tokens, sessions |
| [Local setup](docs/local-setup.md) | Local-only `.env`, Waydroid values, `AGENTS.md`, sessions |
| [API overview](docs/api-overview.md) | Module map, raw requests, errors |
| [API reference](docs/api-reference.md) | Generated method and endpoint index |
| [Leaderboards](docs/leaderboards.md) | Periods, pagination, score handling |
| [Social and chat](docs/social.md) | Snapshots, polling, RongCloud transport |
| [Private messages](docs/direct.md) | Sending/receiving DMs, friend-list filters |
| [Commands](docs/commands.md) | Decorators, context, checks, groups, errors |
| [API style](docs/api-style.md) | Naming, verbs, return values, research helpers |
| [Text layouts](docs/text.md) | Cards, tables, wrapping, RongCloud and Discord renderers |
| [RongCloud protocol](docs/rongcloud.md) | Objects, safety policy, payload notes |
| [Changelog](CHANGELOG.md) | Release history and beta notes |
| [Game IDs](docs/games.md) | Known IDs and lookup tips |

## Safety

- Keep `.env`, `.sessions.json`, tokens, and device values private.
- The repository ignores local config, session files, and the `local/` worktree.
- `python tools/check_pii.py` checks the current commit identity and scans
  tracked text for personal data before you push.
- Use `account.close()` or a context manager so sessions are released.
- Only call mutating methods such as `buy`, `claim`, `send_text`, `join`, or
  `delete_*` when you understand their effect on a live account.

## Community

Questions, update posts, and examples: [Discord](https://discord.gg/KWumB8hkBp).
For bugs and feature requests, open an issue on GitHub.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) for the tone, personal-data, and review
rules. Run the checks before opening a pull request:

```bash
python -m unittest discover -s tests -v
ruff check .
python tools/check_pii.py
```

`make check` runs the same commands if `make` is installed.

## Search terms

Blockman GO API wrapper · Blockmango API · BlockmanGO API · BMGO API · bgapi ·
bgapi-client · Blockman GO Python SDK · Blockman GO bot · Blockman GO
leaderboards · RongCloud group and private chat.

## License

MIT. See [LICENSE](LICENSE).
