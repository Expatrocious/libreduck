// LibreDuck profile settings. Written by install.sh: re-running it rewrites this file.
// Your own changes go in user-overrides.js in this folder; install.sh adds that file at the end.

// Reopen tabs from last time (fresh profile opens the LibreDuck start page).
user_pref("browser.startup.page", 3);
user_pref("browser.startup.homepage", "@HOMEPAGE@");
user_pref("browser.startup.homepage_override.mstone", "ignore");
user_pref("browser.sessionstore.privacy_level", 0);

// Keep history and logins until you press the Fire Button.
// (LibreWolf on its own clears everything each time it closes.)
user_pref("privacy.sanitize.sanitizeOnShutdown", false);
user_pref("privacy.clearOnShutdown_v2.browsingHistoryAndDownloads", false);
user_pref("privacy.clearOnShutdown_v2.cookiesAndStorage", false);
user_pref("privacy.clearOnShutdown_v2.cache", false);
user_pref("privacy.clearOnShutdown_v2.formdata", false);
user_pref("privacy.clearOnShutdown_v2.historyFormDataAndDownloads", false);
user_pref("privacy.clearOnShutdown_v2.downloads", false);
user_pref("privacy.clearOnShutdown_v2.siteSettings", false);
user_pref("privacy.clearOnShutdown.cookies", false);
user_pref("privacy.clearOnShutdown.cache", false);
user_pref("privacy.clearOnShutdown.history", false);
user_pref("privacy.clearOnShutdown.offlineApps", false);
user_pref("privacy.clearOnShutdown.sessions", false);
user_pref("browser.privatebrowsing.autostart", false);
user_pref("browser.cache.disk.enable", true);
user_pref("browser.formfill.enable", true);

// DuckDuckGo-style everyday privacy and convenience.
user_pref("browser.search.suggest.enabled", true);
user_pref("browser.urlbar.suggest.searches", true);
user_pref("signon.rememberSignons", true);
user_pref("signon.autofillForms", true);
user_pref("extensions.formautofill.addresses.enabled", true);
user_pref("cookiebanners.service.mode", 1);
user_pref("cookiebanners.service.mode.privateBrowsing", 1);
user_pref("privacy.globalprivacycontrol.enabled", true);

// Fire Windows use Firefox containers (erased automatically on close).
user_pref("privacy.userContext.enabled", true);
user_pref("privacy.userContext.ui.enabled", true);

// Built-in AI chatbot sidebar (Claude by default; switchable in sidebar, beside local Ollama Ask).
user_pref("browser.ai.control.sidebarChatbot", "available");
user_pref("browser.ml.chat.enabled", true);
user_pref("browser.ml.chat.sidebar", true);
user_pref("browser.ml.chat.page", true);
user_pref("browser.ml.chat.menu", true);
user_pref("browser.ml.chat.shortcuts", true);
user_pref("browser.ml.chat.provider", "https://claude.ai/new");
user_pref("sidebar.revamp", true);
user_pref("sidebar.main.tools", "aichat,history,bookmarks");
user_pref("sidebar.visibility", "always-show");

// LibreDuck's own add-on loads from this profile folder. It isn't signed by Mozilla.
user_pref("extensions.autoDisableScopes", 0);
user_pref("extensions.enabledScopes", 15);
// Check the profile's own add-ons for changes at every start. LibreDuck's add-on is a folder that
// install.sh replaces; without this the browser started the old copy, noticed the new one only
// afterwards and swapped it in mid-startup, which left a selected start page loading forever (or
// closed it). With it, an update is picked up before any window opens.
user_pref("extensions.startupScanScopes", 1);
user_pref("xpinstall.signatures.required", false);

// Always show the Chrome-style Extensions button on the top toolbar.
user_pref("extensions.unifiedExtensions.button.always_visible", true);

// LibreWolf turns on the browser's new built-in Fire button. LibreDuck's own Fire Button (the
// add-on: Fireproof sites, Fire Windows, the purple private burn) does that job, so keep one flame.
user_pref("browser.fireButton.enabled", false);

// Dark browser, dark pages, and bigger toolbar buttons (userChrome.css).
user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);
user_pref("ui.systemUsesDarkTheme", 1);
user_pref("browser.theme.content-theme", 2);
user_pref("browser.in-content.dark-mode", true);
user_pref("layout.css.prefers-color-scheme.content-override", 0);
user_pref("browser.display.background_color", "#17161c");
user_pref("browser.display.foreground_color", "#f0f0f4");
user_pref("browser.display.use_system_colors", false);

// Smart fingerprint protection without forcing websites into light mode.
// ./install.sh --strict enables full resistFingerprinting instead (websites stay light).
user_pref("privacy.resistFingerprinting", @RFP@);
user_pref("privacy.fingerprintingProtection", true);
user_pref("privacy.fingerprintingProtection.pbmode", true);

// 3D graphics (WebGL) for web games such as YouTube Playables and Google's Pillowfort, and for
// maps. LibreWolf blocks WebGL behind a per-site prompt it keeps hidden (only a small address-bar
// icon), so games just fail. DuckDuckGo's browser allows WebGL too, and the fingerprinting
// protection above still reports a generic graphics card. ./install.sh --strict keeps the prompt.
user_pref("librewolf.webgl.prompt", @WEBGL_PROMPT@);
