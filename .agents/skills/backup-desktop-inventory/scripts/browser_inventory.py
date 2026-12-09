"""Read installed browser add-ons and portable preferences from local profiles."""

import configparser
import json
import re
from pathlib import Path


CHROMIUM_ROOTS = (
    "google-chrome", "google-chrome-beta", "google-chrome-unstable", "google-chrome-for-testing", "chromium",
    "BraveSoftware/Brave-Browser", "BraveSoftware/Brave-Browser-Beta", "BraveSoftware/Brave-Browser-Nightly",
    "microsoft-edge", "microsoft-edge-beta", "microsoft-edge-dev",
    "vivaldi", "vivaldi-snapshot", "opera", "opera-beta", "thorium",
    "ungoogled-chromium", "cromite", "zenith", "falkon",
)
GECKO_ROOTS = (".mozilla/firefox", ".config/mozilla/firefox", ".zen", ".librewolf",
               ".waterfox", ".floorp", ".mozilla/seamonkey")
CHROME_ID = re.compile(r"[a-p]{32}")
ADDON_ID = re.compile(r"[a-zA-Z0-9_.+@{}-]{1,180}")
LOCALE = re.compile(r"[a-zA-Z0-9_-]+(?:\s*,\s*[a-zA-Z0-9_-]+)*")

CHROMIUM_PREFS = (
    "autofill.profile_enabled", "autofill.credit_card_enabled",
    "bookmark_bar.show_on_all_tabs", "browser.show_home_button",
    "browser.check_default_browser", "credentials_enable_service",
    "download.prompt_for_download", "extensions.ui.developer_mode",
    "net.network_prediction_options", "profile.cookie_controls_mode",
    "profile.default_content_setting_values.cookies",
    "profile.default_content_setting_values.notifications",
    "profile.default_content_setting_values.popups",
    "profile.password_manager_enabled", "safebrowsing.enabled",
    "safebrowsing.enhanced", "session.restore_on_startup",
    "spellcheck.use_spelling_service", "translate.enabled",
    "intl.accept_languages", "spellcheck.dictionaries",
)
GECKO_PREFS = (
    "browser.download.useDownloadDir", "browser.link.open_newwindow",
    "browser.newtabpage.enabled", "browser.search.suggest.enabled",
    "browser.sessionstore.resume_from_crash", "browser.startup.page",
    "browser.tabs.warnOnClose", "browser.theme.content-theme",
    "browser.theme.toolbar-theme", "browser.urlbar.suggest.history",
    "browser.urlbar.suggest.searches", "dom.disable_open_during_load",
    "intl.accept_languages", "intl.locale.requested", "layout.spellcheckDefault",
    "media.videocontrols.picture-in-picture.enabled", "network.cookie.cookieBehavior",
    "permissions.default.desktop-notification", "privacy.clearOnShutdown.cache",
    "privacy.clearOnShutdown.cookies", "privacy.donottrackheader.enabled",
    "privacy.globalprivacycontrol.enabled", "privacy.trackingprotection.enabled",
    "signon.rememberSignons", "toolkit.legacyUserProfileCustomizations.stylesheets",
)


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def at(value, *keys):
    for key in keys:
        value = value.get(key) if isinstance(value, dict) else None
    return value


def safe_text(value):
    if isinstance(value, str):
        return "".join(c for c in value if c.isprintable()).strip()[:200]
    return ""


def preferences(values, keys):
    result = {}
    for key in keys:
        value = values(key)
        if type(value) in (bool, int):
            result[key] = value
        elif key.startswith("intl.") and isinstance(value, str) and LOCALE.fullmatch(value):
            result[key] = value
        elif key == "spellcheck.dictionaries" and isinstance(value, list):
            result[key] = [lang for lang in value if isinstance(lang, str) and LOCALE.fullmatch(lang)]
    return result


def chromium_manifest(profile, extension_id, metadata):
    manifest = metadata.get("manifest") or {}
    directory = profile / "Extensions" / extension_id
    versions = sorted(directory.glob("*/manifest.json"), reverse=True)
    configured_path = metadata.get("path")
    if metadata.get("location") in (4, 8) and isinstance(configured_path, str):
        unpacked = Path(configured_path)
        if unpacked.is_absolute() and (unpacked / "manifest.json").is_file():
            versions.insert(0, unpacked / "manifest.json")
    for path in versions:
        stored = read_json(path) or {}
        if not manifest or stored.get("version") == manifest.get("version"):
            manifest = stored
            name = manifest.get("name", "")
            match = re.fullmatch(r"__MSG_(.+)__", name) if isinstance(name, str) else None
            locale = manifest.get("default_locale", "")
            if match and isinstance(locale, str) and re.fullmatch(r"[\w-]+", locale):
                messages = read_json(path.parent / "_locales" / locale / "messages.json") or {}
                localized = at(messages, match[1], "message")
                if localized:
                    return {**manifest, "name": localized}
            break
    return manifest


