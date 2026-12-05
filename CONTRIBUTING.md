# Contributing

Thanks for your interest in Brace. This is a portfolio fork of a hackathon project, maintained
by Alchin Daryabarijavad. Issues and pull requests are welcome.

## Ground rules

- **Devnet and test funds only.** Never commit keys, seeds, API tokens, `.env` or `.dev.vars`
  files. Use the `*.example` files for configuration.
- **Fail safe.** Changes to the program or relayer must never let missing, stale or thin data
  raise a borrowing limit.
- **No float math onchain.** The program uses integer fixed point with checked arithmetic;
  math functions return `Option` and must not panic.
- **Tests with every change.** Bug fixes come with a test that fails without the fix.
- **Report security issues privately** as described in [SECURITY.md](SECURITY.md).

## Workflow

1. Fork and create a branch from `main`.
2. Set up the component you are changing: [docs/development.md](docs/development.md).
3. Make the change and run the checks for that component:

   | Component | Checks |
   |---|---|
   | Program | `cargo fmt --all -- --check`, `cargo clippy -p brace --lib -- -D warnings`, `cargo build-sbf --manifest-path programs/brace/Cargo.toml && cargo test -p brace` |
   | Worker | `npx tsc --noEmit && npx vitest run` in `worker/` |
   | App | `npx tsc --noEmit && npx vitest run && npm run build` in `app/` |
   | Tracker | `ruff check . && ruff format --check . && pytest -q` in `tracker/` |

4. Update documentation that your change affects (`docs/api.md` for any endpoint, instruction,
   event or error change).
5. Open a pull request against `main`. CI, CodeQL and dependency review must pass.

## Commit messages

- Imperative subject line under about 72 characters ("Add …", "Fix …").
- A body that explains *why*, and any behaviour change.
- One logical change per commit; formatting-only changes in their own commit (and listed in
  `.git-blame-ignore-revs`).

## Changing the onchain program

- Keep `docs/api.md` and the app's hand-written decoders (`app/lib/brace.ts`,
  `app/lib/position.ts`) in sync with any account layout change; `app/lib/brace.test.ts` checks
  them against the IDL.
- If the `post_quotes` arguments change, update the Worker encoder and
  `programs/brace/tests/worker_ix.rs`.
- Parameter changes go through `Params::is_valid`; add both accepted and rejected cases to the
  unit tests in `state.rs`.

## License

By contributing you agree that your contributions are licensed under the [MIT License](LICENSE).
