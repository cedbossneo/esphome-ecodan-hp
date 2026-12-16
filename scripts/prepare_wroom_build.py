#!/usr/bin/env python3
"""Generate build.yaml and ota.yaml for the WROOM board from the upstream sources.

Run from the root of an upstream checkout. Everything is built from local files:
the stock config pulls its packages from GitHub's main branch, which would not
match the release being built. Reads TAG, MANIFEST, FORK, ZONE and LANGUAGE from
the environment and fails if upstream changed a line this script relies on.
"""
import os
import re
from pathlib import Path

UPSTREAM = "gekkekoe/esphome-ecodan-hp"
LED_PACKAGE = "confs/led.yaml"  # S3 board only
ZONE2_PACKAGES = ("confs/zone2.yaml", "confs/server-control-z2.yaml")


def replace_once(text: str, pattern: str, replacement: str) -> str:
    result, count = re.subn(pattern, lambda _: replacement, text, flags=re.M | re.S)
    if count != 1:
        raise SystemExit(f"expected exactly one match for {pattern!r}, got {count}")
    return result


def select_packages(config: str, zone: str, language: str) -> list[str]:
    files_block = re.search(r"^    files: \[(.*?)^\s*\]", config, flags=re.M | re.S)
    if files_block is None:
        raise SystemExit("package list not found in ecodan-esphome.yaml")
    enabled = re.findall(r"^\s*(confs/[\w-]+\.yaml)", files_block.group(1), flags=re.M)
    swaps = {
        "confs/esp32s3.yaml": "confs/esp32-wroom.yaml",
        "confs/ecodan-labels-en.yaml": f"confs/ecodan-labels-{language}.yaml",
        "confs/wifi.yaml": "confs/wifi-ota.yaml",
    }
    missing = [name for name in swaps if name not in enabled]
    if missing:
        raise SystemExit(f"packages missing upstream: {missing}")
    selected = [swaps.get(name, name) for name in enabled if name != LED_PACKAGE]
    return [*selected, *(ZONE2_PACKAGES if zone == "z2" else ())]


def build_config(config: str, packages: list[str]) -> str:
    includes = "".join(f"  p{i}: !include {name}\n" for i, name in enumerate(packages))
    local_source = "  - source:\n      type: local\n      path: components\n"
    with_source = replace_once(config, r"^  - source: github://[^\n]*\n", local_source)
    without_refresh = replace_once(with_source, r"^    refresh: always\n(?=\s*\npackages:)", "")
    with_packages = replace_once(
        without_refresh, r"^packages:\n  remote_package:.*?^\s*\]\n", f"packages:\n{includes}"
    )
    return f"{with_packages}\n<<: !include ota.yaml\n"


def ota_config(config: str, tag: str, fork: str, manifest: str) -> str:
    # The MAC suffix would rename the module that Home Assistant already knows.
    without_suffix = re.sub(r"^  name_add_mac_suffix: true\n", "", config, flags=re.M)
    versioned = replace_once(without_suffix, r"FIRMWARE_VERSION", tag)
    source = rf"https://github\.com/{UPSTREAM}/releases/latest/download/manifest\.json"
    return replace_once(
        versioned, source, f"https://github.com/{fork}/releases/latest/download/{manifest}.json"
    )


def main() -> None:
    env = os.environ
    config = Path("ecodan-esphome.yaml").read_text()
    packages = select_packages(config, env["ZONE"], env["LANGUAGE"])
    Path("build.yaml").write_text(build_config(config, packages))
    Path("ota.yaml").write_text(
        ota_config(Path("confs/ota.yaml").read_text(), env["TAG"], env["FORK"], env["MANIFEST"])
    )
    print(Path("build.yaml").read_text(), Path("ota.yaml").read_text(), sep="\n-----\n")


if __name__ == "__main__":
    main()