def chromium_profile(profile, stock_addons=()):
    standard = read_json(profile / "Preferences") or {}
    secure = read_json(profile / "Secure Preferences") or {}
    registered = (at(standard, "extensions", "settings") or {}).copy()
    for key, value in (at(secure, "extensions", "settings") or {}).items():
        registered[key] = {**registered.get(key, {}), **value}
    extensions = profile / "Extensions"
    if extensions.is_dir():
        for folder in extensions.iterdir():
            if folder.is_dir() and CHROME_ID.fullmatch(folder.name):
                registered.setdefault(folder.name, {})

    addons = []
    pinned = at(standard, "extensions", "pinned_extensions")
    if not isinstance(pinned, list):
        pinned = at(secure, "extensions", "pinned_extensions")
    for extension_id, metadata in sorted(registered.items()):
        if (not CHROME_ID.fullmatch(extension_id) or metadata.get("location") in (5, 10)
                or metadata.get("was_installed_by_default") or metadata.get("was_installed_by_oem")):
            continue
        if extension_id in stock_addons and metadata.get("location") in (7, 9):
            continue
        manifest = chromium_manifest(profile, extension_id, metadata)
        if not manifest and not metadata.get("location"):
            continue
        entry = {"id": extension_id}
        for key in ("name", "version"):
            if value := safe_text(manifest.get(key)):
                entry[key] = value
        if metadata.get("from_webstore"):
            entry["source"] = "web-store"
        elif metadata.get("location") in (4, 8):
            entry["source"] = "unpacked"
        elif metadata.get("location") in (7, 9):
            entry["source"] = "policy"
        reasons = metadata.get("disable_reasons")
        state = metadata.get("state")
        if type(state) is int:
            entry["enabled"] = state == 1
        elif metadata.get("location"):
            entry["enabled"] = not reasons
        if isinstance(pinned, list):
            entry["pinned"] = extension_id in pinned
        for key, source in (("incognito", "incognito"), ("file_access", "newAllowFileAccess"),
                            ("withholding_permissions", "withholding_permissions")):
            if type(metadata.get(source)) is bool:
                entry[key] = metadata[source]
        addons.append(entry)
    return {
        "extensions": addons,
        "preferences": preferences(lambda key: at(standard, *key.split(".")), CHROMIUM_PREFS),
    }


def gecko_profile(profile):
    registered = read_json(profile / "extensions.json") or {}
    permissions = read_json(profile / "extension-permissions.json") or {}
    addons = []
    for addon in registered.get("addons", []):
        extension_id = addon.get("id", "")
        if (not ADDON_ID.fullmatch(extension_id) or addon.get("isSystem") or addon.get("isBuiltin")
                or addon.get("location") in ("app-builtin", "app-system-addons", "app-system-defaults")
                or addon.get("type") not in ("extension", "theme", "dictionary", "locale")):
            continue
        entry = {"id": extension_id, "type": addon["type"], "enabled": addon.get("active") is True}
        for key, value in (("name", at(addon, "defaultLocale", "name")), ("version", addon.get("version"))):
            if label := safe_text(value):
                entry[key] = label
        if type(addon.get("applyBackgroundUpdates")) is int:
            entry["auto_update_mode"] = addon["applyBackgroundUpdates"]
        allowed = at(permissions, extension_id, "permissions")
        if isinstance(allowed, list):
            entry["private_browsing"] = "internal:privateBrowsingAllowed" in allowed
        addons.append(entry)

    values = {}
    for filename in ("prefs.js", "user.js"):
        path = profile / filename
        if not path.is_file():
            continue
        for key, raw in re.findall(r'^user_pref\("([^"]+)",\s*(.*?)\);\s*$', path.read_text(encoding="utf-8"), re.M):
            if key in GECKO_PREFS:
                try:
                    values[key] = json.loads(raw)
                except ValueError:
                    continue
    return {
        "extensions": sorted(addons, key=lambda item: item["id"]),
        "preferences": preferences(values.get, GECKO_PREFS),
    }


