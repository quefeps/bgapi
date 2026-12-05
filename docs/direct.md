# Private messages

BGApi private messages use the same RongCloud session as group chat. The
`account.direct` facade is lazy: it is created only when you access it, and it
shares the transport installed on `account.group`. You do **not** need a second
RongCloud connection.

Install the social extra because private messages use the same
`websocket-client` transport:

```bash
python -m pip install -e ".[social]"
```

## Send

```python
from bgapi_client import BmgAccount

account = BmgAccount.from_env()
if not account.login():
    raise SystemExit("login failed")

result = account.direct.send_text(123456789, "Hello from BGApi")
print(result.message_uid)
```

## Send to a friend

`send_to_friend` accepts a `UserProfile`, a numeric user ID, a nickname, or a
nickname fragment. It uses the cached `account.friends` snapshot, so a bot can
keep using the same friend directory it already has:

```python
account.direct.send_to_friend(123456789, "hi")
account.direct.send_to_friend("Alice", "hi Alice")
account.direct.send_to_friend("ali", "hi")

# Force a fresh friend snapshot if the account changed elsewhere.
account.direct.send_to_friend("Alice", "hi again", force_refresh=True)
```

## Friends list helpers

```python
friends = account.direct.list_friends()
print([(f.user_id, f.nick_name) for f in friends])

ids = account.direct.friend_ids()
print(account.direct.is_friend(123456789))

# Refresh after a friend list change made outside account.friends methods.
account.direct.refresh_friends()
```

`account.friends` already invalidates its snapshot on `delete_friend`,
`accept_request`, `reject_request`, and the other mutation helpers. If a bot
updates friendships through another client or process, call
`account.direct.refresh_friends()` once.

## Send images and voice

Private media uses the same hosted-URL contract as group chat:

```python
account.direct.send_image(
    123456789,
    "https://cdn.example/photo.jpg",
    preview=thumbnail_jpeg_bytes,
    width=128,
    height=96,
)
account.direct.send_voice(
    123456789,
    "https://cdn.example/voice.aac",
    duration=3,
    codec="aac",
)
```

The wrapper does not download, upload, or read local media. `preview` is an
optional Base64 string or raw bytes used for the inline Base64 preview field;
`thumbnail` remains a compatibility alias.

## Receive

```python
def on_message(message):
    print(message.conversation_id, message.sender_id, message.text)
    if message.text == "ping":
        account.direct.send_text(message.conversation_id, "pong")

subscription = account.direct.listen(
    on_message,
    friends_only=True,   # only current friends
    poll_interval=1.0,
)

# Keep receiving while doing other work...
account.direct.send_text(123456789, "hello while listening")
subscription.stop()
```

- `friends_only=True` checks the live cached friend snapshot for each incoming
  message. Removing a friend and re-adding them is reflected after the normal
  `account.friends` cache invalidation (or a manual `refresh_friends()`).
- `user_ids=[...]` is the static alternative.
- `include_self=False` drops messages sent by this account.
- `backlog=True` asks for recent history instead of starting near the current
  time.

Incoming objects are `DirectMessage` instances:

```python
message.conversation_id  # the other user's ID
message.sender_id        # actual sender
message.text             # RC:TxtMsg content, when present
message.content          # decoded JSON for non-text messages
message.image            # typed ImageMedia, or None
message.voice            # typed VoiceMedia, or None
message.image_url        # safe convenience URL
message.voice_url        # safe convenience URL
message.message_uid
message.sent_at
message.is_self
```

## Async

```python
async def on_message(message):
    print(message.text)

subscription = await account.direct.async_listen(on_message, friends_only=True)
await account.direct.async_send_text(123456789, "async hello")
await account.direct.async_send_to_friend("Alice", "async hello")
```

## Sharing the RongCloud session

RongCloud allows one active IM session per token. `account.direct` and
`account.group` share the same `RongCloudTransport` and `RongCloudListener`.
Starting a group listener and then a direct listener attaches both callbacks to
one socket:

```python
group_sub = account.group.listen(on_group)
direct_sub = account.direct.listen(on_direct)

# Each subscription can be stopped independently; the socket closes when the
# last subscription is removed.
group_sub.stop()
direct_sub.stop()
```

Do not create a separate `RongCloudTransport` for the same account and run it
alongside the account listener. That creates a competing RongCloud session and
the server will disconnect one of them.

## Limits

The current transport covers private text, image, and voice publishing plus
incoming private messages. Media is URL-based; local upload, history sync, read
receipts, and typing indicators are not implemented. A low-level recall command
helper exists, but Blockman does not expose reliable normal-member recall; the
server may reject or ignore it. Text is limited to 10 KiB by the existing
RongCloud/Blockman validation. Incoming JSON is capped at 1 MiB; image previews
are decoded only on request and capped at 256 KiB by default.
