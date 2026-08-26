#!/usr/bin/env python3
"""Build, optionally sign, and notarize the macOS application."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tomllib
from pathlib import Path

APP_NAME = "SummarizePy"
BUNDLE_ID = "com.riccardosecchi.summarizepy"


def run(command: list[str], cwd: Path) -> None:
    print("$", " ".join(command))
    # Every command is assembled locally and shell expansion is disabled.
    subprocess.run(command, cwd=cwd, check=True)  # noqa: S603


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the SummarizePy macOS DMG")
    parser.add_argument(
        "--codesign-identity",
        default=os.getenv("CODESIGN_IDENTITY"),
        help="Apple Developer ID Application identity",
    )
    parser.add_argument(
        "--notary-profile",
        default=os.getenv("NOTARY_PROFILE"),
        help="notarytool keychain profile",
    )
    arguments = parser.parse_args()

    if sys.platform != "darwin":
        parser.error("the DMG build is supported only on macOS")
    if arguments.notary_profile and not arguments.codesign_identity:
        parser.error("--notary-profile requires --codesign-identity")

    project_dir = Path(__file__).resolve().parent
    with (project_dir / "pyproject.toml").open("rb") as pyproject_file:
        version = tomllib.load(pyproject_file)["project"]["version"]
    dist_dir = project_dir / "dist"
    app_path = dist_dir / f"{APP_NAME}.app"
    dmg_path = dist_dir / f"{APP_NAME}.dmg"

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--name",
        APP_NAME,
        "--windowed",
        "--onedir",
        "--clean",
        "--noconfirm",
        "--osx-bundle-identifier",
        BUNDLE_ID,
        "--icon",
        "assets/summarizepy.icns",
        "--add-data",
        "assets/summarizepy-icon.png:assets",
        "--add-data",
        "public/summarizepy-logo.png:public",
        "--collect-all",
        "pymupdf4llm",
        "--collect-all",
        "keyring",
    ]
    if arguments.codesign_identity:
        command.extend(["--codesign-identity", arguments.codesign_identity])
    command.append("gemini_latex_gui.py")
    run(command, project_dir)

    if not app_path.is_dir():
        raise RuntimeError(f"PyInstaller did not create {app_path}")

    info_plist = app_path / "Contents" / "Info.plist"
    for key, value in {
        "CFBundleShortVersionString": version,
        "CFBundleVersion": version,
        "LSApplicationCategoryType": "public.app-category.education",
    }.items():
        run(["plutil", "-replace", key, "-string", value, str(info_plist)], project_dir)

    signing_identity = arguments.codesign_identity or "-"
    signing_command = ["codesign", "--force", "--sign", signing_identity]
    if arguments.codesign_identity:
        signing_command.extend(["--options", "runtime", "--timestamp"])
    signing_command.append(str(app_path))
    run(signing_command, project_dir)

    run(
        [
            "hdiutil",
            "create",
            "-volname",
            APP_NAME,
            "-srcfolder",
            str(app_path),
            "-ov",
            "-format",
            "UDZO",
            str(dmg_path),
        ],
        project_dir,
    )

    if arguments.notary_profile:
        run(
            [
                "xcrun",
                "notarytool",
                "submit",
                str(dmg_path),
                "--keychain-profile",
                arguments.notary_profile,
                "--wait",
            ],
            project_dir,
        )
        run(["xcrun", "stapler", "staple", str(dmg_path)], project_dir)

    print(f"Built {dmg_path}")
    if not arguments.codesign_identity:
        print("Unsigned local build. Pass --codesign-identity for distribution.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
