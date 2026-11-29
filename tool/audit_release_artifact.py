#!/usr/bin/env python3
"""Audit a CI package before it is uploaded as a GenoTV Actions artifact."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tarfile
import zipfile
from collections.abc import Iterator

import plistlib


PATH_MARKERS = (b"/Users/", b"/home/runner/", b"/_work/", b"C:\\Users\\")
SECRET_MARKERS = (
    re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(rb"\bgh[pousr]_[A-Za-z0-9_]{30,}\b"),
    re.compile(rb"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(rb"(?i)bearer\s+[A-Za-z0-9._~+/-]{24,}"),
)
APP_IDS = {
    "android": "com.genotv.video_player",
    "ios": "com.genotv.videoplayer",
    "macos": "com.genotv.videoplayer",
    "tvos": "com.genotv.videoplayer",
}


def members(archive: zipfile.ZipFile, prefix: str = "", depth: int = 0) -> Iterator[tuple[str, bytes]]:
    if depth > 4:
        return
    for info in archive.infolist():
        if info.is_dir():
            continue
        name = f"{prefix}{info.filename}"
        data = archive.read(info)
        yield name, data
        if data.startswith(b"PK\x03\x04"):
            try:
                import io

                with zipfile.ZipFile(io.BytesIO(data)) as nested:
                    yield from members(nested, name + "!", depth + 1)
            except zipfile.BadZipFile:
                continue


def locate_tool(name: str) -> str:
    sdk = pathlib.Path(os.environ.get("ANDROID_HOME", "/nonexistent"))
    matches = sorted(sdk.glob(f"build-tools/*/{name}"), reverse=True)
    if not matches:
        raise RuntimeError(f"Android SDK {name} tool unavailable")
    return str(matches[0])


def check_android(path: pathlib.Path) -> None:
    aapt = locate_tool("aapt")
    badging = subprocess.check_output([aapt, "dump", "badging", str(path)], text=True, stderr=subprocess.DEVNULL)
    match = re.search(r"^package: name='([^']+)'", badging, re.MULTILINE)
    if not match or match.group(1) != APP_IDS["android"]:
        raise RuntimeError("Android package identifier did not match the GenoTV namespace")
    apksigner = locate_tool("apksigner")
    signing = subprocess.check_output([apksigner, "verify", "--print-certs", str(path)], text=True, stderr=subprocess.DEVNULL)
    if "CN=GenoTV CI Ephemeral" not in signing:
        raise RuntimeError("Android package was not signed with the temporary neutral CI certificate")


def check_apple(platform: str, payload: list[tuple[str, bytes]]) -> None:
    candidates = [
        (name, data)
        for name, data in payload
        if name.endswith("Runner.app/Info.plist") or name.endswith("Runner.app/Contents/Info.plist")
    ]
    if not candidates:
        raise RuntimeError("Apple app Info.plist was not found in the package")
    expected = APP_IDS[platform]
    matches = 0
    for _, data in candidates:
        try:
            info = plistlib.loads(data)
        except (ValueError, plistlib.InvalidFileException):
            continue
        if info.get("CFBundleIdentifier") == expected:
            matches += 1
            version = str(info.get("CFBundleShortVersionString", ""))
            if not re.fullmatch(r"\d+(?:\.\d+){1,2}", version):
                raise RuntimeError("Apple bundle version is not numeric")
    if matches != 1:
        raise RuntimeError("Apple bundle identifier did not match exactly one GenoTV app bundle")


def verify_native(path: pathlib.Path, platform: str, label: str, source_commit: str) -> None:
    checksum = pathlib.Path(str(path) + ".sha256")
    expected_archive_hash = checksum.read_text().split()[0]
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected_archive_hash:
        raise RuntimeError("native artifact archive checksum mismatch")
    with tarfile.open(path, "r:gz") as archive:
        manifest_member = archive.extractfile("MANIFEST.json")
        if manifest_member is None:
            raise RuntimeError("native artifact manifest is missing")
        manifest = json.load(manifest_member)
        if (manifest.get("platform"), manifest.get("label"), manifest.get("source_commit")) != (
            platform,
            label,
            source_commit,
        ):
            raise RuntimeError("native artifact provenance does not match this workflow run")
        files = manifest.get("files")
        if not isinstance(files, dict) or not files:
            raise RuntimeError("native artifact file manifest is empty")
        for name, expected_hash in files.items():
            member = archive.extractfile(name)
            if member is None or hashlib.sha256(member.read()).hexdigest() != expected_hash:
                raise RuntimeError("native artifact staged-file checksum mismatch")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--platform",
        choices=(*APP_IDS, "windows", "android-phone", "android-tv-64", "android-tv-32"),
        required=True,
    )
    parser.add_argument("--verify-native", action="store_true")
    parser.add_argument("--label", default="")
    parser.add_argument("--source-commit", default="")
    parser.add_argument("artifact", type=pathlib.Path)
    args = parser.parse_args()
    if not args.artifact.is_file():
        parser.error("artifact path does not exist")
    try:
        app_platform = "android" if args.platform.startswith("android-") else args.platform
        if args.verify_native:
            verify_native(args.artifact, args.platform, args.label, args.source_commit)
            print(f"Native artifact restore passed: platform={args.platform}, provenance=matched")
            return 0
        with zipfile.ZipFile(args.artifact) as archive:
            apple_plists = []
            has_profile = False
            entries = 0
            findings = 0
            markers = list(PATH_MARKERS)
            markers.extend(
                value.encode()
                for key in ("HOME", "GITHUB_WORKSPACE", "RUNNER_TEMP", "USERPROFILE")
                if (value := os.environ.get(key))
            )
            markers.extend(marker.decode().encode("utf-16le") for marker in tuple(markers))
            for name, data in members(archive):
                entries += 1
                findings += any(marker in data for marker in markers)
                findings += any(marker.decode(errors="ignore").encode() in name.encode() for marker in markers)
                findings += any(pattern.search(data) is not None for pattern in SECRET_MARKERS)
                if app_platform in {"ios", "macos", "tvos"} and (
                    name.endswith("Runner.app/Info.plist")
                    or name.endswith("Runner.app/Contents/Info.plist")
                ):
                    apple_plists.append((name, data))
                has_profile |= name.endswith("embedded.mobileprovision")
        if not entries:
            raise RuntimeError("package is empty")
        if findings:
            raise RuntimeError(f"personal or absolute build path marker found in {findings} package entries")
        if app_platform == "android":
            check_android(args.artifact)
        elif app_platform in {"ios", "macos", "tvos"}:
            check_apple(app_platform, apple_plists)
            if has_profile:
                raise RuntimeError("Unsigned Apple test package unexpectedly contains a provisioning profile")
    except (OSError, zipfile.BadZipFile, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Package audit failed: {error}", file=sys.stderr)
        return 1
    print(f"Package audit passed: platform={app_platform}, entries={entries}, personal_path_findings=0")
    if app_platform in {"ios", "macos", "tvos"}:
        print("Apple package status: unsigned; owner signing is required for installation/distribution")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
