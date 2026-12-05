# API style

The public API is intentionally predictable for scripts and chat bots.

## Naming

| Verb | Meaning |
|---|---|
| `get_` | one object |
| `list_` | one page |
| `list_all_` | cached complete snapshot |
| `find_` | local lookup |
| `search_` | remote search |
| `set_` | change one property |
| `add_` / `remove_` | change membership |
| `send_` | publish a message |
| `refresh_` | force a cache refresh |
| `async_` | async twin |

Use `user_id`, `group_id`, and `conversation_id` consistently. Do not introduce
new `uid` parameters in public methods. Existing compatibility aliases should be
documented and removed only through a migration path.

## Return values

- Read methods return typed models by default.
- Write methods return a small typed result when the response has meaningful
  data.
- API failures raise the existing `BlockmangoError` family.
- Raw envelopes remain available through `account.request()`.

## Chat and media

- Text, image, and voice publishing use `send_text`, `send_image`, and
  `send_voice`, with `async_*` twins.
- Hosted media URLs are required. The wrapper does not upload local media or
  fetch message URLs.
- Incoming media is parsed as data through `ImageMedia` and `VoiceMedia`.
- Mentions use `mentions` and `mention_all`; visible `@Name` text stays in the
  message body.
- The preferred image preview argument is `preview`; `thumbnail` is a
  compatibility alias. Incoming images expose `preview_base64` and
  `preview_bytes()`.

## Unsafe research helpers

Helpers that intentionally reproduce client-trust or protocol issues must:

- use an explicit opt-in such as `forged=True`;
- state the security-research restriction in the docstring;
- include the report date and a removal condition;
- avoid being presented as normal bot features;
- have tests for the opt-in gate and payload shape.

See [RongCloud protocol](rongcloud.md) for the current notification findings.

## Async

Sync and async variants should accept the same parameters. If the underlying
operation has no separate async path, an `async_*` method may use a worker
thread, but the docstring should not imply a different network operation.

## Compatibility

Prefer additive aliases and deprecation notes over silent renames. Keep raw
request access available for advanced callers.
