#!/usr/bin/env python3
"""Convert an XAPK archive to an installable APK.

XAPK files are ZIP archives that usually contain either one APK, multiple
split APKs, OBB assets, or a mix of these. A single APK can be extracted as-is.
Split APKs need a real merge step because Android resources, split manifest
metadata, native libraries, and signatures must be rewritten.
"""

from __future__ import annotations

import argparse
import json
import shlex
import shutil
import stat
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable


ProgressCallback = Callable[[str], None]


class XapkError(Exception):
    """Raised when an XAPK cannot be converted or extracted."""


@dataclass(frozen=True)
class ConversionResult:
    mode: str
    output: Path
    apk_files: list[Path]
    obb_files: list[Path]
    scripts: list[Path]
    warnings: list[str]


def normalize_zip_name(name: str) -> PurePosixPath:
    return PurePosixPath(name.replace("\\", "/"))


def is_noise_entry(name: str) -> bool:
    path = normalize_zip_name(name)
    return any(part in {"", ".", "__MACOSX"} for part in path.parts)


def is_apk_entry(name: str) -> bool:
    path = normalize_zip_name(name)
    return path.suffix.lower() == ".apk" and not is_noise_entry(name)


def is_obb_entry(name: str) -> bool:
    path = normalize_zip_name(name)
    return path.suffix.lower() == ".obb" and not is_noise_entry(name)


def safe_join(root: Path, zip_name: str) -> Path:
    parts = normalize_zip_name(zip_name).parts
    if any(part in {"", ".", ".."} for part in parts):
        raise XapkError(f"Unsafe archive path: {zip_name}")

    target = root.joinpath(*parts).resolve()
    root_resolved = root.resolve()
    try:
        target.relative_to(root_resolved)
    except ValueError as exc:
        raise XapkError(f"Unsafe archive path: {zip_name}") from exc
    return target


def read_xapk_manifest(archive: zipfile.ZipFile) -> dict:
    candidates = ["manifest.json", "xapk.json"]
    for candidate in candidates:
        try:
            with archive.open(candidate) as file:
                return json.load(file)
        except KeyError:
            continue
        except json.JSONDecodeError as exc:
            raise XapkError(f"Invalid {candidate}: {exc}") from exc
    return {}


def choose_apk_output_name(xapk_path: Path, apk_entry: str, keep_name: bool) -> str:
    if keep_name:
        return normalize_zip_name(apk_entry).name
    return f"{xapk_path.stem}.apk"


