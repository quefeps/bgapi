# Authentication and request signing

This page explains how a Blockman GO session is built. It is read-only: it
does not create accounts or generate device values.

## 1. Device values

The API expects two values from the same app installation:

- `BMG_DEVICE_ID`: the app's `android.id`, read from its MMKV store.
- `BMG_BMDDH_ID`: the exact `bm_ddh_id` string stored by Blockman GO.

`android.id` is not `Settings.Secure.ANDROID_ID`. The app generates it on first
run and keeps it in MMKV. The shell value will not match it.

`BMG_DEVICE_SIGN` is only needed when a separate device-pool signature is used.
For a direct emulator setup, the login `bmg-sign` value is the `bm_ddh_id`.

Login uses the configured pair directly. The legacy remote device pool is
disabled unless `BMG_USE_DEVICE_POOL=true`, so a normal login does not contact
it.

Some accounts are device-bound. If login returns `code 100008` with
`access denied`, use the values from the account's own installation. Do not
reuse a pair from a different account if the server rejects it.

The bundled extractor prints both values:

```bash
python tools/get_device_values.py
```

For Waydroid:

```bash
python tools/get_device_values.py --waydroid --output-env .env
```

For a manual fallback on another rooted emulator:

```bash
adb shell settings get secure android_id
adb root
adb pull /data/data/com.sandboxol.blockymods/files/mmkv ./mmkv
```

Open the app once before pulling. The value may be in any file under the
directory, not only `mutilProcessData`. The parser in
`tools/get_device_values.py` shows the MMKV string format.

## 2. Login

```python
from bgapi_client import BmgAccount

account = BmgAccount.from_env()  # reads .env or environment
try:
    if not account.login():
        raise RuntimeError(f"login failed (code {account.last_login_code})")
    print(account.uid, account.region)
finally:
    account.close()
```

You can also pass credentials explicitly:

```python
account = BmgAccount("username", "password")
```

`login()` only signs in. It does not fetch friends or groups and does not start
a polling thread. Call `account.initialize_social()` when you need social data,
or pass `load_social=True, start_sync=True`.

Login uses `POST /user/api/v4/account/login`. The password is RSA-encrypted with
the public key embedded in the app. The response contains the raw access token,
user ID, region, and registration timestamps.

The account stores:

- `uid`
- the raw `accessToken`
- `region` (for example `RU` or `LATAM`)
- `uid_register_ts`
- `device_register_ts`
- the device values used for the session

These values are included in later request headers.

## 3. Signing

The normal request signature is:

```text
base = api_key + path + nonce + time + sorted_params + body + secret_key
x-sign = md5(md5(base) + userdeviceid)
```

For account/auth paths and `/config/files/` or `/config/ml/files/` paths:

```text
x-sign = md5(base)
```

Normal requests include:

- `x-apikey`
- `x-nonce` (UUID)
- `x-time` (Unix seconds)
- `x-sign`
- `x-urlpath`
- `userdeviceid`
- `md5` (static app fingerprint, not the body MD5)
- `userid` and `access-token` when logged in

Login and auth-token requests also include `bmg-device-id` and `bmg-sign`.

## 4. Access-Token encoding

The client does not send the login JWT as-is. It wraps it per request:

```text
base64( AES-128-ECB( ((token + nonce) XOR 0x73) || pad,
                     key = md5(secret_key)[:16] ) )
```

`pad` brings the XORed payload to a 16-byte boundary. The pad byte is the pad
length, and a full 16-byte block is added when the length already aligns. A
211-character token plus a 36-character nonce gives 256 ciphertext bytes, which
base64 to the 344 characters the API expects.

Only the token and nonce are covered. Path, timestamp, params, and body are not,
so this header wraps the session token rather than adding an independent
authenticator.

BGApi builds the header in-process. `token_encoder` remains available as an
override for pinning a different client build:

```python
def encode_token(token, path, nonce, ts, params, body, region):
    return encoded_value

account = BmgAccount("username", "password", token_encoder=encode_token)
```

If the callback raises, request construction fails with `CryptoError` instead
of sending a header the server would reject as `code 6` or `code 37`.

## 5. Sessions

Session data can be cached with `save_session()`, `load_session()`, and
`restore_session()`. The default file is `.sessions.json`, which is ignored by
Git. It contains live credentials, so never commit it.

## 6. Common errors

| Code | Meaning |
| --- | --- |
| `1` | Success |
| `3` | Missing authorization or unsupported option |
| `6` | Authentication or permission failure |
| `37` | Authorization check failed |
| `100001` | Server time mismatch; the client retries after a time sync |
| `100008` | Access denied or rate limited; login retries |
| `567` | Server-side retry condition |

## 7. Security

- Keep `.env`, `.sessions.json`, and captured request logs private.
- Do not commit device values, JWTs, access tokens, or passwords.
- Use test accounts for exploratory requests.
- Treat profile, friend, clan, inventory, and payment mutations as live
  operations.
- Run `python tools/check_pii.py` before pushing.
