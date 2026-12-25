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
TRANSLATIONS_DIR = ROOT_DIR / "translations"
VERSION_FILE = ROOT_DIR / "VERSION"
DIST_DIR = ROOT_DIR / "dist"


def resolve_build_suffix() -> str:
    env_num = os.environ.get("BUILD_NUMBER", "").strip()
    if env_num.isdigit():
        return f"{int(env_num):05d}"

    if VERSION_FILE.is_file():
        raw = VERSION_FILE.read_text(encoding="utf-8").strip()
        m = re.search(r"(\d+)", raw)
        if m:
            return f"{int(m.group(1)):05d}"

    try:
        res = subprocess.run(
            ["git", "describe", "--tags", "--abbrev=0"],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            check=True,
        )
        tag = res.stdout.strip()
        m = re.search(r"(\d+)(?!.*\d)", tag)
        if m:
            return f"{int(m.group(1)):05d}"
    except Exception:
        pass

    return "00001"


def normalize_dsm_version(raw_tag: str, build_num: str) -> str:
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


def flatten_text(raw_text: str) -> str:
    if not raw_text:
        return ""
    no_html = re.sub(r"<[^>]+>", " ", raw_text)
    no_md = re.sub(r"[*_`]+", "", no_html)
    return re.sub(r"\s+", " ", no_md).strip()


def find_config_page_name(dll_files: list[Path]) -> str | None:
    ascii_url_re = re.compile(rb"configurationpage\?name=([A-Za-z0-9_.-]+)", re.IGNORECASE)
    utf16_prefix = re.escape("configurationpage?name=".encode("utf-16le"))
    utf16_url_re = re.compile(
        utf16_prefix + rb"((?:[A-Za-z0-9_.-]\x00)+)",
        re.IGNORECASE,
    )
    html_res_re = re.compile(rb"\.([A-Za-z0-9_-]+)\.html\b", re.IGNORECASE)

    for dll_path in dll_files:
        try:
            data = dll_path.read_bytes()
        except Exception:
            continue

        m = ascii_url_re.search(data)
        if m:
            return m.group(1).decode("ascii", errors="ignore")

        m16 = utf16_url_re.search(data)
        if m16:
            return m16.group(1).decode("utf-16le", errors="ignore")

        for hm in html_res_re.finditer(data):
            candidate = hm.group(1).decode("ascii", errors="ignore")
            if candidate.lower() not in ("index", "config", "settings"):
                return candidate

    return None


def load_plugin_translations(pkg_id: str) -> dict:
    t_file = TRANSLATIONS_DIR / f"{pkg_id}.json"
    if t_file.is_file():
        try:
            return json.loads(t_file.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"  [WARN] Failed to load translations from {t_file.name}: {exc}")
    return {}


def escape_dsm_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def write_ui_texts(ui_dir: Path, display_name: str, translations: dict):
    texts_dir = ui_dir / "texts"
    texts_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(texts_dir, 0o755)

    lang_titles = {"enu": display_name}
    for lang, text in translations.get("display_name", {}).items():
        if text:
            lang_titles[lang] = text

    for lang, title in lang_titles.items():
        lang_dir = texts_dir / lang
        lang_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(lang_dir, 0o755)

        safe_title = escape_dsm_string(title)
        safe_desc = escape_dsm_string(f"{title} settings in Emby")
        strings_content = (
            "[app]\n"
            f'title="{safe_title}"\n'
            f'desc="{safe_desc}"\n'
        )
        strings_file = lang_dir / "strings"
        strings_file.write_text(strings_content, encoding="utf-8")
        os.chmod(strings_file, 0o644)


