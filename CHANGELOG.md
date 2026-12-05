# Changelog

All notable changes to this project are documented here.

## Unreleased

- Added the optional `bgapi_client.text` layout module with cards, sections,
  tables, progress bars, width-aware wrapping, game color tags, and RongCloud
  and Discord renderers.
- No version bump in this change.

## 0.3.0b1 - 2026-12-05

Beta release. Public API names, command syntax, and helper behavior may change
before `1.0.0`.

### Added

- Private messages with friend-aware sending and listeners.
- Group and private image messages with inline Base64 previews.
- Group and private voice messages.
- Typed image and voice parsing with bounded decoding and URL validation.
- `bgapi_client.commands` with decorators, context, converters, checks, groups,
  help, and error events.
- Group mention metadata and incoming mention helpers.
- Gated security-research helpers for forged group notifications, DM info
  notices, and clan chat notifications. These are marked for removal after the
  vendor patch.

### Changed

- App identity and numeric group ID handling.
- Group info and membership permission helpers.
- Preview naming now uses `preview` / `preview_base64`; `thumbnail` names remain
  as compatibility aliases.

### Notes

- The stable release target is `1.0.0`.
- Message recall remains server-controlled and is not a reliable normal-member
  operation.
- `RC:ImgTextMsg` rich cards are blocked by the Blockman client safety policy.
