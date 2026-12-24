# Release Checklist

Use this checklist before publishing a new public version of ClickForMe.

## Product Readiness

- Confirm recording, stop, playback, clear, save, and load all work reliably
- Validate editable delays in the UI
- Verify proportional playback across different screen sizes
- Verify playback behavior in multi-monitor environments
- Verify language switching across all supported UI languages
- Test optional human-like movement variation

## Repository Readiness

- Review [README.md](../README.md) for accurate setup and usage steps
- Confirm [LICENSE](../LICENSE) is present and accurate
- Review [docs/localization.md](localization.md)
- Confirm `pytest` passes locally and in GitHub Actions
- Make sure screenshots and demo GIFs still reflect the current UI
- Review open GitHub issues and milestone priorities
- Confirm repository description and topics are up to date

## Packaging Readiness

See [packaging.md](packaging.md) for build and release details.

- Confirm `__version__` in `src/clickforme/__init__.py` is the version being released
- Confirm the **CI** workflow is green on Windows, macOS and Linux
- Run the **Release** workflow by hand (dry run) and confirm all three archives appear as artifacts
- Read each platform's "Smoke-test the packaged app" log in that run; it should end with "Self-test passed"
- On a clean machine of each platform, without Python, unpack the build and check:
  - the app starts, and the window icon and header logo appear
  - global hotkeys (F6-F10), recording, and playback work
- Windows: the tray icon appears; note any SmartScreen or antivirus warnings in the release notes
- macOS: the first-launch steps and the Accessibility and Input Monitoring prompts match [packaging.md](packaging.md)
- Linux: test in an X11 session on the oldest supported distribution (Ubuntu 22.04)

## Release Steps

- Review and update [CHANGELOG.md](../CHANGELOG.md)
- Add `docs/release-notes-v<version>.md`; the release workflow uses it as the notes
- Push the `v<version>` tag and wait for the **Release** workflow to finish
- Open the draft release and check that the three archives and their `.sha256` files are attached
- Publish the draft release
- Announce support links only if they are active and accurate
