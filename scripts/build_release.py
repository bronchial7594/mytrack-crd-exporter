#!/usr/bin/env python3
"""Package the complete public source and developer materials from an allowlist."""
from __future__ import annotations

import argparse
import ast
import hashlib
from pathlib import Path
import re
import zipfile


ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "mytrack_export.py",
    "crd_crypto.py",
    "media_info.py",
    "Start_Windows.cmd",
    "README.md",
    "README.de.md",
    "LICENSE",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "ROADMAP.md",
    "pyproject.toml",
    "MANIFEST.in",
    "requirements-dev.txt",
    ".editorconfig",
    ".gitattributes",
    ".gitignore",
    "docs/FORMAT.md",
    "docs/FORMAT.de.md",
    "docs/COMPATIBILITY.md",
    "docs/DEVELOPMENT.md",
    "docs/EXTENDING.md",
    "docs/PUBLISH.de.md",
    "docs/RELEASE_NOTES_v1.0.0.md",
    "docs/RELEASE_NOTES_v1.0.1.md",
    "examples/generate_demo.py",
    "examples/README.md",
    "tests/test_crypto.py",
    "tests/test_export.py",
    "tests/test_media.py",
    "scripts/build_release.py",
    ".github/workflows/tests.yml",
    ".github/ISSUE_TEMPLATE/bug_report.yml",
    ".github/ISSUE_TEMPLATE/feature_request.md",
    ".github/PULL_REQUEST_TEMPLATE.md",
)


def get_version() -> str:
    module = ast.parse((ROOT / "mytrack_export.py").read_text(encoding="utf-8"))
    for node in module.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "VERSION"
            for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            if isinstance(value, str) and re.fullmatch(r"\d+\.\d+\.\d+(?:[-.][A-Za-z0-9]+)*", value):
                return value
    raise ValueError("No valid VERSION constant in mytrack_export.py")


def build(output_dir: Path) -> tuple[Path, Path]:
    version = get_version()
    for name in FILES:
        path = ROOT / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing or non-regular release file: {name}")
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / f"mytrack-crd-exporter-v{version}.zip"
    checksum = target.with_suffix(".zip.sha256")
    prefix = f"mytrack-crd-exporter-v{version}"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in FILES:
            # Fixed metadata makes archives reproducible for identical file bytes.
            info = zipfile.ZipInfo(f"{prefix}/{name}", date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (0o100644 << 16)
            archive.writestr(info, (ROOT / name).read_bytes())
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    checksum.write_text(f"{digest}  {target.name}\n", encoding="ascii")
    return target, checksum


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    archive, checksum = build(args.output_dir.resolve())
    print(archive)
    print(checksum)


if __name__ == "__main__":
    main()
