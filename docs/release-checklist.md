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

- Confirm [pyproject.toml](../pyproject.toml) metadata is correct
- Verify the current packaging plan for Windows distribution
- Test the packaged build on a clean Windows machine when packaging is available
- Confirm required dependencies are bundled correctly
- Check global hotkeys and playback permissions on a non-dev machine

## Release Steps

- Review and update [CHANGELOG.md](../CHANGELOG.md)
- Tag the release version
- Publish or update the GitHub release notes
- Announce support links only if they are active and accurate
