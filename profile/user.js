// LibreDuck profile settings. Written by install.sh: re-running it rewrites this file.
// Your own changes go in user-overrides.js in this folder; install.sh adds that file at the end.

// Start on the home page, which LibreDuck shows as its start page (the same page as a new tab).
user_pref("browser.startup.page", 1);
user_pref("browser.startup.homepage", "@HOMEPAGE@");
user_pref("browser.startup.homepage_override.mstone", "ignore");

// Keep history and logins until you press the fire button.
// (LibreWolf on its own clears everything each time it closes.)
user_pref("privacy.sanitize.sanitizeOnShutdown", false);
user_pref("privacy.clearOnShutdown_v2.browsingHistoryAndDownloads", false);
user_pref("privacy.clearOnShutdown_v2.cookiesAndStorage", false);
user_pref("privacy.clearOnShutdown_v2.cache", false);
user_pref("privacy.clearOnShutdown_v2.formdata", false);
user_pref("browser.privatebrowsing.autostart", false);

// LibreDuck's own add-on loads from this profile folder. It isn't signed by Mozilla.
user_pref("extensions.autoDisableScopes", 0);
user_pref("extensions.enabledScopes", 15);
user_pref("xpinstall.signatures.required", false);

// Dark browser, dark pages.
user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);
user_pref("ui.systemUsesDarkTheme", 1);
user_pref("browser.theme.content-theme", 2);
user_pref("browser.in-content.dark-mode", true);
user_pref("layout.css.prefers-color-scheme.content-override", 0);
user_pref("browser.display.background_color", "#0c1210");
user_pref("browser.display.foreground_color", "#ededed");
user_pref("browser.display.use_system_colors", false);

// LibreWolf's fingerprint resistance makes every website light, so LibreDuck turns it off.
// ./install.sh --strict keeps it on (websites stay light).
user_pref("privacy.resistFingerprinting", @RFP@);
