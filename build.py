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

try:
    from PIL import Image
except ImportError:
    Image = None

ROOT_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = ROOT_DIR / "template"
ICONS_DIR = ROOT_DIR / "icons"
LOCAL_DLLS_DIR = ROOT_DIR / "local_dlls"
TRANSLATIONS_DIR = ROOT_DIR / "translations"
DIST_DIR = ROOT_DIR / "dist"
VERSION_FILE = ROOT_DIR / "VERSION"

ICON_SIZES = (16, 24, 32, 48, 64, 72, 256)


def resolve_build_num() -> str:
    env_num = os.environ.get("BUILD_NUMBER", "").strip()
    if env_num.isdigit():
        return env_num.zfill(5)

    if VERSION_FILE.is_file():
        raw = VERSION_FILE.read_text(encoding="utf-8").strip()
        match = re.search(r"(\d+)", raw)
        if match:
            return match.group(1).zfill(5)

    try:
        res = subprocess.run(
            ["git", "describe", "--tags", "--abbrev=0"],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            check=True,
        )
        tag = res.stdout.strip()
        nums = re.findall(r"\d+", tag)
        if nums:
            return nums[-1].zfill(5)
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


def flatten_text(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", text)
    cleaned = cleaned.replace("**", "").replace("*", "").replace("`", "")
    cleaned = re.sub(r"[\r\n]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def find_config_page_name(dll_paths: list) -> str:
    utf16_prefix = re.escape("configurationpage?name=".encode("utf-16le"))
    utf16_pattern = re.compile(
        utf16_prefix + b"((?:[A-Za-z0-9_.-]\x00)+)",
        re.IGNORECASE,
    )
    ascii_pattern = re.compile(
        rb"configurationpage\?name=([A-Za-z0-9_.-]+)",
        re.IGNORECASE,
    )
    html_pattern = re.compile(
        rb"([A-Za-z0-9_.-]+)\.html",
        re.IGNORECASE,
    )

    for dll_path in dll_paths:
        data = dll_path.read_bytes()

        m16 = utf16_pattern.search(data)
        if m16:
            try:
                candidate = m16.group(1).decode("utf-16le").strip().rsplit(".", 1)[-1]
                if candidate:
                    return candidate
            except Exception:
                pass

        m8 = ascii_pattern.search(data)
        if m8:
            candidate = m8.group(1).decode("ascii", errors="ignore").strip().rsplit(".", 1)[-1]
            if candidate:
                return candidate

        for m_html in html_pattern.finditer(data):
            candidate = m_html.group(1).decode("ascii", errors="ignore").strip().rsplit(".", 1)[-1]
            if candidate and candidate.lower() not in ("index", "web"):
                return candidate

    return ""

def build_github_source(pkg_id: str, repo: str, csproj: str, dll_name: str, work_dir: Path, build_num: str):
    api_url = "https://" + "api.github" + f".com/repos/{repo}/releases/latest"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "emby-spk-builder",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        req = urllib.request.Request(api_url, headers=headers)
        with urllib.request.urlopen(req, timeout=20) as resp:
            release = json.loads(resp.read().decode("utf-8"))
        tag = release.get("tag_name", "1.0.0")
        release_body = flatten_text(release.get("body", ""))
        zip_url = release.get("zipball_url")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        tags_url = "https://" + "api.github" + f".com/repos/{repo}/tags"
        treq = urllib.request.Request(tags_url, headers=headers)
        with urllib.request.urlopen(treq, timeout=20) as resp:
            tags = json.loads(resp.read().decode("utf-8"))
        if not tags:
            raise RuntimeError(f"No releases or tags found for {repo}")
        tag = tags[0]["name"]
        release_body = ""
        zip_url = tags[0]["zipball_url"]
    if not zip_url:
        raise RuntimeError(f"No source zipball_url found for {repo}")

    print(f"  Downloading source archive ({tag}) from {repo}...")
    dl_req = urllib.request.Request(zip_url, headers=headers)
    with urllib.request.urlopen(dl_req, timeout=60) as resp:
        blob = resp.read()

    src_dir = work_dir / "src"
    src_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        zf.extractall(src_dir)

    proj_matches = list(src_dir.rglob(csproj))
    if not proj_matches:
        raise RuntimeError(f"{csproj} not found in source archive for {repo}")

    custom_thumb = ICONS_DIR / f"{pkg_id}_thumb.png"
    if custom_thumb.is_file():
        for t in src_dir.rglob("thumb.png"):
            shutil.copy2(custom_thumb, t)
            print(f"  Replaced {t.relative_to(src_dir)} with {custom_thumb.name}")

    out_dir = work_dir / "build_out"
    print(f"  Compiling {csproj} with dotnet build...")
    subprocess.run(
        ["dotnet", "build", str(proj_matches[0]), "-c", "Release", "-o", str(out_dir)],
        check=True,
    )

    built_dll = out_dir / dll_name
    if not built_dll.is_file():
        matches = list(out_dir.rglob(dll_name))
        if not matches:
            raise RuntimeError(f"{dll_name} not produced after building {csproj}")
        built_dll = matches[0]

    final_dll = work_dir / dll_name
    shutil.copy2(built_dll, final_dll)
    return normalize_dsm_version(tag, build_num), [final_dll], release_body

def fetch_github_release(repo: str, asset_pattern, work_dir: Path, build_num: str):
    api_url = "https://api.github.com/repos/" + repo + "/releases/latest"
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
        api_url = f"https://api.github.com/repos/{owner_repo}/releases/tags/packages"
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
            if root_path.name in ("scripts", "WIZARD_UIFILES") and fpath.suffix == ".sh":
                os.chmod(fpath, 0o755)
            else:
                os.chmod(fpath, 0o644)


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def generate_ui_images(pkg_id: str, icon_72: Path, icon_256: Path, ui_images_dir: Path):
    ui_images_dir.mkdir(parents=True, exist_ok=True)
    base_src = icon_256 if icon_256.is_file() else icon_72

    for size in ICON_SIZES:
        out_path = ui_images_dir / f"{pkg_id}_{size}.png"
        explicit = ICONS_DIR / f"{pkg_id}_{size}.png"
        if explicit.is_file():
            shutil.copy2(explicit, out_path)
            continue

        if size == 72 and icon_72.is_file():
            shutil.copy2(icon_72, out_path)
            continue
        if size == 256 and icon_256.is_file():
            shutil.copy2(icon_256, out_path)
            continue

        if base_src.is_file():
            if Image is not None:
                with Image.open(base_src) as im:
                    resized = im.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
                    resized.save(out_path, format="PNG")
            else:
                shutil.copy2(base_src, out_path)


def load_plugin_translations(pkg_id: str) -> dict:
    tfile = TRANSLATIONS_DIR / f"{pkg_id}.json"
    if tfile.is_file():
        try:
            return json.loads(tfile.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"  [WARN] Failed reading {tfile}: {exc}")
    return {}


def build_package(plugin: dict, maintainer: str, repo_url: str, pages_url: str, build_num: str) -> dict:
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
        elif source == "github_build":
            version, dll_files, release_body = build_github_source(
                pkg_id,
                plugin["repo"],
                plugin["csproj"],
                plugin.get("dll_name", f"{pkg_id}.dll"),
                dl_dir,
                build_num,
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

        config_page = plugin.get("config_page", "").strip() or find_config_page_name(dll_files)
        if config_page:
            print(f"  Detected Emby settings page: {config_page}")

        stage = tmp_path / "stage"
        shutil.copytree(TEMPLATE_DIR, stage)

        upstream_repo = plugin.get("repo", "").strip("/")
        if upstream_repo:
            pkg_maintainer = upstream_repo.split("/")[0]
            pkg_maintainer_url = "https://github.com/" + upstream_repo
        else:
            pkg_maintainer = maintainer
            pkg_maintainer_url = "https://github.com/" + maintainer

        dsm_app_name = chr(46).join(["SYNO", "SDS", pkg_id, "Instance"])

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
            f'install_dep_packages="EmbyServer"\n'
            f'dsmuidir="ui"\n'
            f'dsmappname="{dsm_app_name}"\n'
        )
        for lang, text in sorted(translations.get("description", {}).items()):
            info_text += f'description_{lang}="{text.replace(chr(34), chr(92) + chr(34))}"\n'
        for lang, text in sorted(translations.get("display_name", {}).items()):
            info_text += f'displayname_{lang}="{text.replace(chr(34), chr(92) + chr(34))}"\n'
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
        payload_items = []
        for dll in dll_files:
            dest_dll = payload_dir / dll.name
            shutil.copy2(dll, dest_dll)
            os.chmod(dest_dll, 0o644)
            payload_items.append(dll.name)

        wizard_lang_dir = stage / "WIZARD_UIFILES" / "lang"
        if wizard_lang_dir.is_dir():
            dest_lang_dir = payload_dir / "lang"
            shutil.copytree(wizard_lang_dir, dest_lang_dir)
            os.chmod(dest_lang_dir, 0o755)
            for lang_file in dest_lang_dir.iterdir():
                if lang_file.is_file():
                    os.chmod(lang_file, 0o644)
            payload_items.append("lang")

        ui_dir = payload_dir / "ui"
        ui_dir.mkdir()
        generate_ui_images(pkg_id, icon_72, icon_256, ui_dir / "images")

        target_url = (
            f"/web/index.html#!/configurationpage?name={config_page}"
            if config_page
            else "/web/index.html#!/plugins"
        )
        root_url_key = chr(46) + "url"
        ui_config = {
            root_url_key: {
                dsm_app_name: {
                    "type": "url",
                    "allUsers": True,
                    "title": display_name,
                    "desc": f"{display_name} settings in Emby",
                    "icon": f"images/{pkg_id}_{{0}}.png",
                    "protocol": "http",
                    "port": "8096",
                    "url": target_url,
                }
            }
        }
        (ui_dir / "config").write_text(
            json.dumps(ui_config, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        payload_items.append("ui")

        package_tgz = stage / "package.tgz"
        subprocess.run(
            ["tar", "--format=gnu", "-czf", str(package_tgz), "-C", str(payload_dir), *payload_items],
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

        en_changelog = f"Updated {display_name} to {version}."
#        if release_body:
#            en_changelog = f"{en_changelog} {release_body}"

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
            "changelog": en_changelog,
        }

        if thumbnails:
            entry["thumbnail"] = thumbnails
        entry["_translations"] = translations
        return entry


def main():
    config = json.loads((ROOT_DIR / "plugins.json").read_text(encoding="utf-8"))
    maintainer = config.get("maintainer", "Maintainer")
    repo_url = config.get("repo_url", "").rstrip("/")
    pages_url = config.get("pages_url", "").rstrip("/")
    build_num = resolve_build_num()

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

    all_langs = set()
    for pkg in feed_packages:
        tr = pkg.get("_translations", {})
        all_langs.update(tr.get("display_name", {}).keys())
        all_langs.update(tr.get("description", {}).keys())

    base_packages = []
    for pkg in feed_packages:
        clean_pkg = {k: v for k, v in pkg.items() if k != "_translations"}
        base_packages.append(clean_pkg)

    index_data = {
        "packages": base_packages,
        "keyrings": [],
    }
    (DIST_DIR / "index.json").write_text(
        json.dumps(index_data, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    for lang in sorted(all_langs):
        lang_packages = []
        for pkg in feed_packages:
            tr = pkg.get("_translations", {})
            clean_pkg = {k: v for k, v in pkg.items() if k != "_translations"}
            clean_pkg["dname"] = tr.get("display_name", {}).get(lang, clean_pkg["dname"])
            clean_pkg["desc"] = tr.get("description", {}).get(lang, clean_pkg["desc"])
            cl_tpl = tr.get("changelog", {}).get(lang)
            if cl_tpl:
                clean_pkg["changelog"] = cl_tpl.format(
                    name=clean_pkg["dname"],
                    version=clean_pkg["version"],
                )
            lang_packages.append(clean_pkg)
        lang_index = {
            "packages": lang_packages,
            "keyrings": [],
        }
        (DIST_DIR / f"index_{lang}.json").write_text(
            json.dumps(lang_index, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    live_versions = fetch_live_versions(repo_url, pages_url)
    new_versions = {p["package"]: p["version"] for p in feed_packages}
    changed = live_versions != new_versions

    gh_output = os.environ.get("GITHUB_OUTPUT", "")
    if gh_output:
        with open(gh_output, "a", encoding="utf-8") as f:
            f.write(f"changed={'true' if changed else 'false'}\n")

    print(f"\nDone! Built {len(feed_packages)} package(s) into {DIST_DIR}/ (build={build_num})")
    print(f"Versions changed: {changed} (live={live_versions}, built={new_versions})")


if __name__ == "__main__":
    main()
