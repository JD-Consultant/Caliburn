"""Build the downloadable installer from public deployment files, without reading .env."""

import argparse
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import yaml

ROOT = Path(__file__).resolve().parents[1]


def package(tag: str, image: str, output: Path) -> None:
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag, re.ASCII):
        raise ValueError("Expected a release tag such as v0.1.0")
    if not re.fullmatch(r"ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}", image):
        raise ValueError("Expected a GHCR image pinned by its manifest digest")

    compose = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    app = compose["services"]["app"]
    del app["build"]
    app["image"] = image
    for service in compose["services"].values():
        service["platform"] = "linux/amd64"
    local = {
        "services": {"app": {"image": f"caliburn-app:{tag}", "pull_policy": "never"}}
    }

    with ZipFile(output, "x", compression=ZIP_DEFLATED) as installer:
        installer.writestr("compose.yaml", yaml.safe_dump(compose, sort_keys=False))
        installer.writestr(
            "compose.local-image.yaml", yaml.safe_dump(local, sort_keys=False)
        )
        installer.write(ROOT / ".env.compose.example", ".env")
        for name in (
            "docker/postgres-start.sh",
            "docker/first-install.sql",
            "docker/reference.json",
        ):
            installer.write(ROOT / name, name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()
    package(arguments.tag, arguments.image, arguments.output)
