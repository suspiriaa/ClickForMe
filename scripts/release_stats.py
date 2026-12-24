"""Show how often each ClickForMe release was downloaded, per platform.

    python scripts/release_stats.py                 # table for suspiriaa/ClickForMe
    python scripts/release_stats.py --json
    python scripts/release_stats.py --repo owner/name

Reads the public GitHub REST API, so no token is needed. Without one GitHub
allows 60 requests an hour per IP address (one request per 100 releases); set
GITHUB_TOKEN to raise that to 5,000. GitHub counts downloads of files attached
to a release only: source-code archives are not counted, and .sha256 files are
left out of the totals here.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

DEFAULT_REPO = "suspiriaa/ClickForMe"
API_URL = "https://api.github.com/repos/{repo}/releases?per_page={per_page}&page={page}"
PER_PAGE = 100
USER_AGENT = "clickforme-release-stats"
TIMEOUT_SECONDS = 20
PLATFORMS = ("Windows", "macOS", "Linux", "Other")
_REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_PLATFORM_MARKERS = (("-win", "Windows"), ("-macos", "macOS"), ("-linux", "Linux"))


class StatsError(Exception):
    """A problem worth showing the user instead of a traceback."""


@dataclass(frozen=True)
class ReleaseRow:
    tag: str
    counts: dict[str, int]


def platform_of(asset_name: str) -> str | None:
    """Return the platform an asset is for, or None for checksum files."""
    name = asset_name.lower()
    if name.endswith(".sha256"):
        return None
    for marker, platform in _PLATFORM_MARKERS:
        if marker in name:
            return platform
    return "Other"


def summarize(releases: Sequence[dict[str, Any]]) -> list[ReleaseRow]:
    rows = []
    for release in releases:
        if release.get("draft"):  # only visible with a token, and never downloaded
            continue
        counts = dict.fromkeys(PLATFORMS, 0)
        for item in release.get("assets", []):
            platform = platform_of(str(item.get("name", "")))
            if platform is not None:
                counts[platform] += int(item.get("download_count") or 0)
        rows.append(ReleaseRow(str(release.get("tag_name", "?")), counts))
    return rows


def total(rows: Sequence[ReleaseRow]) -> dict[str, int]:
    return {platform: sum(row.counts[platform] for row in rows) for platform in PLATFORMS}


def render(rows: Sequence[ReleaseRow]) -> str:
    header = ["Release", *PLATFORMS, "Total"]
    table = [header]
    for tag, counts in [(row.tag, row.counts) for row in rows] + [("All", total(rows))]:
        table.append([tag, *(str(counts[p]) for p in PLATFORMS), str(sum(counts.values()))])
    widths = [max(len(line[i]) for line in table) for i in range(len(header))]
    return "\n".join(
        "  ".join(cell.ljust(widths[0]) if i == 0 else cell.rjust(widths[i]) for i, cell in enumerate(line))
        for line in table
    )


def fetch_releases(repo: str) -> list[dict[str, Any]]:
    """Fetch every release of ``repo`` (newest first), following pagination."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT, "X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    releases: list[dict[str, Any]] = []
    page = 1
    while True:
        url = API_URL.format(repo=repo, per_page=PER_PAGE, page=page)
        batch = _get_json(urllib.request.Request(url, headers=headers), repo)
        if not isinstance(batch, list):
            raise StatsError("GitHub returned an unexpected response.")
        releases.extend(batch)
        if len(batch) < PER_PAGE:
            return releases
        page += 1


def _get_json(request: urllib.request.Request, repo: str) -> Any:
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429) and exc.headers.get("X-RateLimit-Remaining") == "0":
            reset = exc.headers.get("X-RateLimit-Reset")
            when = ""
            if reset and reset.isdigit():
                when = f" It resets at {datetime.fromtimestamp(int(reset), timezone.utc):%Y-%m-%d %H:%M} UTC."
            raise StatsError(f"GitHub API rate limit reached.{when} Set GITHUB_TOKEN to raise the limit.") from exc
        retry_after = exc.headers.get("Retry-After")
        if exc.code in (403, 429) and retry_after:
            raise StatsError(f"GitHub asked to slow down; try again in {retry_after} s.") from exc
        if exc.code == 404:
            raise StatsError(f"Repository {repo} not found (or it is private).") from exc
        raise StatsError(f"GitHub API returned HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        raise StatsError(f"Could not reach GitHub ({exc.reason}).") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise StatsError("GitHub returned a response that is not JSON.") from exc


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", default=DEFAULT_REPO, help=f"owner/name (default: {DEFAULT_REPO})")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = parser.parse_args(argv)
    if not _REPO_PATTERN.match(args.repo) or ".." in args.repo:
        print("--repo must look like owner/name", file=sys.stderr)
        return 2

    try:
        rows = summarize(fetch_releases(args.repo))
    except StatsError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps({"releases": [asdict(row) for row in rows], "total": total(rows)}, indent=2))
    elif rows:
        print(render(rows))
    else:
        print(f"{args.repo} has no releases yet.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
