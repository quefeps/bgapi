# Contributing to BGApi

Keep changes small and easy to review. Run the offline checks before opening a
pull request:

```bash
python -m unittest discover -s tests -v
ruff check .
python tools/check_pii.py
```

If `make` is available, `make check` runs the same three checks.

## Tone

Write like a person explaining a technical change to another developer.

- Commit messages, pull requests, issues, and comments should be plain and
  specific. Say what changed and why.
- Avoid em dashes, canned enthusiasm, and the "not just X, but Y" rhythm.
- Do not pad a message with a rule-of-three list when one sentence will do.
- Code comments should be rare. Explain a non-obvious decision, an invariant,
  or a trade-off. Do not restate what the next line does.

## Personal data

This project must not contain personal information. That includes names,
personal email addresses, phone numbers, home addresses, and public IP
addresses.

- Set your Git identity to a GitHub noreply address before committing:
  `git config user.name "your-handle"` and
  `git config user.email "ID+your-handle@users.noreply.github.com"`.
- Do not put real credentials or device values in examples, tests, or docs.
- Keep `.env`, `.sessions.json`, captured traffic, and local worktrees out of
  Git.
- Run `python tools/check_pii.py` before pushing. It checks the current commit
  identity, tracked files, likely email addresses, phone numbers, public IPv4
  addresses, and credential markers.
- You can add project-specific terms to a gitignored `.pii-denylist` file. The
  check reads it when present.

## Tests

Tests use `unittest` and do not contact the live API. Add a regression test for
behavior changes. Keep the offline suite deterministic.

## Live verification

Changes to authentication, request signing, device/session binding, headers,
or live API behavior require an end-to-end check against a disposable test
account before merge. Mocked tests are required, but they are not sufficient.

- Use the test account's own app installation and device values.
- Verify login and at least one authenticated read or the affected endpoint.
- Record sanitized evidence in the pull request: date, command or flow, server
  code/message, the profile/config used, and the follow-up result.
- Never record passwords, tokens, device IDs, BM DDH/device signatures, or
  session contents in the pull request, logs, issues, or commits.
- If live testing cannot be done, mark the pull request draft or blocked and do
  not merge it. Do not claim a fix is verified from unit tests alone.
- Public configuration changes must be documented, discoverable, and
  ergonomic. Provide sensible defaults, clear validation errors, and examples.

## Scope

The private Blockman GO API can change without notice. Prefer small typed
helpers over a large generated surface. Document unsupported behavior instead
of guessing.