def copy_ui_icons(ui_dir: Path, pkg_id: str, icon_72: Path, icon_256: Path) -> str | None:
    images_dir = ui_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(images_dir, 0o755)

    slug = pkg_id.lower()
    has_any = False

    # Check for explicit size variants in icons/<pkg_id>_<size>.png or icons/PACKAGE_ICON_<size>.PNG
    size_sources = {
        16: [ICONS_DIR / f"{pkg_id}_16.png", ICONS_DIR / "PACKAGE_ICON_16.PNG", icon_72, icon_256],
        24: [ICONS_DIR / f"{pkg_id}_24.png", ICONS_DIR / "PACKAGE_ICON_24.PNG", icon_72, icon_256],
        32: [ICONS_DIR / f"{pkg_id}_32.png", ICONS_DIR / "PACKAGE_ICON_32.PNG", icon_72, icon_256],
        48: [ICONS_DIR / f"{pkg_id}_48.png", ICONS_DIR / "PACKAGE_ICON_48.PNG", icon_72, icon_256],
        64: [ICONS_DIR / f"{pkg_id}_64.png", ICONS_DIR / "PACKAGE_ICON_64.PNG", icon_72, icon_256],
        72: [icon_72, icon_256],
        256: [icon_256, icon_72],
    }

    pil_image = None
    try:
        from PIL import Image
        pil_image = Image
    except ImportError:
        pil_image = None

    for size, candidates in size_sources.items():
        chosen = next((c for c in candidates if c and c.is_file()), None)
        if not chosen:
            continue
        dest = images_dir / f"{slug}_{size}.png"
        if pil_image is not None:
            with pil_image.open(chosen) as img:
                rgba = img.convert("RGBA")
                if rgba.size != (size, size):
                    rgba = rgba.resize((size, size), pil_image.Resampling.LANCZOS)
                rgba.save(dest, format="PNG")
        else:
            shutil.copy2(chosen, dest)
        os.chmod(dest, 0o644)
        has_any = True

    if not has_any:
        return None
    return f"images/{slug}_{{0}}.png"


def fetch_github_release(repo: str, asset_pattern, work_dir: Path, build_num: str):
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
    release_body = flatten_text(release.get("body", ""))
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

    return normalize_dsm_version(tag, build_num), dll_files, release_body


