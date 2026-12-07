"use strict";
// Shared helpers for all LibreDuck background scripts.

const PRIVATE_STORE = "firefox-private";
const SECOND_LEVEL = new Set(["co", "com", "org", "net", "gov", "ac", "edu", "ne", "or", "go"]);
const DEFAULT_SETTINGS = {
  duckPlayer: "ask",        // ask | always | never
  clearOnStart: false,      // burn everything (except Fireproof sites) each time the browser starts
  ampProtection: true,      // open the real page instead of Google AMP copies
  stripTracking: true,      // remove tracking parameters from links
};

function hostOf(url) {
  try {
    const u = new URL(url);
    if (!/^https?:$/.test(u.protocol)) return null;
    return u.hostname.replace(/^www\./, "");
  } catch (e) {
    return null;
  }
}

// Host with non-default port (matches Firefox's principal.hostPort for localStorage/IndexedDB cleanup).
function hostPortOf(url) {
  try {
    const u = new URL(url);
    if (!/^https?:$/.test(u.protocol)) return null;
    return u.host.replace(/^www\./, "");
  } catch (e) {
    return null;
  }
}

// Rough registrable domain (eTLD+1): mail.google.com -> google.com, www.bbc.co.uk -> bbc.co.uk
function siteOf(host) {
  if (!host) return null;
  if (/^[\d.]+$/.test(host) || host.includes(":")) return host;
  const parts = host.split(".");
  if (parts.length <= 2) return host;
  const tld = parts[parts.length - 1];
  const sld = parts[parts.length - 2];
  const n = tld.length === 2 && SECOND_LEVEL.has(sld) ? 3 : 2;
  return parts.slice(-n).join(".");
}

async function safely(label, fn) {
  try {
    return await fn();
  } catch (e) {
    console.warn("LibreDuck:", label, e);
  }
}

let settingsCache = { ...DEFAULT_SETTINGS };
async function loadSettings() {
  const { settings = {} } = await browser.storage.local.get("settings");
  settingsCache = { ...DEFAULT_SETTINGS, ...settings };
  return settingsCache;
}
async function saveSettings(patch) {
  settingsCache = { ...settingsCache, ...patch };
  await browser.storage.local.set({ settings: settingsCache });
  return settingsCache;
}
function settings() {
  return settingsCache;
}
loadSettings();
