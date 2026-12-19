# Emby Server Plugins for Synology DSM 7

Native Synology Package Center (`.spk`) installers for third-party **Emby Server** plugins on **DSM 7.0+**.

Each package installs its plugin `.dll` directly into Emby Server with proper `emby:emby` permissions, remembers your optional Emby API key across all plugins, and automatically restarts Emby Server after installation, upgrades, or removal.

---

## Included Plugins

| Package | Upstream Source | Description |
| :--- | :--- | :--- |
| **Emby Kinopoisk.ru** (`EmbyKinopoiskRu`) | [luzmane/emby.kinopoisk.ru](https://github.com) | Kinopoisk.ru metadata, ratings, and artwork provider for Emby Server. |
| **Emby ISO Blu-ray** (`EmbyIsoBluray`) | [run51/emby-oppo-remote](https://github.com) | Blu-ray ISO playback and disc structure support for Emby Server. |

---

## Prerequisites

* **Synology DSM 7.0** or newer.
* **Emby Server** installed via Synology Package Center (must be installed before adding these plugins).

---

## Option 1: Install via Package Center Source (Recommended — Automatic Updates)

Adding this repository as a Package Source lets you install plugins in one click and receive automatic update notifications inside DSM Package Center.

1. Open **Package Center** in DSM.
2. Click **Settings** (top-right gear/button) and go to the **Package Sources** tab.
3. Click **Add** and enter:
   * **Name:** `Emby Community Plugins`
   * **Location:** `https://aceofsnakes.github.io/emby-plugin-spk/index.json`
4. Click **OK** to save.
5. Open the **Community** tab on the left sidebar of Package Center, find the plugin you want, and click **Install**.

---

## Option 2: Manual Installation (`.spk` File)

1. Download the latest `.spk` file for your plugin from the [Releases](../../releases) page.
2. Open **Package Center** in DSM and click **Manual Install** (top right).
3. Select the downloaded `.spk` file and click **Next**.
4. During the setup wizard:
   * *(Optional)* Paste an **Emby API Key** (generated in **Emby Dashboard → Advanced → API Keys**) and verify your **Emby HTTP Port** (default: `8096`).
   * Your API key is saved securely on the NAS and automatically pre-filled for any future plugin installs, upgrades, or uninstalls.
   * Leave the API key blank if you prefer to restart Emby Server manually.
5. Review the summary and click **Done**.

---

## Updating & Uninstalling

* **Upgrading:** When a new upstream plugin version is released, Package Center will show an **Update** button (or you can install a newer `.spk` manually). Your saved Emby API key and plugin settings are preserved automatically.
* **Uninstalling:** Open **Package Center → Installed**, select the plugin, and choose **Action → Uninstall**. The `.dll` is cleanly removed from Emby Server and Emby restarts automatically if your API key is configured.

---

## Adding More Plugins (For Contributors)

1. Add a new entry to `plugins.json` (`"source": "github"` for GitHub Releases or `"source": "local"` for local `.dll` files in `local_dlls/`).
2. *(Optional)* Add `<PackageId>_72.png` and `<PackageId>_256.png` icons inside `icons/`.
3. Run `python3 build.py` locally or push to `main` to trigger the GitHub Actions release workflow.
