from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


SHA_PATTERN = re.compile(r"^[0-9a-f]{40,64}$", re.IGNORECASE)
PACKAGE_PATTERN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;]+)$")


def build_snapshot(inventory: str, repository: str, run_id: str, run_attempt: str) -> dict:
    lines = inventory.splitlines()
    if not lines or not lines[0].startswith("HALOPY_DEPLOYED_SHA="):
        raise ValueError("Inventory must start with HALOPY_DEPLOYED_SHA=<commit-sha>.")

    commit_sha = lines[0].partition("=")[2].strip()
    if not SHA_PATTERN.fullmatch(commit_sha):
        raise ValueError("The deployed commit SHA is missing or malformed.")

    packages: dict[str, dict[str, str]] = {}
    for line_number, raw_line in enumerate(lines[1:], start=2):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = PACKAGE_PATTERN.fullmatch(line)
        if not match:
            raise ValueError(f"Unsupported pip freeze entry on line {line_number}: {line}")

        name, version = match.groups()
        normalized_name = re.sub(r"[-_.]+", "-", name).lower()
        if normalized_name in packages:
            raise ValueError(f"Duplicate normalized package name on line {line_number}: {name}")

        package_url = (
            f"pkg:pypi/{quote(normalized_name, safe='.-_')}@{quote(version, safe='.-_')}"
        )
        packages[normalized_name] = {
            "package_url": package_url,
            "scope": "runtime",
        }

    if not packages:
        raise ValueError("The production inventory contains no pinned packages.")

    return {
        "version": 0,
        "sha": commit_sha,
        "ref": "refs/heads/main",
        "job": {
            "id": f"{run_id}-{run_attempt}",
            "correlator": "halopy-production-runtime",
        },
        "detector": {
            "name": "HALOpy production Python inventory",
            "version": "1.0.0",
            "url": f"https://github.com/{repository}",
        },
        "scanned": datetime.now(timezone.utc).isoformat(),
        "manifests": {
            "production-runtime": {
                "name": "HALOpy production runtime",
                "resolved": packages,
            }
        },
    }


def submit_snapshot(snapshot: dict, repository: str, token: str) -> None:
    request = Request(
        f"https://api.github.com/repos/{repository}/dependency-graph/snapshots",
        data=json.dumps(snapshot).encode("utf-8"),
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2026-03-10",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            if response.status != 201:
                raise RuntimeError(f"GitHub dependency submission returned HTTP {response.status}.")
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub dependency submission failed ({error.code}): {detail}") from error
    except URLError as error:
        raise RuntimeError(f"Could not reach the GitHub dependency submission API: {error.reason}") from error


def main() -> int:
    parser = argparse.ArgumentParser(description="Submit the HALOpy production Python inventory to GitHub.")
    parser.add_argument("inventory", help="File containing the deployed SHA followed by pip freeze output.")
    args = parser.parse_args()

    repository = os.environ.get("GITHUB_REPOSITORY", "Molau/HALOpy")
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        parser.error("GITHUB_TOKEN is required.")

    try:
        with open(args.inventory, encoding="utf-8") as inventory_file:
            snapshot = build_snapshot(
                inventory_file.read(),
                repository,
                os.environ.get("GITHUB_RUN_ID", "manual"),
                os.environ.get("GITHUB_RUN_ATTEMPT", "1"),
            )
        submit_snapshot(snapshot, repository, token)
    except (OSError, ValueError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 1

    package_count = len(snapshot["manifests"]["production-runtime"]["resolved"])
    print(f"Submitted {package_count} production packages for {snapshot['sha']}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())