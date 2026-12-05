# Social state and group chat

BGApi keeps the HTTP social data and the RongCloud chat transport separate.

- **Blockman GO HTTP API**: friend lists, group metadata, membership, and
  requests.
- **RongCloud**: the WebSocket transport used to send and receive group and
  private messages.

Social snapshots are opt-in. A plain `login()` only authenticates. Group chat
needs the `social` extra because it uses `websocket-client`:

```bash
python -m pip install -e ".[social]"
```

## Load a snapshot

```python
from bgapi_client import BmgAccount

account = BmgAccount.from_env()
if not account.login():
    raise SystemExit("login failed")

account.initialize_social(start=True, interval=60)

print(account.social.groups)
print(account.social.friends)
```

`initialize_social()` fetches up to 500 friends and every group the account
belongs to. With `start=True`, it also starts one daemon polling thread for
that account. The default interval is 60 seconds.

If you want login and social setup in one call:

```python
account.initialize(load_social=True, start_sync=True)
```

`initialize()` defaults to `load_social=False` and `start_sync=False`.

## One-shot refresh

Use `start=False` when you only need the current snapshot:

```python
account.initialize_social(start=False)
```

You can refresh again at any time:

```python
update = account.social.refresh()
print(update.group_ids_added, update.friend_ids_added)
```

`account.social` is created on first access and starts empty. The `loaded`
property tells you whether a snapshot exists.

## Change callbacks

```python
def on_change(update):
    print("groups added", update.group_ids_added)
    print("groups removed", update.group_ids_removed)
    print("friends added", update.friend_ids_added)
    print("friends removed", update.friend_ids_removed)

subscription = account.social.on_change(on_change)
...
subscription.unsubscribe()
account.close()
```

`wait_for_update()` blocks until the next real change, which is useful in small
scripts:

```python
update = account.social.wait_for_update(timeout=30)
if update is not None:
    print(update.groups_added, update.groups_removed)
```

## Search the snapshot

These helpers hydrate the snapshot on first use:

```python
group = account.social.get_group(123456)
friend = account.social.get_friend(654321)
groups = account.social.find_groups("clan")
friends = account.social.find_friends("alex")
```

They use the cached snapshot and do not make one request per result.

## Stop polling

```python
account.social.stop()
account.close()
```

`account.close()` also stops the poller. For a cached session, restore it and
then call `initialize_social()` once:

```python
if account.restore_session(saved_session):
    account.initialize_social(start=True, interval=60)
```

## Async

Install the async extra and use the `async_*` methods:

```python
account = BmgAccount.from_env()
if not await account.async_initialize(load_social=True, start_sync=True):
    raise SystemExit("login failed")

await account.social.async_refresh()
await account.social.async_start(interval=60)
...
await account.social.async_stop()
await account.async_close()
```

## Multiple accounts

`BmgClient.login_all()` keeps social state off by default. Opt in when every
account needs the snapshot:

```python
client = BmgClient([
    {"username": "account-a", "password": "..."},
    {"username": "account-b", "password": "..."},
])
client.login_all(load_social=True, start_sync=True, sync_interval=60)

for account in client.accounts:
    print(account.username, len(account.social.friends))

client.stop_social_sync()
client.close_all()
```

If the accounts are already logged in, start the snapshot later:

```python
client.login_all()
client.start_social_sync(interval=60)   # idempotent
```

The async equivalents are `async_start_social_sync()` and
`async_stop_social_sync()`.

## Send a group message

A group lookup is enough. Social state is not required:

```python
group = account.group.list_all_groups()[0]
result = account.group.send_text(group.group_id, "Hello group!")
print(result.message_uid)
```

`send_text()` validates the group ID, rejects empty text, and enforces the
10 KiB limit. It accepts both integer IDs and numeric strings, so
`message.group_id` from an incoming `GroupMessage` can be passed directly.
`ext_content` is sent as RongCloud's `extra` field. Failures raise
`RongCloudTransportError` with the group ID and, when available, a status code.

For an @ mention, keep the visible `@Name` text in the message and add the
matching user IDs:

```python
account.group.send_text(
    group_id,
    "@Alice please check the board",
    mentions=[alice_id],
)
account.group.send_text(group_id, "hello everyone", mention_all=True)
```

RongCloud uses the extra `mentionedInfo` metadata to highlight and notify those
users. Incoming messages expose `message.mentioned_user_ids`,
`message.mention_all`, and `message.mentions(user_id)`.

Images and voice use hosted HTTP(S) URLs:

