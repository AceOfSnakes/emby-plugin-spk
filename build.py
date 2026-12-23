#!/usr/bin/env python3
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = ROOT_DIR / "template"
ICONS_DIR = ROOT_DIR / "icons"
LOCAL_DLLS_DIR = ROOT_DIR / "local_dlls"
DIST_DIR = ROOT_DIR / "dist"


def normalize_dsm_version(raw_tag: str, build_num: str = "0001") -> str:
    clean = raw_tag.lstrip("vV").strip()
    match = re.search(r"(\d+\.\d+\.\d+)", clean)
    if match:
        base = match.group(1)
    else:
        nums = re.findall(r"\d+", clean)
        while len(nums) < 3:
            nums.append("0")
        base = ".".join(nums[:3])
    return f"{base}-{build_num}"


def fetch_github_release(repo: str, asset_pattern, work_dir: Path):
    api_url = "https://" + "api.github" + ".com/repos/" + repo + "/releases/latest"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "emby-spk-builder",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(api_url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        release = json.loads(resp.read().decode("utf-8"))

    tag = release.get("tag_name", "1.0.0")
    assets = release.get("assets", [])

    patterns = asset_pattern if isinstance(asset_pattern, list) else [asset_pattern]
    matched_assets = []
    for asset in assets:
        name = asset.get("name", "")
        if not (name.lower().endswith(".dll") or name.lower().endswith(".zip")):
            continue
        if any(p.lower() in name.lower() for p in patterns):
            matched_assets.append(asset)

    if not matched_assets:
        raise RuntimeError(
            f"No matching .dll or .zip assets found in latest release for {repo}"
        )

    dll_files = []
    for chosen in matched_assets:
        dl_url = chosen["browser_download_url"]
        dl_name = chosen["name"]
        print(f"  Downloading {dl_name} ({tag}) from {repo}...")

        dl_req = urllib.request.Request(dl_url, headers=headers)
        with urllib.request.urlopen(dl_req, timeout=60) as resp:
            blob = resp.read()

        if dl_name.lower().endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(blob)) as zf:
                for member in zf.namelist():
                    if member.lower().endswith(".dll") and not member.endswith("/"):
                        out_dll = work_dir / Path(member).name
                        out_dll.write_bytes(zf.read(member))
                        dll_files.append(out_dll)
        else:
            out_dll = work_dir / dl_name
            out_dll.write_bytes(blob)
            dll_files.append(out_dll)

    if not dll_files:
        raise RuntimeError(f"No .dll extracted from {repo}")

    return normalize_dsm_version(tag), dll_files


