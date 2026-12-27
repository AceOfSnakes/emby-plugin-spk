# Emby Server Plugins for Synology DSM 7

![Emby Plugin Icon](icons/PACKAGE_ICON_256.PNG)

Native Synology Package Center (`.spk`) installers for third-party **Emby Server** plugins on **DSM 7.0+**.

Each package supports **22 Synology DSM languages** (localized Package Center metadata, setup/upgrade/uninstall wizards, and status messages), installs its plugin `.dll` directly into Emby Server with proper `emby:emby` permissions, adds a direct shortcut to the plugin's settings page in the **DSM Main Menu**, remembers your optional Emby API key across all plugins, and automatically restarts Emby Server after installation, upgrades, or removal.

---

## Included Plugins

| Package | Upstream Source | Description |
| :--- | :--- | :--- |
| **Emby Kinopoisk.ru** (`EmbyKinopoiskRu`) | [luzmane/emby.kinopoisk.ru](https://github.com/luzmane/emby.kinopoisk.ru) | Kinopoisk.ru metadata, ratings, and artwork provider for Emby Server. |
| **Emby Kinopoisk Trailers** (`EmbyKinopoiskTrailers`) | [luzmane/emby.kinopoisk.trailers](https://github.com/luzmane/emby.kinopoisk.trailers) | Kinopoisk.ru trailer channel and intro downloader for Emby Server. |
| **Emby Icons** (`EmbyIcons`) | [yocksers/EmbyIcons](https://github.com/yocksers/EmbyIcons) | Displays informational icon overlays (audio, subtitles, resolution, codecs, HDR, ratings) on posters in Emby Server.
---

## Multi-Language Support

Package descriptions, setup/upgrade/uninstall wizards, and installation status logs automatically adapt to your **Synology DSM display language** across **22 languages**:

`chs`, `cht`, `csy`, `dan`, `enu` (English fallback), `fin`, `fre`, `ger`, `hun`, `ita`, `jpn`, `krn`, `nld`, `nor`, `plk`, `ptb`, `ptg`, `rus`, `spn`, `sve`, `tha`, and `trk` (plus `ukr` string files).

* **Pre-Install Community Feed Localization:** Alongside the default English `index.json`, GitHub Pages also publishes per-language feeds at `https://aceofsnakes.github.io/emby-plugin-spk/index.<lang>.json` (e.g., `index_rus.json`, `index_ger.json`) so reverse proxies, Synology Web Station rules, or serverless workers can route DSM's `?language=<lang>` query parameter dynamically.

#### Optional: Synology Web Station Nginx Proxy for Pre-Install Feed Localization

Because GitHub Pages serves static files, DSM Package Center displays the default English feed in the **Community** tab prior to installation. If you want pre-install titles and descriptions in the **Community** tab to adapt automatically to DSM's `?language=<lang>` query parameter without storing local `.json` files on your NAS, add the following location rules to new Web Station Nginx configuration (e.g., `/etc/nginx/conf.d/www.emby_spk.conf`), reload Nginx (`sudo nginx -t && sudo nginx -s reload`), and point Package Center to `http://127.0.0.1/emby/index.json`:

```nginx
location = /emby/index.json {
    set $gh_path /emby-plugin-spk/index.json;
    if ($arg_language ~* "^([a-z]{3})$") {
        set $gh_path /emby-plugin-spk/index_$1.json;
    }
    if ($arg_language ~* "^enu$") {
        set $gh_path /emby-plugin-spk/index.json;
    }

    set $args "";
    resolver 8.8.8.8 1.1.1.1 valid=300s;
    proxy_ssl_server_name on;
    proxy_set_header Host aceofsnakes.github.io;
    proxy_set_header Accept-Encoding "";
    proxy_pass https://aceofsnakes.github.io$gh_path;

    proxy_intercept_errors on;
    error_page 404 = @gh_fallback;
}

location @gh_fallback {
    set $args "";
    resolver 8.8.8.8 1.1.1.1 valid=300s;
    proxy_ssl_server_name on;
    proxy_set_header Host aceofsnakes.github.io;
    proxy_set_header Accept-Encoding "";
    proxy_pass https://aceofsnakes.github.io/emby-plugin-spk/index.json;
}
```
## Prerequisites

* **Synology DSM 7.0** or newer.
* **Emby Server** installed via Synology Package Center (must be installed before adding these plugins).

---

## Option 1: Install via Package Center Source (Recommended — Automatic Updates)

Adding this repository as a Package Source lets you install plugins in one click and receive automatic updates inside DSM Package Center.

1. Open **Package Center** in DSM.
2. Click **Settings** (top-right gear/button) and go to the **Package Sources** tab.
3. Click **Add** and enter:
   * **Name:** `Emby Community Plugins`
   * **Location:** 
      - For github `https://aceofsnakes.github.io/emby-plugin-spk/index.json`
      - For NAS nginx proxy `http://127.0.0.1/emby/index.json`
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

## Configuring & Using Installed Plugins

* **Quick Settings Shortcut:** Once installed, open the **DSM Main Menu** (top-left icon) and click the plugin's icon to jump straight to its configuration page inside Emby Server (default port `8096`).
* **Emby Library Setup:** Enable the plugin in **Emby Dashboard → Library** (for metadata/artwork providers) or configure its API tokens under **Emby Dashboard → Plugins → My Plugins**.
* *(Tip: For **Emby Kinopoisk.ru**, register your own personal API token for `poiskkino.dev` or `kinopoiskapiunofficial.tech` in the plugin settings to avoid hitting shared daily rate limits.)*

---

## Updating & Uninstalling

* **Automatic & Manual Upgrades:** Package Center checks for new releases on its own schedule, or you can upload a newer `.spk` manually. Upgrades run in the background without prompting for your API key again, and your plugin settings stay intact.
* **Force an Immediate Feed Refresh:** If you do not want to wait for DSM's cache timer, open **Package Center → Settings → Package Sources**, edit the **Emby Community Plugins** entry, add a trailing space to the **Name** field, and click **OK**. DSM automatically trims the trailing space when saving while immediately reloading the feed.
* **Uninstalling:** Open **Package Center → Installed**, select the plugin, and choose **Action → Uninstall**. The `.dll` is removed from Emby Server and Emby restarts automatically if an API key is saved.

---

### Adding More Plugins (For Contributors)

1. **Add a new entry to `plugins.json`:**
   * Use `"source": "github"` (with `"repo": "owner/repo"` and optional `"asset_pattern"`) to pull the latest precompiled `.dll` or `.zip` automatically from GitHub Releases.
   * Use `"source": "github_build"` (with `"repo": "owner/repo"`, `"csproj": "<Project>.csproj"`, and `"dll_name": "<Plugin>.dll"`) to download the latest GitHub release or tag source archive and compile the `.dll` automatically with `.NET 8`.
   * Or use `"source": "local"` (with `"local_file": "Plugin.dll"` and `"version": "1.0.0"`) for `.dll` files placed in `local_dlls/`.
   * *(Optional)* Add `"config_page": "<page_name>"` only if auto-detection from the `.dll` needs an explicit Emby settings page name.
2. *(Optional)* **Add `translations/<PackageId>.json`** with `display_name`, `description`, and `changelog` templates (`{name}`, `{version}`) per DSM language code to localize `INFO` metadata and per-language `index_<lang>.json` feeds.
3. *(Optional)* **Add custom icons in `icons/`:**
   * `<PackageId>_72.png` and `<PackageId>_256.png` for Synology Package Center and the DSM Main Menu (defaults to `PACKAGE_ICON.PNG` and `PACKAGE_ICON_256.PNG` if omitted).
   * `<PackageId>_thumb.png` (16:9) when using `"source": "github_build"` to replace the plugin's embedded `thumb.png` card in the Emby Server dashboard before compilation.
4. **Bump `VERSION`** (e.g., `00014` → `00015`) only if you modified packaging/icons/translations and want existing upstream plugin versions to trigger an update in DSM Package Center (new plugin entries trigger releases automatically).
5. **Test locally or publish:**
   * Run `python3 build.py` locally to verify the generated `.spk` packages, `dist/index.json`, and `dist/index_<lang>.json` feeds.
   * Push to `main` to trigger the GitHub Actions workflow, which automatically builds the `.spk` packages, updates the `packages` release assets and source archives, and deploys `index.json`, `index_<lang>.json`, and icons to GitHub Pages.