def gecko_profiles(root):
    config = configparser.ConfigParser(interpolation=None)
    config.read(root / "profiles.ini", encoding="utf-8")
    found = []
    for section in config.sections():
        if section.startswith("Profile") and (value := config[section].get("path")):
            path = Path(value)
            found.append((section, path if path.is_absolute() else root / path))
    if not found:
        found = [(f"Profile{i}", path) for i, path in enumerate(sorted(root.iterdir()))
                 if (path / "prefs.js").is_file()]
    return found


def omarchy_chromium_defaults(omarchy):
    policy_root = omarchy / "default/chromium/policies"
    addons = set()
    for path in sorted(policy_root.glob("*.json")):
        policy = read_json(path) or {}
        addons.update(
            key for key, settings in policy.get("ExtensionSettings", {}).items()
            if CHROME_ID.fullmatch(key) and settings.get("installation_mode") in ("force_installed", "normal_installed")
        )
    hosts = {path.stem for path in (omarchy / "default/chromium/native-messaging-hosts").glob("*.json")}
    return addons, hosts


def managed_appearance(browser):
    policy_roots = {
        "google-chrome": Path("/etc/opt/chrome/policies/managed"),
        "chromium": Path("/etc/chromium/policies/managed"),
    }
    root = policy_roots.get(browser)
    if root is None:
        return {}
    appearance = {}
    for path in sorted(root.glob("*.json")):
        policy = read_json(path) or {}
        if policy.get("BrowserColorScheme") in ("device", "light", "dark"):
            appearance["BrowserColorScheme"] = policy["BrowserColorScheme"]
        color = policy.get("BrowserThemeColor")
        if isinstance(color, str) and re.fullmatch(r"#[\da-fA-F]{6}", color):
            appearance["BrowserThemeColor"] = color
    return appearance


def browser_inventory(home, config, extra_roots, omarchy=Path("/usr/share/omarchy")):
    """Map profile roots without saving account names or full profile paths."""
    bases = [("native", home, config)]
    for package in sorted((home / ".var/app").glob("*")):
        if package.is_dir():
            bases.append((f"flatpak:{package.name}", package, package / "config"))
    for package in sorted((home / "snap").glob("*")):
        for scope in ("common", "current"):
            base = package / scope
            if base.is_dir():
                bases.append((f"snap:{package.name}", base, base / ".config"))

    roots = [(scope, name.split("/")[-1], cfg / name, "chromium")
             for scope, _, cfg in bases for name in CHROMIUM_ROOTS]
    roots += [(scope, name.split("/")[-1].lstrip("."), base / name, "gecko")
              for scope, base, _ in bases for name in GECKO_ROOTS]
    for root in extra_roots:
        family = "gecko" if (root / "profiles.ini").is_file() else "chromium"
        roots.append(("custom", root.name, root, family))

    browsers = []
    seen = set()
    stock_addons, stock_hosts = omarchy_chromium_defaults(omarchy)
    for scope, name, root, family in roots:
        if not root.is_dir() or root.resolve() in seen:
            continue
        seen.add(root.resolve())
        if family == "gecko":
            profiles = gecko_profiles(root)
        else:
            profiles = [(p.name, p) for p in sorted(root.iterdir())
                        if (p / "Preferences").is_file() and p.name not in ("System Profile", "Guest Profile")]
        for i, (label, profile) in enumerate(profiles):
            if not profile.is_dir():
                continue
            if not re.fullmatch(r"Default|Profile ?[0-9]+", label):
                label = f"profile-{i + 1}"
            info = gecko_profile(profile) if family == "gecko" else chromium_profile(profile, stock_addons)
            usage = ("History", "Bookmarks") if family == "chromium" else ("places.sqlite",)
            if not (info["extensions"] or info["preferences"] or any((profile / file).is_file() for file in usage)):
                continue
            hosts = {path.stem for path in (root / "NativeMessagingHosts").glob("*.json")}
            if family == "chromium":
                hosts -= stock_hosts
            appearance = managed_appearance(name) if scope == "native" else {}
            browsers.append({"browser": name, "scope": scope, "profile": label,
                             "native_messaging_hosts": sorted(hosts),
                             **({"managed_appearance": appearance} if appearance else {}), **info})
    return sorted(browsers, key=lambda item: (item["scope"], item["browser"], item["profile"]))
