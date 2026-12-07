# Contributing to PhantomShade

Thank you for contributing to PhantomShade! Please read `AGENTS.md` and `AGENT_REVIEW_BRIEF.md` before opening a pull request.

## Development Environment

| Component | Requirement | Verification Command |
|---|---|---|
| Desktop (`desktop-win/`) | Python 3.12+, Node.js 22+ (for JS syntax checks) | `python desktop-win/tests/test_logic.py` |
| Android (`android-app/`) | JDK 17, Gradle 8.10.2, Android SDK (compileSdk 35, minSdk 26) | `cd android-app && gradle :app:testDebugUnitTest assembleDebug` |
| Governance / CI | PyYAML, `scripts/check_versions.py` | `python scripts/check_versions.py` |

You can also open this repository in a DevContainer (`.devcontainer/devcontainer.json`) with Python 3.12, JDK 17, and Node.js 22 preconfigured.

## Branch & PR Rules

1. **One task, one branch** — never push directly to `main`.
   - New features / refactors: `feature/<topic>`
   - Bug fixes / docs: `fix/<topic>`, `docs/<topic>`
2. **Never commit secrets** — API keys, tokens, keystores, and passwords must stay out of git.
3. **Version bumps** — when bumping a release version, update all five places together and verify with `python scripts/check_versions.py`.
4. **Tests must be side-effect-free** — never open real browsers, hit live networks, or write outside a temp directory in unit tests.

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
- [ ] `python -m py_compile ...`
- [ ] `python scripts/check_versions.py`
- [ ] `node --check desktop-win/ui/console.js`
- [ ] Android tests / build (if Android touched)
```