def extract_member(archive: zipfile.ZipFile, member: str, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    with archive.open(member) as source, target.open("wb") as destination:
        destination.write(source.read())
    return target


def default_output_apk(xapk_path: Path, output: Path | None) -> Path:
    if output is None:
        return xapk_path.with_suffix(".apk")
    if output.exists() and output.is_dir():
        return output / f"{xapk_path.stem}.apk"
    return output


def quote_posix(path: str) -> str:
    return shlex.quote(path.replace("\\", "/"))


def write_install_scripts(
    output_dir: Path,
    apk_files: Iterable[Path],
    obb_files: Iterable[Path],
    package_name: str | None,
) -> list[Path]:
    apk_files = list(apk_files)
    obb_files = list(obb_files)
    scripts: list[Path] = []

    rel_apks_posix = [file.relative_to(output_dir).as_posix() for file in apk_files]
    rel_apks_ps = [str(file.relative_to(output_dir)) for file in apk_files]

    install_sh = output_dir / "install.sh"
    install_sh.write_text(
        "#!/usr/bin/env sh\n"
        "set -eu\n\n"
        f"adb install-multiple {' '.join(quote_posix(path) for path in rel_apks_posix)}\n",
        encoding="utf-8",
    )
    install_sh.chmod(install_sh.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    scripts.append(install_sh)

    install_ps1 = output_dir / "install.ps1"
    ps_apks = " ".join(f'"{path}"' for path in rel_apks_ps)
    install_ps1.write_text(
        "$ErrorActionPreference = 'Stop'\n\n"
        f"adb install-multiple {ps_apks}\n",
        encoding="utf-8",
    )
    scripts.append(install_ps1)

    if obb_files and package_name:
        rel_obbs_posix = [file.relative_to(output_dir).as_posix() for file in obb_files]
        push_sh = output_dir / "push-obb.sh"
        push_sh.write_text(
            "#!/usr/bin/env sh\n"
            "set -eu\n\n"
            f"adb shell mkdir -p {quote_posix('/sdcard/Android/obb/' + package_name)}\n"
            + "".join(
                f"adb push {quote_posix(path)} {quote_posix('/sdcard/Android/obb/' + package_name + '/')}\n"
                for path in rel_obbs_posix
            ),
            encoding="utf-8",
        )
        push_sh.chmod(push_sh.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        scripts.append(push_sh)

        push_ps1 = output_dir / "push-obb.ps1"
        rel_obbs_ps = [str(file.relative_to(output_dir)) for file in obb_files]
        push_ps1.write_text(
            "$ErrorActionPreference = 'Stop'\n\n"
            f'adb shell mkdir -p "/sdcard/Android/obb/{package_name}"\n'
            + "".join(
                f'adb push "{path}" "/sdcard/Android/obb/{package_name}/"\n'
                for path in rel_obbs_ps
            ),
            encoding="utf-8",
        )
        scripts.append(push_ps1)

    return scripts


def prepare_output_path(path: Path, force: bool) -> None:
    if path.exists() and not force:
        raise XapkError(f"Output already exists: {path}. Use --force to overwrite.")
    if path.is_file():
        path.unlink()


def find_apkeditor_jar(explicit_path: Path | None) -> Path | None:
    if explicit_path is not None:
        return explicit_path

    candidates: list[Path] = []
    env_path = os_environ("APKEDITOR_JAR")
    if env_path:
        candidates.append(Path(env_path))

    script_dir = Path(__file__).resolve().parent
    cwd = Path.cwd()
    candidates.extend(
        [
            cwd / "APKEditor.jar",
            cwd / "tools" / "APKEditor.jar",
            script_dir / "APKEditor.jar",
            script_dir / "tools" / "APKEditor.jar",
        ]
    )
    candidates.extend(sorted((cwd / "tools").glob("APKEditor*.jar")) if (cwd / "tools").is_dir() else [])
    candidates.extend(sorted(cwd.glob("APKEditor*.jar")))

    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return None


def fetch_latest_release_asset(repo: str, suffix: str) -> tuple[str, str]:
    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    request = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "xapk2apk",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        release = json.loads(response.read().decode("utf-8"))

    for asset in release.get("assets", []):
        name = asset.get("name", "")
        download_url = asset.get("browser_download_url")
        if name.lower().endswith(suffix.lower()) and download_url:
            return name, download_url

    raise XapkError(f"Could not find a {suffix} asset in the latest {repo} GitHub release.")


def report(progress: ProgressCallback | None, message: str) -> None:
    if progress is not None:
        progress(message)


def download_github_asset(repo: str, suffix: str, tools_dir: Path, progress: ProgressCallback | None = None) -> Path:
    report(progress, f"Checking latest {repo} release")
    try:
        asset_name, download_url = fetch_latest_release_asset(repo, suffix)
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        raise XapkError(f"Could not check {repo} latest release: {exc}") from exc

    tools_dir.mkdir(parents=True, exist_ok=True)
    target = tools_dir / asset_name
    temp_target = target.with_suffix(target.suffix + ".download")

    report(progress, f"Downloading {asset_name}")
    request = urllib.request.Request(download_url, headers={"User-Agent": "xapk2apk"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response, temp_target.open("wb") as file:
            shutil.copyfileobj(response, file)
    except (OSError, urllib.error.URLError) as exc:
        temp_target.unlink(missing_ok=True)
        raise XapkError(f"Could not download {repo} from GitHub: {exc}") from exc

    if target.exists():
        target.unlink()
    temp_target.replace(target)
    report(progress, f"Saved helper jar: {target}")
    return target.resolve()


def download_apkeditor_jar(tools_dir: Path, progress: ProgressCallback | None = None) -> Path:
    return download_github_asset("REAndroid/APKEditor", ".jar", tools_dir, progress)


def get_apkeditor_jar(
    explicit_path: Path | None,
    *,
    auto_download: bool,
    progress: ProgressCallback | None = None,
) -> Path:
    # Local tools always win. Do not check GitHub for newer versions when a jar exists.
    resolved = find_apkeditor_jar(explicit_path)
    if resolved is not None:
        report(progress, f"Using APKEditor: {resolved} (download skipped)")
        return resolved

    if not auto_download:
        raise XapkError(
            "This XAPK contains split APKs and must be merged with APKEditor to create one standalone APK. "
            "Place APKEditor.jar at .\\tools\\APKEditor.jar, pass --apkeditor C:\\path\\APKEditor.jar, "
            "or omit --no-download to let the tool download it automatically."
        )

    script_dir = Path(__file__).resolve().parent
    return download_apkeditor_jar(script_dir / "tools", progress)


def find_uber_apk_signer_jar(explicit_path: Path | None) -> Path | None:
    if explicit_path is not None:
        return explicit_path

    candidates: list[Path] = []
    env_path = os_environ("UBER_APK_SIGNER_JAR")
    if env_path:
        candidates.append(Path(env_path))

    script_dir = Path(__file__).resolve().parent
    cwd = Path.cwd()
    candidates.extend(
        [
            cwd / "uber-apk-signer.jar",
            cwd / "tools" / "uber-apk-signer.jar",
            script_dir / "uber-apk-signer.jar",
            script_dir / "tools" / "uber-apk-signer.jar",
        ]
    )
    candidates.extend(sorted((cwd / "tools").glob("uber-apk-signer*.jar")) if (cwd / "tools").is_dir() else [])
    candidates.extend(sorted(cwd.glob("uber-apk-signer*.jar")))

    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return None


def download_uber_apk_signer_jar(tools_dir: Path, progress: ProgressCallback | None = None) -> Path:
    return download_github_asset("patrickfav/uber-apk-signer", ".jar", tools_dir, progress)


def get_uber_apk_signer_jar(
    explicit_path: Path | None,
    *,
    auto_download: bool,
    progress: ProgressCallback | None = None,
) -> Path:
    # Local tools always win. Do not check GitHub for newer versions when a jar exists.
    resolved = find_uber_apk_signer_jar(explicit_path)
    if resolved is not None:
        report(progress, f"Using signer: {resolved} (download skipped)")
        return resolved

    if not auto_download:
        raise XapkError(
            "Merged APKs must be re-signed before Android can install them. "
            "Place uber-apk-signer.jar at .\\tools\\uber-apk-signer.jar, pass --signer C:\\path\\uber-apk-signer.jar, "
            "or omit --no-download to let the tool download it automatically."
        )

    script_dir = Path(__file__).resolve().parent
    return download_uber_apk_signer_jar(script_dir / "tools", progress)


def os_environ(name: str) -> str | None:
    # Kept tiny to make environment lookup easy to patch in tests.
    import os

    return os.environ.get(name)


def ensure_java(java_bin: str) -> None:
    if shutil.which(java_bin) is None:
        raise XapkError(
            f"Java runtime not found: {java_bin}. Install Java 17+ or pass --java with the java executable."
        )


def run_apkeditor_merge(
    *,
    xapk_path: Path,
    output_apk: Path,
    apkeditor_jar: Path,
    java_bin: str,
    force: bool,
    clean_meta: bool,
    extract_native_libs: str | None,
    progress: ProgressCallback | None = None,
) -> None:
    if not apkeditor_jar.is_file():
        raise XapkError(f"APKEditor jar not found: {apkeditor_jar}")

    ensure_java(java_bin)
    output_apk.parent.mkdir(parents=True, exist_ok=True)

    command = [
        java_bin,
        "-jar",
        str(apkeditor_jar),
        "m",
        "-i",
        str(xapk_path),
        "-o",
        str(output_apk),
    ]
    if force:
        command.append("-f")
    if clean_meta:
        command.append("-clean-meta")
    if extract_native_libs is not None:
        command.extend(["-extractNativeLibs", extract_native_libs])

    report(progress, "Merging split APKs")
    completed = subprocess.run(command, text=True, capture_output=True)
    if completed.returncode != 0:
        details = (completed.stderr or completed.stdout).strip()
        if details:
            raise XapkError(f"APKEditor merge failed:\n{details}")
        raise XapkError("APKEditor merge failed without output.")

    if not output_apk.is_file():
        raise XapkError(f"APKEditor did not create the expected APK: {output_apk}")
    report(progress, f"Merged APK written: {output_apk}")


def run_uber_apk_signer(
    *,
    apk_path: Path,
    signer_jar: Path,
    java_bin: str,
    progress: ProgressCallback | None = None,
) -> None:
    if not signer_jar.is_file():
        raise XapkError(f"uber-apk-signer jar not found: {signer_jar}")

    ensure_java(java_bin)
    command = [
        java_bin,
        "-jar",
        str(signer_jar),
        "--apks",
        str(apk_path),
        "--overwrite",
        "--allowResign",
    ]
    report(progress, "Re-signing merged APK")
    completed = subprocess.run(command, text=True, capture_output=True)
    if completed.returncode != 0:
        details = (completed.stderr or completed.stdout).strip()
        if details:
            raise XapkError(f"APK signing failed:\n{details}")
        raise XapkError("APK signing failed without output.")

    if not apk_path.is_file():
        raise XapkError(f"APK signing did not leave the expected APK in place: {apk_path}")

    apk_path.with_suffix(apk_path.suffix + ".idsig").unlink(missing_ok=True)
    report(progress, "Signature verified by signer")


def extract_split_set(
    archive: zipfile.ZipFile,
    output_dir: Path,
    apk_entries: list[str],
    obb_entries: list[str],
    package_name: str | None,
    *,
    force: bool,
    warnings: list[str] | None = None,
    progress: ProgressCallback | None = None,
) -> ConversionResult:
    if output_dir.exists() and not output_dir.is_dir():
        raise XapkError(f"Output must be a directory for split APKs: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    report(progress, f"Extracting split APK set to: {output_dir}")

    apk_files: list[Path] = []
    for entry in apk_entries:
        target = safe_join(output_dir, f"apks/{normalize_zip_name(entry).name}")
        if target.exists() and not force:
            raise XapkError(f"Output already exists: {target}. Use --force to overwrite.")
        apk_files.append(extract_member(archive, entry, target))

    obb_files: list[Path] = []
    for entry in obb_entries:
        obb_path = normalize_zip_name(entry)
        target = safe_join(output_dir, f"obb/{obb_path.name}")
        if target.exists() and not force:
            raise XapkError(f"Output already exists: {target}. Use --force to overwrite.")
        obb_files.append(extract_member(archive, entry, target))

    scripts = write_install_scripts(output_dir, apk_files, obb_files, package_name)
    report(progress, f"Extracted {len(apk_files)} APK file(s)")
    return ConversionResult("split-apk", output_dir, apk_files, obb_files, scripts, warnings or [])


def convert_xapk(
    xapk_path: Path,
    output: Path | None = None,
    *,
    force: bool = False,
    keep_name: bool = False,
    merge_splits: bool = True,
    apkeditor_jar: Path | None = None,
    signer_jar: Path | None = None,
    auto_download_apkeditor: bool = True,
    resign_merged_apk: bool = True,
    java_bin: str = "java",
    clean_meta: bool = False,
    extract_native_libs: str | None = None,
    progress: ProgressCallback | None = None,
) -> ConversionResult:
    xapk_path = xapk_path.resolve()
    report(progress, f"Input XAPK: {xapk_path}")
    if not xapk_path.is_file():
        raise XapkError(f"XAPK file not found: {xapk_path}")

    if not zipfile.is_zipfile(xapk_path):
        raise XapkError(f"Not a valid XAPK/ZIP archive: {xapk_path}")

    with zipfile.ZipFile(xapk_path) as archive:
        apk_entries = sorted(name for name in archive.namelist() if is_apk_entry(name))
        obb_entries = sorted(name for name in archive.namelist() if is_obb_entry(name))
        manifest = read_xapk_manifest(archive)
        package_name = manifest.get("package_name") or manifest.get("packageName")
        warnings: list[str] = []
        report(progress, f"Found {len(apk_entries)} APK file(s), {len(obb_entries)} OBB file(s)")

        if not apk_entries:
            raise XapkError("No APK files found inside the XAPK.")

        if obb_entries:
            warnings.append(
                "This XAPK contains OBB files. They cannot usually be embedded into a normal APK without "
                "changing the app code, so the converted APK may still need external game data."
            )

        if len(apk_entries) == 1:
            output_path = output or xapk_path.with_suffix(".apk")
            if output_path.exists() and output_path.is_dir():
                output_path = output_path / choose_apk_output_name(xapk_path, apk_entries[0], keep_name)
            report(progress, f"Single APK detected; extracting to: {output_path}")
            prepare_output_path(output_path, force or output is None)
            apk_file = extract_member(archive, apk_entries[0], output_path)
            report(progress, "Done")
            return ConversionResult("single-apk", output_path, [apk_file], [], [], warnings)

        if not merge_splits:
            output_dir = output or xapk_path.with_name(f"{xapk_path.stem}_apks")
            return extract_split_set(
                archive,
                output_dir,
                apk_entries,
                obb_entries,
                package_name,
                force=force,
                warnings=warnings,
                progress=progress,
            )

    output_apk = default_output_apk(xapk_path, output)
    report(progress, f"Split APK detected; output APK: {output_apk}")
    prepare_output_path(output_apk, force or output is None)

    resolved_apkeditor = get_apkeditor_jar(
        apkeditor_jar,
        auto_download=auto_download_apkeditor,
        progress=progress,
    )

    run_apkeditor_merge(
        xapk_path=xapk_path,
        output_apk=output_apk,
        apkeditor_jar=resolved_apkeditor,
        java_bin=java_bin,
        force=force,
        clean_meta=clean_meta,
        extract_native_libs=extract_native_libs,
        progress=progress,
    )
    if resign_merged_apk:
        resolved_signer = get_uber_apk_signer_jar(
            signer_jar,
            auto_download=auto_download_apkeditor,
            progress=progress,
        )
        run_uber_apk_signer(apk_path=output_apk, signer_jar=resolved_signer, java_bin=java_bin, progress=progress)
    else:
        report(progress, "Skipping re-sign step")
    report(progress, "Done")
    return ConversionResult("merged-apk", output_apk, [output_apk], [], [], warnings)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert an XAPK archive to one installable APK.",
        epilog=(
            "Single-APK XAPKs are extracted directly. Split APK XAPKs are merged with APKEditor "
            "to produce a standalone APK."
        ),
    )
    parser.add_argument("xapk", type=Path, help="Path to the .xapk file")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Output APK file path. If an existing directory is given, <xapk-name>.apk is created inside it.",
    )
    parser.add_argument("-f", "--force", action="store_true", help="Overwrite existing files")
    parser.add_argument(
        "--keep-name",
        action="store_true",
        help="Keep the original APK filename when extracting a single APK to a directory",
    )
    parser.add_argument(
        "--apkeditor",
        type=Path,
        help="Advanced: path to APKEditor.jar. By default the tool finds or downloads it automatically.",
    )
    parser.add_argument(
        "--signer",
        type=Path,
        help="Advanced: path to uber-apk-signer.jar. By default the tool finds or downloads it automatically.",
    )
    parser.add_argument(
        "--no-download",
        action="store_true",
        help="Advanced: fail instead of downloading helper jars automatically when they are missing",
    )
    parser.add_argument(
        "--no-resign",
        action="store_true",
        help="Advanced: do not re-sign merged APKs after APKEditor finishes",
    )
    parser.add_argument("--java", default="java", help="Java executable to run APKEditor")
    parser.add_argument(
        "--extract-splits",
        action="store_true",
        help="Do not merge split APKs; export split files and adb install scripts instead",
    )
    parser.add_argument(
        "--clean-meta",
        action="store_true",
        help="Pass -clean-meta to APKEditor merge",
    )
    parser.add_argument(
        "--extract-native-libs",
        choices=["manifest", "none", "false", "true"],
        help="Pass APKEditor's -extractNativeLibs option during merge",
    )
    parser.add_argument("--json", action="store_true", help="Print a machine-readable summary")
    parser.add_argument("--quiet", action="store_true", help="Do not print progress messages")
    return parser


def path_list(paths: Iterable[Path]) -> list[str]:
    return [str(path) for path in paths]


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    progress = None if args.quiet or args.json else lambda message: print(f"[xapk2apk] {message}", file=sys.stderr)

    try:
        result = convert_xapk(
            args.xapk,
            args.output,
            force=args.force,
            keep_name=args.keep_name,
            merge_splits=not args.extract_splits,
            apkeditor_jar=args.apkeditor,
            signer_jar=args.signer,
            auto_download_apkeditor=not args.no_download,
            resign_merged_apk=not args.no_resign,
            java_bin=args.java,
            clean_meta=args.clean_meta,
            extract_native_libs=args.extract_native_libs,
            progress=progress,
        )
    except XapkError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(
            json.dumps(
                {
                    "mode": result.mode,
                    "output": str(result.output),
                    "apk_files": path_list(result.apk_files),
                    "obb_files": path_list(result.obb_files),
                    "scripts": path_list(result.scripts),
                    "warnings": result.warnings,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if not args.quiet:
        if result.mode == "single-apk":
            print(f"Extracted APK: {result.output}", file=sys.stderr)
        elif result.mode == "merged-apk":
            print(f"Merged standalone APK: {result.output}", file=sys.stderr)
        else:
            print(f"Extracted split APK set: {result.output}", file=sys.stderr)
            print("Install with:", file=sys.stderr)
            for script in result.scripts:
                print(f"  {script}", file=sys.stderr)
    for warning in result.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