```python
account.group.send_image(
    group_id,
    "https://cdn.example/photo.jpg",
    preview=thumbnail_jpeg_bytes,  # optional Base64/bytes preview
    width=128,
    height=96,
)
account.group.send_voice(
    group_id,
    "https://cdn.example/voice.aac",
    duration=3,
    codec="aac",
)
```

The wrapper does not download the URL, read a local file, or upload media. The
caller is responsible for hosting the asset. GIFs should be sent as a static
image; the Blockman client does not preserve animated GIFs.

Incoming media is parsed as data only:

```python
if message.image:
    print(message.image.url)
    print(message.image.width, message.image.height)
    preview = message.image.preview_bytes()  # explicit size limit

if message.voice:
    print(message.voice.url, message.voice.duration, message.voice.codec)
```

`ImageMedia.preview_bytes()` enforces a byte limit and rejects invalid Base64.
`preview_base64` exposes the raw Base64 payload for callers that do not want to
decode it. URLs are restricted to `http`/`https`; the parser never evaluates
message content, runs scripts, or follows links.

The transport:

1. obtains a RongCloud token from the Blockman account,
2. resolves the RongCloud WebSocket host from the token's navi record,
3. connects with the account's device ID, client ID, and Android platform,
4. publishes a `pgMsgP` message and waits for the `PubAck`.

No Android app, emulator, ADB, or Frida session is required after login.

## Receive messages

```python
def on_message(message):
    if message.text == "!ping":
        account.group.send_text(message.group_id, "pong")

subscription = account.group.listen(
    on_message,
    group_ids=[123456],      # optional filter
    poll_interval=1.0,
)

account.group.send_text(123456, "hello while listening")
subscription.stop()
```

The listener owns the account's RongCloud session. While it is active,
`send_text()` reuses the same socket instead of opening a second one. That
matters because RongCloud allows one active session per token.

Synchronous callbacks run on a worker thread, one at a time. A slow handler
does not stop the socket from reading, and calling `send_text()` inside the
callback is safe. Duplicate sync messages are ignored by `message_uid`.

Image messages use `object_name="RC:ImgMsg"` and expose typed metadata through
`message.image` / `message.image_url`; voice uses `message.voice` /
`message.voice_url`. Other object names keep their decoded JSON in
`message.content`. Decoding is bounded and data-only; no content is fetched or
executed.

The async form accepts an async callback:

```python
async def on_message(message):
    print(message.text)

subscription = await account.group.async_listen(on_message)
```

The listener reconnects after a disconnect, sends heartbeats, and advances its
RongCloud sync cursor. `backlog=True` asks for recent history instead of
starting near the current time. `include_self=False` filters out messages sent
by the account itself.

Stop it with `subscription.stop()`, `account.group.stop_listening()`, or
`account.close()`.

## Group roles and permissions

RongCloud group roles use these values:

| Value | Role |
|---:|---|
| 0 | undefined |
| 1 | normal member |
| 2 | manager/admin |
| 3 | owner |

`GroupMember.group_role` exposes the typed role. The group helpers read the
cached group-info response:

```python
member = account.group.get_my_membership(group_id)
print(member.group_role.name)

account.group.is_owner(group_id)
account.group.is_admin(group_id)
account.group.can_manage_group(group_id)
```

Use `can_manage_group()` before `rename`, `invite`, `kick`, or join-request
handling when you want a clear local result. The server remains the authority:
member lists can be absent or stale, and the group's own permission settings may
be stricter than the owner/manager pre-check.

## Custom transports

If you already have a RongCloud client, install a callable adapter:

```python
from bgapi_client import FunctionGroupTransport, GroupMessageResult

def send_with_my_client(*, group_id, text, ext_content, timeout):
    return GroupMessageResult(group_id=group_id, message_uid="...")

account.group.set_transport(FunctionGroupTransport(send_with_my_client))
```

Any object with `send_text(...)` and `async_send_text(...)` works. Installing
`None` disables sending and restores the `GroupMessagingUnavailable` error.

## Scope

The built-in transport covers group and private text, image, and voice
publishing plus incoming group/private message listening, including RongCloud
authentication, navi lookup, RMTP framing, `PubAck`, heartbeats, and reconnect.
Private messages are documented separately in [Private messages](direct.md).

Media is URL-based: local upload, history sync, read receipts, and typing
indicators are separate features and are not part of this transport yet. A
low-level recall command exists, but message recall remains server-controlled;
Blockman's app does not expose recall for normal members.
