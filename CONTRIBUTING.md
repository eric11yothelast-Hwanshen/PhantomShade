# Contributing to PhantomShade

Thank you for contributing to PhantomShade! Please read `AGENTS.md` and `AGENT_REVIEW_BRIEF.md` before opening a pull request.

## Development Environment

| Component | Requirement | Verification Command |
|---|---|---|
| Desktop (`desktop-win/`) | Python 3.12+, Node.js 22+ (for JS syntax & bridge checks) | `for f in desktop-win/tests/test_*.py; do python "$f"; done` |
| Android (`android-app/`) | JDK 17, Gradle 8.10.2, Android SDK (compileSdk 35, minSdk 26) | `cd android-app && ./gradlew :app:testDebugUnitTest assembleDebug` |
| Governance / CI | Pure stdlib gates (`scripts/*.py`) | `python scripts/check_versions.py && python scripts/check_i18n_parity.py && python scripts/py_compile_all.py` |

You can also open this repository in a DevContainer (`.devcontainer/devcontainer.json`) with Python 3.12, JDK 17, and Node.js 22 preconfigured.

## Branch & PR Rules

1. **One task, one branch** — never push directly to `main`, and stay strictly within your assigned Shell boundary (`AGENTS.md`).
   - New features / refactors: `feature/<topic>`
   - Bug fixes / docs: `fix/<topic>`, `docs/<topic>`
2. **Never commit secrets** — API keys, tokens, keystores, and passwords must stay out of git.
3. **Version bumps** — release version bumps are synchronized during the release integration round across all canonical + `.iss` + frontend locations and verified with `python scripts/check_versions.py`.
4. **Tests must be side-effect-free** — never open real browsers, hit live networks, or write outside a temp directory (`LOCALAPPDATA` isolated) in unit tests.

## Pull Request Handoff Checklist (Required)

Copy and fill out this checklist in every PR description:

```markdown
## Summary
- **What was done & why**:
- **Status**: Complete / WIP (list remaining items if WIP)

## Files Changed
- `path/to/file` — brief explanation

## What Is Not Done / Next Steps
- (none, or list follow-up tasks)

## Verification
- [ ] `python desktop-win/tests/test_logic.py` (all checks green)
- [ ] `python desktop-win/tests/test_shell6_v080.py` / shell suites green
- [ ] `python desktop-win/tests/test_i18n_parity.py` & `python scripts/check_i18n_parity.py`
- [ ] `python desktop-win/tests/test_protocol_v2_compat.py` & `test_protocol_consistency.py`
- [ ] `python scripts/py_compile_all.py` & `python scripts/check_versions.py`
- [ ] `node --check desktop-win/ui/app.js`
- [ ] Android tests / build (if Android touched)
```
