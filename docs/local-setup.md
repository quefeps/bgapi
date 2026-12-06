# Local Waydroid setup

This guide covers the local-only side of a BGApi checkout: the environment
file, the Waydroid device values, and the `AGENTS.md` used by local agents.
Nothing in this guide should be committed with real values.

## Layout

The repository ignores `local/`, `.env`, and `.sessions.json`. A practical
layout is either a `local/` directory inside the checkout or a sibling
directory outside it:

```text
bgapi/
  github/   # the Git checkout
  local/    # local-only files, never committed
```

If the local directory is outside the checkout, use a symlink so the package
loads the environment from the checkout working directory:

```bash
cd github
ln -sfn ../local/.env .env
```

Both `.env` and the symlink are ignored by Git.

## Waydroid device values

The client needs the app installation's `android.id` and the exact
`bm_ddh_id`. They are stored in MMKV, not in the Android settings database.

With a running Waydroid container and `adb` available on the host:

```bash
adb devices
adb -s "<serial>" shell su -c id
```

Waydroid does not support `adb root`; the `su` shell is the supported path.
The app package used by the official Android build is
`com.sandboxol.blockymods.channel.official`.

Extract the values with the bundled tool:

```bash
python tools/get_device_values.py --waydroid
```

If the tool cannot invoke `su` from your environment, pull the MMKV files
manually:

```bash
adb -s "<serial>" shell su -c \
  'cp /data/data/com.sandboxol.blockymods.channel.official/files/mmkv/inProcessData /sdcard/inProcessData'
adb -s "<serial>" shell su -c \
  'cp /data/data/com.sandboxol.blockymods.channel.official/files/mmkv/mutilProcessData /sdcard/mutilProcessData'
adb -s "<serial>" pull /sdcard/inProcessData .
adb -s "<serial>" pull /sdcard/mutilProcessData .
```

`android.id` is in `inProcessData`; `bm_ddh_id` is in `mutilProcessData`.
Remove the temporary files from `/sdcard` afterwards.

Device values belong to one app installation. If an account is device-bound,
use the pair registered to that account. Do not reuse a pair from a different
installation.

## Environment file

Copy the example and fill in the values:

```bash
cp .env.example .env
chmod 600 .env
```

Required keys:

```text
BMG_USERNAME
BMG_PASSWORD
BMG_DEVICE_ID
BMG_BMDDH_ID
```

For the official Android build, also set:

```text
BMG_APP_PROFILE=official-3.33.1
```

Keep `BMG_USE_DEVICE_POOL=false` when using values from the local emulator.
If the environment file is outside the checkout, either symlink it as shown
above or source it explicitly:

```bash
set -a
. ../local/.env
set +a
```

## Local `AGENTS.md`

Keep a local `AGENTS.md` beside the environment file. It should explain:

- the checkout/local directory layout;
- how to reach the running Waydroid emulator;
- how to extract `android.id` and `bm_ddh_id`;
- that `.env`, sessions, device values, and account data must never be
  committed;
- the offline checks and the live-check expectation for authentication
  changes.

The file is local-only. Do not add it to the repository or a pull request.

## Sessions

`BmgAccount.login()` writes `.sessions.json` in the current working directory.
The file is ignored by Git. Keep it private and use a fresh login if it is
lost. Do not attach it to issues or pull requests.

## Verification

Run the offline checks from the checkout:

```bash
python -m unittest discover -s tests -v
ruff check .
python tools/check_pii.py
```

`make check` runs the same checks when `make` is available. A documentation or
local-setup change does not need a live API test, but authentication, signing,
device binding, and live API changes do. Record only sanitized results.

## Keep it local

Never commit or paste into an issue:

- account names, passwords, tokens, or session files;
- device IDs, `bm_ddh_id`, or device-pool signatures;
- public IP addresses, captured traffic, or personal names.

Run `python tools/check_pii.py` before pushing. If a repository-specific term
needs to be blocked locally, use the ignored `.pii-denylist` file.
