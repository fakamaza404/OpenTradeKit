# Release Checklist — 0.1.0

This checklist is for the maintainer. Checking an item requires evidence from the release candidate; this file does not itself publish or approve a release.

## Repository readiness

- [x] Package metadata declares version 0.1.0.
- [x] MIT license is present.
- [x] README documents installation, API examples, CLI, optional dependencies, and limitations.
- [x] Contribution and security policies are present.
- [x] CI tests Python 3.10, 3.11, 3.12, and 3.13.
- [x] CI builds source and wheel distributions and runs twine check.
- [x] CI installs the built wheel and smoke-tests the public API and py.typed.
- [x] End-to-end tests cover supplier comparison, FX audit exports, and trade-document round trips.
- [x] Draft release notes are prepared.

## Required immediately before publication

- [ ] Review the final commit and confirm the repository contains only intended files.
- [ ] Confirm the latest CI run for the exact release commit is successful.
- [ ] Build source and wheel artifacts from that exact commit and inspect their contents.
- [ ] Confirm the package name and account ownership on PyPI.
- [ ] Configure and verify the intended PyPI publishing method and credentials.
- [ ] Create and verify the 0.1.0 Git tag.
- [ ] Publish the GitHub Release.
- [ ] Publish the package to PyPI.
- [ ] Install the published package in a clean environment and run smoke tests.

## Maintainer approval

GitHub Release creation and PyPI publication are external publishing actions. Do not perform them without explicit approval from the repository maintainer.