def fetch_live_versions(repo_url: str, pages_url: str) -> dict:
    # 1. Check existing .spk filenames on the 'packages' GitHub Release directly
    m = re.search(r"github\.com/([^/]+/[^/]+)", repo_url)
    if m:
        owner_repo = m.group(1)
        api_url = (
            "https://"
            + "api.github"
            + f".com/repos/{owner_repo}/releases/tags/packages"
        )
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "emby-spk-builder",
        }
        token = os.environ.get("GITHUB_TOKEN", "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            req = urllib.request.Request(api_url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                rel = json.loads(resp.read().decode("utf-8"))
            versions = {}
            for asset in rel.get("assets", []):
                name = asset.get("name", "")
                if name.endswith(".spk") and "-" in name:
                    pkg_id, ver_ext = name.split("-", 1)
                    versions[pkg_id] = ver_ext[:-4]
            if versions:
                return versions
        except Exception:
            pass

    # 2. Fallback to GitHub Pages index.json
    if pages_url:
        try:
            req = urllib.request.Request(
                f"{pages_url}/index.json",
                headers={"User-Agent": "emby-spk-builder"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return {p["package"]: p["version"] for p in data.get("packages", [])}
        except Exception:
            pass

    return {}

def set_tree_permissions(base: Path):
    for root, dirs, files in os.walk(base):
        root_path = Path(root)
        for d in dirs:
            os.chmod(root_path / d, 0o755)
        for f in files:
            fpath = root_path / f
            if root_path.name in ("scripts", "WIZARD_UIFILES") and fpath.suffix != ".json":
                os.chmod(fpath, 0o755)
            else:
                os.chmod(fpath, 0o644)


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_package(plugin: dict, maintainer: str, repo_url: str, pages_url: str) -> dict:
    pkg_id = plugin["id"]
    display_name = plugin["display_name"]
    description = plugin.get("description", f"{display_name} plugin for Emby Server.")
    source = plugin.get("source", "local")

    print(f"Building {pkg_id} ({display_name})...")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        dl_dir = tmp_path / "dl"
        dl_dir.mkdir()

        if source == "github":
            version, dll_files = fetch_github_release(
                plugin["repo"], plugin.get("asset_pattern", ".dll"), dl_dir
            )
        else:
            version = plugin.get("version", "1.0.0-0001")
            local_file = LOCAL_DLLS_DIR / plugin["local_file"]
            if not local_file.is_file():
                raise FileNotFoundError(f"Local DLL missing: {local_file}")
            copied = dl_dir / local_file.name
            shutil.copy2(local_file, copied)
            dll_files = [copied]

        stage = tmp_path / "stage"
        shutil.copytree(TEMPLATE_DIR, stage)

        upstream_repo = plugin.get("repo", "").strip("/")
        if upstream_repo:
            pkg_maintainer = upstream_repo.split("/")[0]
            pkg_maintainer_url = "https://github.com/" + upstream_repo
        else:
            pkg_maintainer = maintainer
            pkg_maintainer_url = "https://github.com/" + maintainer

        info_text = (
            f'package="{pkg_id}"\n'
            f'version="{version}"\n'
            f'os_min_ver="7.0-40000"\n'
            f'description="{description}"\n'
            f'arch="noarch"\n'
            f'distributor="Ace Of Snakes"\n'
            f'distributor_url="https://github.com/AceOfSnakes/emby-plugin-spk"\n'
            f'maintainer="{pkg_maintainer}"\n'
            f'maintainer_url="{pkg_maintainer_url}"\n'
            f'displayname="{display_name}"\n'
            f'ctl_stop="no"\n'
            f'install_dep_packages="EmbyServer"\n'
        )
        (stage / "INFO").write_text(info_text, encoding="utf-8")

        icon_72 = ICONS_DIR / f"{pkg_id}_72.png"
        if not icon_72.is_file():
            icon_72 = ICONS_DIR / "PACKAGE_ICON.PNG"

        icon_256 = ICONS_DIR / f"{pkg_id}_256.png"
        if not icon_256.is_file():
            icon_256 = ICONS_DIR / "PACKAGE_ICON_256.PNG"

        thumbnails = []
        dist_icons = DIST_DIR / "icons"
        dist_icons.mkdir(exist_ok=True)

        if icon_72.is_file():
            shutil.copy2(icon_72, stage / "PACKAGE_ICON.PNG")
            shutil.copy2(icon_72, dist_icons / f"{pkg_id}_72.png")
            if pages_url:
                thumbnails.append(f"{pages_url}/icons/{pkg_id}_72.png")
        if icon_256.is_file():
            shutil.copy2(icon_256, stage / "PACKAGE_ICON_256.PNG")
            shutil.copy2(icon_256, dist_icons / f"{pkg_id}_256.png")
            if pages_url:
                thumbnails.append(f"{pages_url}/icons/{pkg_id}_256.png")

        payload_dir = tmp_path / "payload"
        payload_dir.mkdir()
        dll_names = []
        for dll in dll_files:
            dest_dll = payload_dir / dll.name
            shutil.copy2(dll, dest_dll)
            os.chmod(dest_dll, 0o644)
            dll_names.append(dll.name)

        package_tgz = stage / "package.tgz"
        subprocess.run(
            ["tar", "--format=gnu", "-czf", str(package_tgz), "-C", str(payload_dir), *dll_names],
            check=True,
        )

        set_tree_permissions(stage)

        spk_name = f"{pkg_id}-{version}.spk"
        out_spk = DIST_DIR / spk_name
        items = ["INFO", "conf", "scripts", "package.tgz"]
        if (stage / "WIZARD_UIFILES").is_dir():
            items.append("WIZARD_UIFILES")
        if (stage / "PACKAGE_ICON.PNG").is_file():
            items.append("PACKAGE_ICON.PNG")
        if (stage / "PACKAGE_ICON_256.PNG").is_file():
            items.append("PACKAGE_ICON_256.PNG")

        subprocess.run(
            ["tar", "--format=gnu", "-cf", str(out_spk), *items],
            cwd=stage,
            check=True,
        )

        release_tag = os.environ.get("RELEASE_TAG", "packages")
        spk_url = f"{repo_url}/releases/download/{release_tag}/{spk_name}"


        entry = {
            "package": pkg_id,
            "version": version,
            "dname": display_name,
            "desc": description,
            "link": spk_url,
            "md5": md5_file(out_spk),
            "size": out_spk.stat().st_size,
            "silent_upgrade": False,
            "deppkgs": "EmbyServer",
            "conflictpkgs": None,
            "distributor": "Ace Of Snakes",
            "distributor_url" : "https://github.com/AceOfSnakes/emby-plugin-spk",
            "maintainer": pkg_maintainer,
            "maintainer_url": pkg_maintainer_url,
            "changelog": f"Updated {display_name} to {version}.",
        }

        if thumbnails:
            entry["thumbnail"] = thumbnails
        return entry


def main():
    config = json.loads((ROOT_DIR / "plugins.json").read_text(encoding="utf-8"))
    maintainer = config.get("maintainer", "Maintainer")
    repo_url = config.get("repo_url", "").rstrip("/")
    pages_url = config.get("pages_url", "").rstrip("/")

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True)

    feed_packages = []
    for plugin in config.get("plugins", []):
        try:
            entry = build_package(plugin, maintainer, repo_url, pages_url)
            feed_packages.append(entry)
        except Exception as exc:
            print(f"  [WARN] Skipped {plugin.get('id')}: {exc}")

    index_data = {
        "packages": feed_packages,
        "keyrings": [],
    }
    (DIST_DIR / "index.json").write_text(
        json.dumps(index_data, indent=2), encoding="utf-8"
    )

    live_versions = fetch_live_versions(repo_url, pages_url)
    new_versions = {p["package"]: p["version"] for p in feed_packages}
    changed = live_versions != new_versions

    gh_output = os.environ.get("GITHUB_OUTPUT", "")
    if gh_output:
        with open(gh_output, "a", encoding="utf-8") as f:
            f.write(f"changed={'true' if changed else 'false'}\n")

    print(f"\nDone! Built {len(feed_packages)} package(s) into {DIST_DIR}/")
    print(f"Versions changed: {changed} (live={live_versions}, built={new_versions})")


if __name__ == "__main__":
    main()
