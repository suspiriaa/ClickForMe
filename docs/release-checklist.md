# First Release Checklist

Use this checklist before publishing the first public version of ClickForMe.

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
- Add screenshots or a short demo GIF
- Open or triage starter GitHub issues from the roadmap
- Set repository description and topics in GitHub settings

## Packaging Readiness

- Confirm [pyproject.toml](../pyproject.toml) metadata is correct
- Add packaging metadata for a Windows executable build
- Test the packaged build on a clean Windows machine
- Confirm required dependencies are bundled correctly
- Check global hotkeys and playback permissions on a non-dev machine

## Release Steps

- Create the initial changelog or release notes summary
- Tag the first release
- Publish the GitHub release
- Optionally announce support links only after they are ready