def fetch_live_versions(repo_url: str, pages_url: str) -> dict:
    pages_live = False
    if pages_url:
        try:
            req = urllib.request.Request(
                f"{pages_url}/index.json",
                headers={"User-Agent": "emby-spk-builder"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status == 200:
                    pages_live = True
        except Exception:
            pages_live = False

    if not pages_live:
        return {}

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


def build_package(
    plugin: dict, maintainer: str, repo_url: str, pages_url: str, build_num: str
) -> dict:
    pkg_id = plugin["id"]
    display_name = plugin["display_name"]
    description = plugin.get("description", f"{display_name} plugin for Emby Server.")
    source = plugin.get("source", "local")
    translations = load_plugin_translations(pkg_id)

    print(f"Building {pkg_id} ({display_name})...")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        dl_dir = tmp_path / "dl"
        dl_dir.mkdir()

        release_body = ""
        if source == "github":
            version, dll_files, release_body = fetch_github_release(
                plugin["repo"], plugin.get("asset_pattern", ".dll"), dl_dir, build_num
            )
        else:
            raw_ver = plugin.get("version", "1.0.0")
            version = normalize_dsm_version(raw_ver, build_num)
            local_file = LOCAL_DLLS_DIR / plugin["local_file"]
            if not local_file.is_file():
                raise FileNotFoundError(f"Local DLL missing: {local_file}")
            copied = dl_dir / local_file.name
            shutil.copy2(local_file, copied)
            dll_files = [copied]

        config_page = plugin.get("config_page") or find_config_page_name(dll_files)
        if config_page:
            print(f"  Detected settings page: {config_page}")

        stage = tmp_path / "stage"
        shutil.copytree(TEMPLATE_DIR, stage)

        upstream_repo = plugin.get("repo", "").strip("/")
        if upstream_repo:
            pkg_maintainer = upstream_repo.split("/")[0]
            pkg_maintainer_url = "https://github.com/" + upstream_repo
        else:
            pkg_maintainer = maintainer
            pkg_maintainer_url = "https://github.com/" + maintainer

        dsm_app_name = chr(46).join(
            ["io", "github", "aceofsnakes", "emby-plugin", pkg_id.lower()]
        )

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
            f'silent_upgrade="yes"\n'
            f'dsmuidir="ui"\n'
            f'dsmappname="{dsm_app_name}"\n'
            f'install_dep_packages="EmbyServer"\n'
        )

        for lang, text in translations.get("display_name", {}).items():
            info_text += f'displayname_{lang}="{text}"\n'
        for lang, text in translations.get("description", {}).items():
            info_text += f'description_{lang}="{text}"\n'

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
        pkg_items = []
        for dll in dll_files:
            dest_dll = payload_dir / dll.name
            shutil.copy2(dll, dest_dll)
            os.chmod(dest_dll, 0o644)
            pkg_items.append(dll.name)

        ui_dir = payload_dir / "ui"
        ui_dir.mkdir()
        write_ui_texts(ui_dir, display_name, translations)
        icon_pattern = copy_ui_icons(ui_dir, pkg_id, icon_72, icon_256)

        target_url = (
            f"web/index.html#!/configurationpage?name={config_page}"
            if config_page
            else "web/index.html#!/plugins"
        )
        root_url_key = chr(46) + "url"
        app_entry = {
            "type": "url",
            "allUsers": True,
            "title": "app:title",
            "desc": "app:desc",
            "protocol": "http",
            "port": "8096",
            "url": target_url,
        }
        if icon_pattern:
            app_entry["icon"] = icon_pattern

        ui_config = {
            root_url_key: {
                dsm_app_name: app_entry
            }
        }
        config_file = ui_dir / "config"
        config_file.write_text(
            json.dumps(ui_config, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        os.chmod(ui_dir, 0o755)
        os.chmod(config_file, 0o644)
        pkg_items.append("ui")

        package_tgz = stage / "package.tgz"
        subprocess.run(
            ["tar", "--format=gnu", "-czf", str(package_tgz), "-C", str(payload_dir), *pkg_items],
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

        default_changelog = f"Updated {display_name} to {version}."
        if release_body:
            default_changelog = f"{default_changelog} {release_body}"

        entry = {
            "package": pkg_id,
            "version": version,
            "dname": display_name,
            "desc": description,
            "link": spk_url,
            "md5": md5_file(out_spk),
            "size": out_spk.stat().st_size,
            "silent_upgrade": True,
            "deppkgs": "EmbyServer",
            "conflictpkgs": None,
            "distributor": "Ace Of Snakes",
            "distributor_url": "https://github.com/AceOfSnakes/emby-plugin-spk",
            "maintainer": pkg_maintainer,
            "maintainer_url": pkg_maintainer_url,
            "changelog": default_changelog,
        }

        if thumbnails:
            entry["thumbnail"] = thumbnails
        return entry


def main():
    config = json.loads((ROOT_DIR / "plugins.json").read_text(encoding="utf-8"))
    maintainer = config.get("maintainer", "Maintainer")
    repo_url = config.get("repo_url", "").rstrip("/")
    pages_url = config.get("pages_url", "").rstrip("/")
    build_num = resolve_build_suffix()

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True)

    feed_packages = []
    for plugin in config.get("plugins", []):
        try:
            entry = build_package(plugin, maintainer, repo_url, pages_url, build_num)
            feed_packages.append(entry)
        except Exception as exc:
            print(f"  [WARN] Skipped {plugin.get('id')}: {exc}")

    index_data = {
        "packages": feed_packages,
        "keyrings": [],
    }
    (DIST_DIR / "index.json").write_text(
        json.dumps(index_data, indent=2, ensure_ascii=False), encoding="utf-8"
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
