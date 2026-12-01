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
behavior changes. If a change depends on a live endpoint, describe the manual
check in the pull request and keep the offline suite deterministic.

## Scope

The private Blockman GO API can change without notice. Prefer small typed
helpers over a large generated surface. Document unsupported behavior instead
of guessing.
