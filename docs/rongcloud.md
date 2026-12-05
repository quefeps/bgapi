# RongCloud protocol notes

The wrapper speaks the same RongCloud client protocol as the mobile app. It
does not use the app's Java front end, Frida, WebViews, or a modified APK.

## Version observed

- Blockman GO package: `3.33.1` (`versionCode 5791`)
- RongCloud IMLib classes in the APK: `5.21.3`

## Transport

- WebSocket endpoint resolved through the token's `@navi` host.
- Group publishes use topic `pgMsgP`; private publishes use `ppMsgP`.
- The publish frame carries a numeric message ID, an `objectName`, and a JSON
  content body encoded as a length-delimited field.
- The server replies with a `PubAck` containing the status, server timestamp,
  and RongCloud message UID.
- The wrapper validates the target as a positive numeric ID before connecting.

The RongCloud server is authoritative for membership, sender identity, and
permissions. A client cannot choose an arbitrary `from_user_id`; the token
identifies the sender.

## Built-in objects the client knows

The SDK contains these relevant objects:

| Object | Purpose |
|---|---|
| `RC:TxtMsg` | text |
| `RC:ImgMsg` | image |
| `RC:HQVCMsg` / `RC:VcMsg` | voice |
| `RC:GIFMsg` | GIF |
| `RC:ImgTextMsg` | image/text card with a click URL |
| `RC:FileMsg` | file card |
| `RC:ReferenceMsg` | quoted message |
| `RC:CombineMsg` / `RC:CombineV2Msg` | merged forward |
| `RC:ContactNtf` | contact/friend notification |
| `RC:GrpNtf` | group notification |
| `RC:InfoNtf` | information notification |
| `RC:RcCmd` / `RC:RcNtf` | recall command/notification |

## Blockman receive policy

`ChatMessageSafetyPolicy` in the app gates incoming object names. The allowlist
includes text, voice, image, GIF, references, contact/group/info
notifications, and a small set of `app:` cards. It does **not** include:

- `RC:ImgTextMsg`
- `RC:FileMsg`
- `RC:CombineMsg`
- `RC:PSImgTxtMsg`
- `RC:PSMultiImgTxtMsg`

The APK has `BlockedRichContentMessageProvider` handlers for those types, and a
live `RC:ImgTextMsg` probe was displayed as the local "risky message" warning,
not as a card or WebView.

`RC:ReferenceMsg` is allowed only when its referenced content type is also
allowed; `ReferenceMessageSafetyPolicy` unwraps the reference and rechecks it.

The allowed native card `app:groupChatCard` uses `userId`, `groupId`, `msg`,
and `groupPic`. It is a native group-invite card with a button; it is not an
HTML/WebView container.

## Forged group notifications (security research only)

`RC:GrpNtf` is a server-style group notification. In the tested Blockman
version, a normal group member can publish it through the RongCloud client
protocol and other members see the notification rendered in the group.

The wrapper exposes this behavior only behind an explicit
`forged=True` opt-in:

```python
account.group.send_group_notification(
    group_id,
    "Probe",
    data={},
    message="Controlled notification test",
    forged=True,
)
```

**Do not use this to impersonate owners, administrators, or staff.** It is
provided for controlled security testing and compatibility research. The
`operator_user_id` field and any nickname in `data` are unverified client
metadata; the server does not use them to authorize the claimed operation.
The server remains the authority for the actual group operation: this sends
the notification object, not a real rename, kick, or ownership change. Prefer
normal administrative APIs for legitimate announcements.

The matching `RC:ContactNtf` DM is not rendered by the current client and
appears as an unsupported-message placeholder.

The DM information-notice variant is also gated:

```python
account.direct.send_info_notification(
    user_id,
    "Maintenance notice",
    forged=True,
)
```

It publishes `RC:InfoNtf` and renders as an information notice in the tested
DM client. It is also security research only.

The clan chat variant uses the clan ID as the RongCloud group target in the
tested client:

```python
account.clan.send_notification(
    clan_id,
    "Quit",
    message="Controlled clan leave notice",
    forged=True,
)
```

This can display a fake clan leave notice without calling the leave endpoint.
It is also security research only.

All three helpers are marked as **reported 12/02/27 05:47pm EST** and should be
removed as soon as Blockman/RongCloud ships a patch. The timestamp is preserved
as supplied; December in EST is standard time, not daylight saving time.

## Provider-level details

- The SDK's `RichContentMessageItemProvider` would open `RC:ImgTextMsg.url` in
  a `WebActivity`, so the SDK does provide a WebView path. Blockman's policy
  prevents it from being used by remote messages.
- `RC:ContactNtf` and `RC:GrpNtf` are notification objects. RongCloud's own
  docs describe their fields and note that applications define the semantics.
  Blockman's allowlist accepts them. Controlled tests showed that `RC:GrpNtf`
  renders as a group notice from a normal member, while `RC:ContactNtf` is
  unsupported in the tested client. Treat both as server-controlled and do not
  build a normal bot feature around forged notifications.
- `RC:RcCmd` was accepted by the WebSocket PubAck path but did not recall the
  target message or produce a client-visible recall notification. The app's
  long-press menu for a normal member exposes Copy, Delete, Quote, and Select,
  not Recall. Group-owner HTTP recall (`ownerRecallMessage`) returned
  `8103 User Not Authority` for a non-owner bot.
- Direct messages can be sent without a friend relationship at the RongCloud
  layer. Blockman's anti-fraud and safety UI may still hide or report content.

## Rate and payload limits

RongCloud documents a client send limit of roughly 5 messages per second and
smaller content limits for non-media objects. The wrapper validates image
thumbnails (Base64, 256 KiB default decode limit), voice duration, text length,
and URL schemes before publishing. It never fetches a URL or writes a received
payload to disk.

## Not implemented

- message recall as a reliable normal-member operation
- read receipts, typing status, history sync, and message editing
- arbitrary rich-card/WebView messages
- notification-spoofing helpers as supported bot features. The gated
  research-only group/DM helpers are documented above and are scheduled for
  removal once patched.
- server-side RongCloud API calls (these require app credentials the wrapper
  does not have)

The safe extension point is the normal object/content frame plus the app's
native cards; the client's safety policy remains the boundary.
