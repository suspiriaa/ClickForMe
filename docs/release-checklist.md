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
- Run `.\scripts\build_windows.ps1` locally and confirm it finishes without warnings
- Run the **Release** workflow by hand (dry run) and confirm the zip artifact appears
- On a clean Windows machine without Python, unzip the build and launch `ClickForMe.exe`
- Confirm the window icon and header logo appear
- Check global hotkeys (F6-F10), recording, and playback in the packaged build
- Note any SmartScreen or antivirus warnings in the release notes

## Release Steps

- Review and update [CHANGELOG.md](../CHANGELOG.md)
- Add `docs/release-notes-v<version>.md`; the release workflow uses it as the notes
- Push the `v<version>` tag and wait for the **Release** workflow to finish
- Open the draft release and check that the zip and `.sha256` are attached
- Publish the draft release
- Announce support links only if they are active and accurate
