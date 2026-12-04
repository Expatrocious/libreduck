"use strict";
// Link protection, like DuckDuckGo's: open the publisher's real page instead of Google AMP copies,
// and strip tracking parameters from links you open.

const TRACKING_PARAMS = new Set([
  "fbclid", "gclid", "gclsrc", "dclid", "gbraid", "wbraid", "msclkid", "yclid", "twclid", "ttclid", "li_fat_id",
  "igshid", "igsh", "mc_cid", "mc_eid", "_hsenc", "_hsmi", "__hssc", "__hstc", "__hsfp", "hsCtaTracking",
  "mkt_tok", "vero_id", "vero_conv", "oly_anon_id", "oly_enc_id", "rb_clickid", "s_cid", "ml_subscriber",
  "ml_subscriber_hash", "srsltid", "_openstat", "wickedid", "epik", "ck_subscriber_id", "spm",
]);
const TRACKING_PREFIXES = ["utm_", "pk_", "mtm_", "piwik_", "hmb_", "ga_"];
// Sites where removing parameters would break the page.
const PARAM_EXEMPT = /(^|\.)(google\.[a-z.]+|youtube\.com|youtu\.be|spotify\.com|accounts\.[a-z.]+|login\.[a-z.]+)$/;

function ampTarget(url) {
  let m = url.match(/^https?:\/\/(?:www\.)?google\.[a-z.]+\/amp\/s\/(.+)$/i);
  if (m) return "https://" + decodeURIComponent(m[1]);
  m = url.match(/^https?:\/\/[^/]+\.cdn\.ampproject\.org\/[cv]\/(s\/)?(.+)$/i);
  if (m) return (m[1] ? "https://" : "http://") + m[2];
  return null;
}

function stripParams(url) {
  let u;
  try {
    u = new URL(url);
  } catch (e) {
    return null;
  }
  if (PARAM_EXEMPT.test(u.hostname)) return null;
  let changed = false;
  for (const key of [...u.searchParams.keys()]) {
    const k = key.toLowerCase();
    if (TRACKING_PARAMS.has(k) || TRACKING_PREFIXES.some((p) => k.startsWith(p))) {
      u.searchParams.delete(key);
      changed = true;
    }
  }
  return changed ? u.toString() : null;
}

browser.webRequest.onBeforeRequest.addListener(
  (d) => {
    const s = settings();
    if (s.ampProtection) {
      const t = ampTarget(d.url);
      if (t && t !== d.url) return { redirectUrl: t };
    }
    if (s.stripTracking) {
      const t = stripParams(d.url);
      if (t) return { redirectUrl: t };
    }
    return {};
  },
  { urls: ["http://*/*", "https://*/*"], types: ["main_frame"] },
  ["blocking"]
);
