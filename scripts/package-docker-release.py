"""Build the downloadable installer from public deployment files, without reading .env."""

import argparse
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEPLOYMENT_FILES = (
    "docker/postgres-start.sh",
    "docker/first-install.sql",
    "docker/reference.json",
)


def package(tag: str, image: str, output: Path) -> None:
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
        for name in DEPLOYMENT_FILES:
            installer.write(ROOT / name, name)


def package_with_image(
    tag: str, installer: Path, app_archive: Path, output: Path
) -> None:
    with ZipFile(installer) as slim:
        compose = yaml.safe_load(slim.read("compose.yaml"))
        local = yaml.safe_load(slim.read("compose.local-image.yaml"))["services"]["app"]
        if local != {"image": f"caliburn-app:{tag}", "pull_policy": "never"}:
            raise ValueError(
                f"The installer does not specify the local image for {tag}"
            )
        compose["services"]["app"].update(local)
        env = slim.read(".env")
        settings = [
            line
            for line in env.decode("utf-8-sig").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        if settings != ["OPENAI_API_KEY="]:
            raise ValueError(
                "The installer must contain the blank public .env template"
            )

        destination = output.open("xb")
        try:
            with (
                destination,
                ZipFile(destination, "w", compression=ZIP_DEFLATED) as bundle,
            ):
                bundle.writestr(
                    "compose.yaml", yaml.safe_dump(compose, sort_keys=False)
                )
                bundle.writestr(".env", env)
                for name in DEPLOYMENT_FILES:
                    bundle.writestr(name, slim.read(name))
                for name in ("start.cmd", "start.sh"):
                    launcher = (ROOT / "deploy" / name).read_text(encoding="ascii")
                    launcher = launcher.replace("@RELEASE_TAG@", tag)
                    if name == "start.cmd":
                        launcher = launcher.replace("\n", "\r\n")
                    bundle.writestr(name, launcher)
                bundle.write(
                    app_archive,
                    "caliburn-app-linux-amd64.tar.gz",
                    compress_type=ZIP_STORED,
                )
            if output.stat().st_size >= 2**31:
                raise ValueError(
                    "The complete installer exceeds the GitHub Release asset limit"
                )
        except BaseException:
            output.unlink()
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--image", help="GHCR digest for a lightweight installer")
    source.add_argument(
        "--installer", type=Path, help="Released lightweight installer ZIP"
    )
    parser.add_argument("--app-archive", type=Path, help="App image saved as tar.gz")
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()
    if not re.fullmatch(r"v\d+\.\d+\.\d+", arguments.tag, re.ASCII):
        parser.error("Expected a release tag such as v0.1.0")
    if bool(arguments.installer) != bool(arguments.app_archive):
        parser.error("--installer and --app-archive must be used together")
    if arguments.installer:
        package_with_image(
            arguments.tag, arguments.installer, arguments.app_archive, arguments.output
        )
    else:
        package(arguments.tag, arguments.image, arguments.output)
