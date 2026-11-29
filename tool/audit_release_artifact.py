#!/usr/bin/env python3
"""Audit a CI package before it is uploaded as a GenoTV Actions artifact."""

from __future__ import annotations

import argparse
import hashlib
import http.client
import io
import json
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
import zlib
from collections.abc import Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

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
RECIPE_PATHS = (
    "packages/playback/tool",
    "packages/transport/tool",
    "packages/cast/tool",
    "packages/playback/native",
    "packages/transport/src",
    "packages/cast/native",
)
ANDROID_ONLY_RECIPE_CHANGES = frozenset(
    {
        "packages/playback/tool/build_libmpv_android.sh",
        "packages/transport/tool/build_libtorrent_android.sh",
    }
)
ANDROID_DELTA_REUSABLE_PLATFORMS = frozenset({"macos", "ios", "tvos", "windows"})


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


def sensitive_findings(name: str, data: bytes, markers: list[bytes]) -> int:
    return int(
        any(marker in data or marker.decode(errors="ignore") in name for marker in markers)
        or any(pattern.search(data) or pattern.search(name.encode()) for pattern in SECRET_MARKERS)
    )


def file_findings(name: str, path: pathlib.Path, markers: list[bytes]) -> int:
    carry = b""
    with path.open("rb") as stream:
        while chunk := stream.read(4 * 1024 * 1024):
            data = carry + chunk
            if sensitive_findings(name, data, markers):
                return 1
            carry = data[-1024:]
    return sensitive_findings(name, carry, markers)


def sha256_file(path: pathlib.Path) -> bytes:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def environment_markers() -> list[bytes]:
    markers = list(PATH_MARKERS)
    markers.extend(
        value.encode()
        for key in ("HOME", "GITHUB_WORKSPACE", "RUNNER_TEMP", "USERPROFILE")
        if (value := os.environ.get(key))
    )
    markers.extend(marker.decode().encode("utf-16le") for marker in tuple(markers))
    return markers


