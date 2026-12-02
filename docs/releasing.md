# Releasing

This fork does not publish packages: no PyPI upload, no GitHub Release, no
stable/preview channel.

## How changes ship

1. Commit on `main`; CI runs the test suite.
2. Hand over a git bundle: `git bundle create nanobot-<date>.bundle main`.
3. The receiving machine fetches it: `git fetch <path>/nanobot-<date>.bundle main`.
4. Refresh an installed checkout with `nanobot update --dev`.

`nanobot update --dev` pulls the source and reinstalls it. It never uploads
anything and never restarts a running gateway.
