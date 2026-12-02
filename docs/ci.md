# CI

`.github/workflows/ci.yml` (`Test Suite`) is the only workflow in this fork.

- `changes` computes the changed-path set that the other jobs key off.
- `test` runs the Python matrix on Linux and Windows.
- `windows_process` and `windows_installers` cover Windows process identity and installer flows.
- `docker` builds and starts the image.
- `required` aggregates the selected jobs; it is the single check to require in branch protection.

Release candidate construction, native acceptance, PyPI publication and the release-approval workflows do not exist here. Changes are delivered as a git bundle and refreshed with `nanobot update --dev`; see [releasing.md](./releasing.md).