def audit_dmg(path: pathlib.Path) -> tuple[int, list[tuple[str, bytes]], int]:
    markers = environment_markers()
    subprocess.run(["hdiutil", "verify", "-quiet", str(path)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with tempfile.TemporaryDirectory(prefix="genotv-dmg-audit-") as temporary:
        mount = pathlib.Path(temporary) / "mount"
        mount.mkdir()
        subprocess.run(
            ["hdiutil", "attach", "-quiet", "-readonly", "-nobrowse", "-mountpoint", str(mount), str(path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            if not (mount / "Runner.app").is_dir() or not (mount / "Applications").is_symlink():
                raise RuntimeError("DMG must contain Runner.app and an Applications shortcut")
            entries = 0
            findings = 0
            plists = []
            for file in mount.rglob("*"):
                if not file.is_file():
                    continue
                name = file.relative_to(mount).as_posix()
                entries += 1
                findings += file_findings(name, file, markers)
                if name.endswith("Runner.app/Info.plist") or name.endswith("Runner.app/Contents/Info.plist"):
                    plists.append((name, file.read_bytes()))
            dmg_findings = file_findings(path.name, path, markers)
            return entries, plists, findings + dmg_findings
        finally:
            subprocess.run(["hdiutil", "detach", "-quiet", str(mount)], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def audit_installer(installer: pathlib.Path, source: pathlib.Path) -> int:
    with installer.open("rb") as package:
        if package.read(2) != b"MZ":
            raise RuntimeError("Windows installer is not a PE executable")
    markers = environment_markers()
    if file_findings(installer.name, installer, markers):
        raise RuntimeError("Windows installer contains a private path or credential marker")
    with tempfile.TemporaryDirectory(prefix="genotv-installer-audit-") as temporary:
        installed = pathlib.Path(temporary) / "installed"
        subprocess.run(
            [str(installer.resolve()), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", f"/DIR={installed}"],
            check=True,
            timeout=300,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if not (installed / "video_player.exe").is_file() or not (installed / "flutter_windows.dll").is_file():
            raise RuntimeError("Windows installer did not install the app executable and Flutter runtime")
        if not (installed / "data" / "flutter_assets").is_dir():
            raise RuntimeError("Windows installer did not install Flutter assets")
        count = 0
        for file in installed.rglob("*"):
            if not file.is_file():
                continue
            relative = file.relative_to(installed)
            if file.name.lower().startswith("unins"):
                if file_findings(relative.as_posix(), file, markers):
                    raise RuntimeError("Windows uninstaller contains a private path or credential marker")
                continue
            source_file = source / relative
            if not source_file.is_file() or sha256_file(file) != sha256_file(source_file):
                raise RuntimeError("Windows installer payload differs from the audited build directory")
            if file_findings(relative.as_posix(), file, markers):
                raise RuntimeError("Installed Windows payload contains a private path or credential marker")
            count += 1
    if count == 0:
        raise RuntimeError("Windows installer payload is empty")
    return count


def recipe_tree_sha256(revision: str | None = None, excluded: frozenset[str] = frozenset()) -> str:
    revision = revision or "HEAD"
    names = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", revision, "--", *RECIPE_PATHS],
        text=True,
    ).splitlines()
    records = []
    for name in names:
        if name in excluded:
            continue
        data = subprocess.check_output(["git", "show", f"{revision}:{name}"])
        records.append(f"{name}:{hashlib.sha256(data).hexdigest()}\n")
    return hashlib.sha256("".join(records).encode()).hexdigest()


def legacy_windows_recipe_tree_sha256(revision: str) -> str:
    with tempfile.TemporaryDirectory(prefix="genotv-windows-recipe-") as temporary:
        checkout = pathlib.Path(temporary) / "checkout"
        subprocess.run(
            ["git", "clone", "--quiet", "--shared", "--no-checkout", str(pathlib.Path.cwd()), str(checkout)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        subprocess.run(
            ["git", "-C", str(checkout), "config", "core.autocrlf", "true"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        subprocess.run(
            ["git", "-C", str(checkout), "checkout", "--quiet", "--detach", revision],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        names = subprocess.check_output(
            ["git", "-C", str(checkout), "ls-files", *RECIPE_PATHS], text=True
        ).splitlines()
        records = []
        for name in names:
            data = (checkout / name).read_bytes()
            records.append(f"{name}:{hashlib.sha256(data).hexdigest()}\n")
        return hashlib.sha256("".join(records).encode()).hexdigest()


def ensure_git_commit(revision: str) -> None:
    try:
        subprocess.run(
            ["git", "cat-file", "-e", f"{revision}^{{commit}}"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except subprocess.CalledProcessError:
        subprocess.run(
            ["git", "fetch", "--no-tags", "origin", revision],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def verify_android_recipe_delta(platform: str, source_commit: str, producer_tree: str) -> None:
    if platform not in ANDROID_DELTA_REUSABLE_PLATFORMS:
        raise RuntimeError("platform is not eligible for Android-only recipe compatibility")
    ensure_git_commit(source_commit)
    source_tree = recipe_tree_sha256(source_commit)
    if producer_tree != source_tree and not (
        platform == "windows" and legacy_windows_recipe_tree_sha256(source_commit) == producer_tree
    ):
        raise RuntimeError("producer recipe tree does not match its source commit")
    current_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if source_tree == recipe_tree_sha256(current_commit):
        return
    changed = subprocess.check_output(
        ["git", "diff", "--name-only", "--no-renames", source_commit, current_commit, "--", *RECIPE_PATHS],
        text=True,
    ).splitlines()
    if not changed or not set(changed).issubset(ANDROID_ONLY_RECIPE_CHANGES):
        raise RuntimeError("recipe changes exceed the verified Android-only allowlist")
    if recipe_tree_sha256(source_commit, ANDROID_ONLY_RECIPE_CHANGES) != recipe_tree_sha256(
        excluded=ANDROID_ONLY_RECIPE_CHANGES
    ):
        raise RuntimeError("target platform recipe inputs changed since the producer run")


def verify_native(
    path: pathlib.Path,
    platform: str,
    label: str,
    source_commit: str,
    allow_android_recipe_delta: bool = False,
) -> None:
    checksum = pathlib.Path(str(path) + ".sha256")
    expected_archive_hash = checksum.read_text().split()[0]
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected_archive_hash:
        raise RuntimeError("native artifact archive checksum mismatch")
    with tarfile.open(path, "r:gz") as archive:
        manifest_member = archive.extractfile("MANIFEST.json")
        if manifest_member is None:
            raise RuntimeError("native artifact manifest is missing")
        manifest = json.load(manifest_member)
        if manifest.get("platform") != platform or manifest.get("label") != label:
            raise RuntimeError("native artifact provenance does not match this workflow run")
        manifest_commit = manifest.get("source_commit", "")
        if source_commit and manifest_commit != source_commit:
            raise RuntimeError("native artifact source commit does not match its producer run")
        if not source_commit and platform == "windows" and re.fullmatch(r"[0-9a-f]{40}", manifest_commit):
            source_commit = manifest_commit
        producer_tree = manifest.get("recipe_tree_sha256")
        if producer_tree != recipe_tree_sha256():
            if not source_commit:
                raise RuntimeError("native artifact recipe tree does not match this checkout")
            if not allow_android_recipe_delta:
                ensure_git_commit(source_commit)
                if not (
                    platform == "windows"
                    and producer_tree == legacy_windows_recipe_tree_sha256(source_commit)
                    and recipe_tree_sha256(source_commit) == recipe_tree_sha256()
                ):
                    raise RuntimeError("native artifact recipe tree does not match this checkout")
                verify_android_recipe_delta(platform, source_commit, producer_tree)
                if source_commit != subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip():
                    raise RuntimeError("native artifact recipe tree does not match this checkout")
            else:
                verify_android_recipe_delta(platform, source_commit, producer_tree)
        files = manifest.get("files")
        if not isinstance(files, dict) or not files:
            raise RuntimeError("native artifact file manifest is empty")
        for name, expected_hash in files.items():
            member = archive.extractfile(name)
            if member is None or hashlib.sha256(member.read()).hexdigest() != expected_hash:
                raise RuntimeError("native artifact staged-file checksum mismatch")


def write_hit(value: bool) -> None:
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with pathlib.Path(output).open("a", encoding="utf-8") as stream:
            stream.write(f"hit={'true' if value else 'false'}\n")


class NativeReuseFailure(RuntimeError):
    def __init__(self, stage: str, reason: str):
        self.stage = stage
        self.reason = reason
        super().__init__(f"{stage}: {reason}")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _github_get(url: str, token: str, stage: str):
    request = Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        return build_opener(_NoRedirect).open(request, timeout=60)
    except HTTPError as error:
        if error.code not in {301, 302, 303, 307, 308}:
            raise NativeReuseFailure(stage, f"HTTP {error.code} ({_http_status_reason(error.code)})") from None
        location = error.headers.get("Location", "")
        error.close()
        redirect = urlsplit(location)
        host = (redirect.hostname or "").lower()
        if redirect.scheme != "https" or not (
            host.endswith(".blob.core.windows.net") or host.endswith(".githubusercontent.com")
        ):
            raise NativeReuseFailure(stage, "redirect destination rejected") from None
        try:
            return urlopen(Request(location), timeout=120)
        except HTTPError as redirect_error:
            raise NativeReuseFailure(stage, f"signed download HTTP {redirect_error.code}") from None
        except (URLError, TimeoutError, OSError):
            raise NativeReuseFailure(stage, "signed download network error") from None
    except (URLError, TimeoutError, OSError):
        raise NativeReuseFailure(stage, "network error") from None


def _http_status_reason(status: int) -> str:
    return {
        401: "token missing or invalid",
        403: "actions:read permission or rate limit",
        404: "not found or not accessible",
    }.get(status, "request rejected")


def _github_json(url: str, token: str, stage: str) -> dict:
    try:
        with _github_get(url, token, stage) as response:
            value = json.loads(response.read())
    except NativeReuseFailure:
        raise
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise NativeReuseFailure(stage, "invalid API response") from None
    if not isinstance(value, dict):
        raise NativeReuseFailure(stage, "invalid API response")
    return value


def _extract_native_artifact(
    response,
    directory: pathlib.Path,
    platform: str,
    expected_digest: str = "",
) -> pathlib.Path:
    archive_name = f"GenoTV-native-{platform}.tar.gz"
    expected_names = {archive_name, archive_name + ".sha256"}
    seen = set()
    try:
        payload = response.read()
    except http.client.IncompleteRead:
        raise NativeReuseFailure("artifact download", "incomplete response") from None
    except (http.client.HTTPException, OSError):
        raise NativeReuseFailure("artifact download", "network error") from None
    try:
        if expected_digest.startswith("sha256:") and hashlib.sha256(payload).hexdigest() != expected_digest[7:]:
            raise NativeReuseFailure("artifact download", "GitHub artifact digest mismatch")
        with zipfile.ZipFile(io.BytesIO(payload)) as artifact:
            for info in artifact.infolist():
                name = info.filename
                mode = info.external_attr >> 16
                if (
                    info.is_dir()
                    or name not in expected_names
                    or name in seen
                    or stat.S_ISLNK(mode)
                    or info.file_size > 512 * 1024 * 1024
                ):
                    raise NativeReuseFailure("artifact extraction", "unexpected archive entry")
                seen.add(name)
                (directory / name).write_bytes(artifact.read(info))
    except NativeReuseFailure:
        raise
    except http.client.IncompleteRead:
        raise NativeReuseFailure("artifact download", "incomplete response") from None
    except (zipfile.BadZipFile, OSError, RuntimeError, zlib.error):
        raise NativeReuseFailure("artifact extraction", "invalid artifact archive") from None
    if seen != expected_names:
        raise NativeReuseFailure("artifact extraction", "required archive files missing")
    return directory / archive_name


def reuse_native(
    run_id: str,
    platform: str,
    label: str,
    branch: str,
    repository: str,
    require_reuse: bool = False,
) -> bool:
    def unavailable(reason: str) -> bool:
        write_hit(False)
        if require_reuse:
            print(f"Required native reuse failed ({reason}).", file=sys.stderr)
            return False
        print(f"Native reuse unavailable ({reason}); {platform} will build from source.")
        return True

    if not run_id:
        return unavailable("input: producer run id missing")
    if not re.fullmatch(r"[0-9]+", run_id):
        return unavailable("input: producer run id invalid")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        return unavailable("input: repository invalid")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", label):
        return unavailable("input: artifact label invalid")
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        return unavailable("authentication: token missing; workflow requires actions:read")
    job_names = {
        "macos": "macos",
        "ios": "apple-mobile (ios)",
        "tvos": "apple-mobile (tvos)",
        "android": "android",
        "windows": "windows",
    }
    temporary = pathlib.Path(os.environ.get("RUNNER_TEMP", ".")) / "native-artifact-reuse"
    try:
        api = "https://api.github.com/repos/" + repository
        run = _github_json(f"{api}/actions/runs/{run_id}", token, "run lookup")
        run_id_value = int(run_id)
        if run.get("id") != run_id_value:
            return unavailable("run validation: id mismatch")
        if run.get("head_branch") != branch:
            return unavailable("run validation: ref mismatch")
        if run.get("event") != "workflow_dispatch":
            return unavailable("run validation: dispatch event mismatch")
        if run.get("path") != ".github/workflows/release.yml":
            return unavailable("run validation: workflow path mismatch")
        source_commit = run.get("head_sha", "")
        if not isinstance(source_commit, str) or not re.fullmatch(r"[0-9a-f]{40}", source_commit):
            return unavailable("run validation: source commit invalid")
        jobs = _github_json(f"{api}/actions/runs/{run_id}/jobs?per_page=100", token, "job inventory")
        job = next((item for item in jobs.get("jobs", []) if item.get("name") == job_names[platform]), None)
        if (
            not job
            or job.get("conclusion") != "success"
            or job.get("run_id") != run_id_value
            or job.get("head_sha") != source_commit
        ):
            return unavailable("job validation: platform producer not successful")
        artifact_name = f"GenoTV-native-{platform}-{label}"
        inventory = _github_json(f"{api}/actions/runs/{run_id}/artifacts?per_page=100", token, "artifact inventory")
        artifact = next((item for item in inventory.get("artifacts", []) if item.get("name") == artifact_name), None)
        if not artifact:
            return unavailable("artifact inventory: matching artifact not found")
        if artifact.get("expired"):
            return unavailable("artifact inventory: matching artifact expired")
        artifact_run = artifact.get("workflow_run") or {}
        if (
            artifact_run.get("id") != run_id_value
            or artifact_run.get("head_sha") != source_commit
            or artifact_run.get("head_branch") != branch
        ):
            return unavailable("artifact validation: run provenance mismatch")
        artifact_id = artifact.get("id")
        if not isinstance(artifact_id, int):
            return unavailable("artifact validation: id invalid")
        digest = artifact.get("digest") or ""
        if not isinstance(digest, str):
            return unavailable("artifact validation: digest metadata invalid")
        shutil.rmtree(temporary, ignore_errors=True)
        temporary.mkdir(parents=True)
        artifact_url = f"{api}/actions/artifacts/{artifact_id}/zip"
        for attempt in range(3):
            try:
                with _github_get(artifact_url, token, "artifact download") as response:
                    archive = _extract_native_artifact(
                        response, temporary, platform, digest
                    )
                break
            except NativeReuseFailure as error:
                retryable = error.stage == "artifact download" and (
                    error.reason in {"incomplete response", "network error", "signed download network error"}
                    or error.reason.startswith("signed download HTTP 5")
                )
                if not retryable or attempt == 2:
                    raise
                shutil.rmtree(temporary, ignore_errors=True)
                temporary.mkdir(parents=True)
                time.sleep(attempt + 1)
        try:
            verify_native(
                archive,
                platform,
                label,
                source_commit,
                allow_android_recipe_delta=True,
            )
        except RuntimeError as error:
            return unavailable(f"native artifact validation: {error}")
        shutil.copy2(archive, pathlib.Path.cwd() / archive.name)
        shutil.copy2(pathlib.Path(str(archive) + ".sha256"), pathlib.Path.cwd() / f"{archive.name}.sha256")
        print(f"Reused {platform} native artifact (run={run_id}, job=success, artifact=verified).")
        write_hit(True)
        return True
    except NativeReuseFailure as error:
        shutil.rmtree(temporary, ignore_errors=True)
        return unavailable(str(error))
    except subprocess.CalledProcessError:
        shutil.rmtree(temporary, ignore_errors=True)
        return unavailable("checkout/history validation: Git command failed")
    except (RuntimeError, OSError, subprocess.SubprocessError):
        shutil.rmtree(temporary, ignore_errors=True)
        return unavailable("artifact verification: failed")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--platform",
        choices=(*APP_IDS, "windows", "android-phone", "android-tv-64", "android-tv-32", "macos-dmg", "windows-installer"),
        required=True,
    )
    parser.add_argument("--verify-native", action="store_true")
    parser.add_argument("--reuse-native", action="store_true")
    parser.add_argument("--label", default="")
    parser.add_argument("--source-commit", default="")
    parser.add_argument("--source-directory", type=pathlib.Path)
    parser.add_argument("--native-run-id", default="")
    parser.add_argument("--require-reuse", action="store_true")
    parser.add_argument("artifact", type=pathlib.Path, nargs="?")
    args = parser.parse_args()
    if args.reuse_native:
        if args.require_reuse and args.platform != "windows":
            parser.error("--require-reuse is only supported for the Windows native producer")
        return 0 if reuse_native(
            args.native_run_id,
            args.platform,
            args.label,
            os.environ.get("GITHUB_REF_NAME", ""),
            os.environ.get("GITHUB_REPOSITORY", ""),
            args.require_reuse,
        ) else 1
    if not args.artifact:
        parser.error("artifact path is required")
    if not args.artifact.is_file():
        parser.error("artifact path does not exist")
    try:
        app_platform = "android" if args.platform.startswith("android-") else args.platform
        if args.verify_native:
            verify_native(args.artifact, args.platform, args.label, args.source_commit)
            print(f"Native artifact restore passed: platform={args.platform}, provenance=matched")
            return 0
        if args.platform == "macos-dmg":
            entries, plists, findings = audit_dmg(args.artifact)
            if not entries or findings:
                raise RuntimeError(f"DMG audit failed for {findings} entries")
            check_apple("macos", plists)
            print(f"Package audit passed: platform=macos-dmg, entries={entries}, personal_path_findings=0")
            print("Apple package status: unsigned; owner signing is required for installation/distribution")
            return 0
        if args.platform == "windows-installer":
            if not args.source_directory or not args.source_directory.is_dir():
                parser.error("--source-directory is required for windows-installer audits")
            entries = audit_installer(args.artifact, args.source_directory)
            print(f"Package audit passed: platform=windows-installer, installed_entries={entries}, personal_path_findings=0")
            print("Windows installer status: unsigned; no publisher certificate is attached")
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
    except (OSError, zipfile.BadZipFile, RuntimeError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        print(f"Package audit failed: {error}", file=sys.stderr)
        return 1
    print(f"Package audit passed: platform={app_platform}, entries={entries}, personal_path_findings=0")
    if app_platform in {"ios", "macos", "tvos"}:
        print("Apple package status: unsigned; owner signing is required for installation/distribution")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
