import importlib.util
import io
import json
import sys
import urllib.error
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("release_stats", ROOT / "scripts" / "release_stats.py")
release_stats = importlib.util.module_from_spec(spec)
sys.modules["release_stats"] = release_stats
spec.loader.exec_module(release_stats)


def asset(name: str, downloads: int) -> dict:
    return {"name": name, "download_count": downloads}


RELEASES = [
    {
        "tag_name": "v0.2.0",
        "assets": [
            asset("ClickForMe-0.2.0-win64.zip", 40),
            asset("ClickForMe-0.2.0-win64.zip.sha256", 5),
            asset("ClickForMe-0.2.0-macos-arm64.zip", 12),
            asset("ClickForMe-0.2.0-linux-x86_64.tar.gz", 7),
        ],
    },
    {"tag_name": "v0.1.0", "assets": [asset("ClickForMe-0.1.0-win64.zip", 100), asset("notes.pdf", 2)]},
]


@pytest.mark.parametrize(
    ("name", "platform"),
    [
        ("ClickForMe-0.2.0-win64.zip", "Windows"),
        ("ClickForMe-0.2.0-win-arm64.zip", "Windows"),
        ("ClickForMe-0.2.0-macos-arm64.zip", "macOS"),
        ("ClickForMe-0.2.0-linux-x86_64.tar.gz", "Linux"),
        ("ClickForMe-0.2.0-win64.zip.sha256", None),
        ("notes.pdf", "Other"),
    ],
)
def test_platform_of(name: str, platform: str | None) -> None:
    assert release_stats.platform_of(name) == platform


def test_summarize_counts_per_release_and_platform_without_checksums() -> None:
    rows = release_stats.summarize(RELEASES)

    assert rows[0] == release_stats.ReleaseRow("v0.2.0", {"Windows": 40, "macOS": 12, "Linux": 7, "Other": 0})
    assert rows[1].counts == {"Windows": 100, "macOS": 0, "Linux": 0, "Other": 2}
    assert release_stats.total(rows) == {"Windows": 140, "macOS": 12, "Linux": 7, "Other": 2}


def test_render_table_has_totals() -> None:
    text = release_stats.render(release_stats.summarize(RELEASES))

    lines = text.splitlines()
    assert lines[0].split() == ["Release", "Windows", "macOS", "Linux", "Other", "Total"]
    assert lines[1].split() == ["v0.2.0", "40", "12", "7", "0", "59"]
    assert lines[-1].split() == ["All", "140", "12", "7", "2", "161"]


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_fetch_follows_pages_and_sends_token(monkeypatch) -> None:
    pages = {1: [{"tag_name": f"v{i}", "assets": []} for i in range(100)], 2: [{"tag_name": "last", "assets": []}]}
    seen = []

    def fake_urlopen(request, timeout):
        seen.append((request.full_url, request.get_header("Authorization"), request.get_header("User-agent")))
        page = int(urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)["page"][0])
        return FakeResponse(json.dumps(pages.get(page, [])).encode())

    monkeypatch.setattr(release_stats.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("GITHUB_TOKEN", "t0ken")

    releases = release_stats.fetch_releases("owner/repo")

    assert len(releases) == 101
    assert [url.split("?")[0] for url, _, _ in seen] == ["https://api.github.com/repos/owner/repo/releases"] * 2
    assert seen[0][1] == "Bearer t0ken"
    assert seen[0][2] == release_stats.USER_AGENT


def test_fetch_without_token_sends_no_authorization(monkeypatch) -> None:
    captured = []
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(
        release_stats.urllib.request,
        "urlopen",
        lambda request, timeout: captured.append(request.get_header("Authorization")) or FakeResponse(b"[]"),
    )

    assert release_stats.fetch_releases("owner/repo") == []
    assert captured == [None]


def http_error(code: int, headers: dict[str, str]) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://api.github.com", code, "error", headers, io.BytesIO(b"{}"))


def test_rate_limit_error_explains_what_to_do(monkeypatch) -> None:
    def limited(request, timeout):
        raise http_error(403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1767225600"})

    monkeypatch.setattr(release_stats.urllib.request, "urlopen", limited)

    with pytest.raises(release_stats.StatsError, match="rate limit.*GITHUB_TOKEN"):
        release_stats.fetch_releases("owner/repo")


def test_missing_repo_error(monkeypatch) -> None:
    monkeypatch.setattr(release_stats.urllib.request, "urlopen", lambda request, timeout: (_ for _ in ()).throw(http_error(404, {})))

    with pytest.raises(release_stats.StatsError, match="not found"):
        release_stats.fetch_releases("owner/missing")


@pytest.mark.parametrize("repo", ["owner", "owner/repo/extra", "own er/repo", "../x/y", ""])
def test_main_rejects_malformed_repo(repo: str, capsys) -> None:
    assert release_stats.main(["--repo", repo]) == 2
    assert "owner/name" in capsys.readouterr().err


def test_main_prints_table(monkeypatch, capsys) -> None:
    monkeypatch.setattr(release_stats, "fetch_releases", lambda repo: RELEASES)

    assert release_stats.main([]) == 0
    assert "All" in capsys.readouterr().out


def test_main_json_output(monkeypatch, capsys) -> None:
    monkeypatch.setattr(release_stats, "fetch_releases", lambda repo: RELEASES)

    assert release_stats.main(["--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["total"] == {"Windows": 140, "macOS": 12, "Linux": 7, "Other": 2}
    assert payload["releases"][0]["tag"] == "v0.2.0"


def test_main_reports_errors(monkeypatch, capsys) -> None:
    def broken(repo):
        raise release_stats.StatsError("network down")

    monkeypatch.setattr(release_stats, "fetch_releases", broken)

    assert release_stats.main([]) == 1
    assert "network down" in capsys.readouterr().err


def test_secondary_rate_limit_mentions_retry_after(monkeypatch) -> None:
    def limited(request, timeout):
        raise http_error(403, {"Retry-After": "60"})

    monkeypatch.setattr(release_stats.urllib.request, "urlopen", limited)

    with pytest.raises(release_stats.StatsError, match="60 s"):
        release_stats.fetch_releases("owner/repo")


def test_summarize_skips_drafts_and_tolerates_missing_counts() -> None:
    releases = [
        {"tag_name": "v0.3.0", "draft": True, "assets": [asset("ClickForMe-0.3.0-win64.zip", 0)]},
        {"tag_name": "v0.2.0", "assets": [{"name": "ClickForMe-0.2.0-win64.zip", "download_count": None}]},
    ]

    rows = release_stats.summarize(releases)

    assert [row.tag for row in rows] == ["v0.2.0"]
    assert rows[0].counts["Windows"] == 0
