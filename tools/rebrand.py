#!/usr/bin/env python3
"""Rebrands LibreDuck's copy of LibreWolf's browser files. Called by install.sh.

It never changes the LibreWolf install. It reads LibreWolf's browser/omni.ja, renames the product
in the interface text (LibreWolf -> LibreDuck), swaps in the duck artwork, and writes the result,
plus the window icons and the distribution settings, into LibreDuck's own copy.

usage: rebrand.py --librewolf /usr/lib/librewolf --out ~/.local/lib/libreduck.new --icons icons/
"""
import argparse
import base64
import json
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

TEXT_TYPES = {".ftl", ".properties", ".dtd", ".xhtml"}
OLD, NEW = b"LibreWolf", b"LibreDuck"
REPO = "https://github.com/Expatrocious/libreduck"
WORDMARK = ('<svg xmlns="http://www.w3.org/2000/svg" width="336" height="48" viewBox="0 0 336 48">'
            '<text x="0" y="36" font-family="sans-serif" font-size="36" font-weight="700" '
            'fill="context-fill">LibreDuck</text></svg>\n')


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def duck_png(icons, width, height, scratch):
    """The duck artwork for a width x height slot."""
    exact = icons / (f"libreduck-{width}.png" if width == height else f"about-{width}x{height}.png")
    if exact.exists():
        return exact
    biggest = icons / "libreduck-512.png"
    magick = shutil.which("magick") or shutil.which("convert")
    if magick:  # a size LibreWolf added later: render it
        out = scratch / f"duck-{width}x{height}.png"
        subprocess.run([magick, str(biggest), "-resize", f"{width}x{height}", "-background", "none",
                        "-gravity", "center", "-extent", f"{width}x{height}", f"PNG32:{out}"], check=True)
        return out
    sizes = sorted(int(p.stem.split("-")[1]) for p in icons.glob("libreduck-*.png"))
    for size in sizes:
        if size >= max(width, height):
            return icons / f"libreduck-{size}.png"
    return biggest


def duck_svg(png, size):
    data = base64.b64encode(png.read_bytes()).decode()
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}">'
            f'<image width="{size}" height="{size}" href="data:image/png;base64,{data}"/></svg>\n')


def rebrand_jar(src, dest, icons, scratch):
    tree = scratch / "omni"
    tree.mkdir()
    # LibreWolf's jar starts with a preload header, so unzip warns (exit code 1 or 2) but extracts fine.
    run = subprocess.run(["unzip", "-q", "-o", str(src), "-d", str(tree)], capture_output=True)
    if run.returncode not in (0, 1, 2) or not (tree / "chrome/en-US/locale/branding/brand.properties").exists():
        sys.exit(f"rebrand: couldn't unpack {src}: {run.stderr.decode(errors='replace')[:300]}")

    texts = 0
    for path in tree.rglob("*"):
        if path.suffix in TEXT_TYPES and path.is_file():
            data = path.read_bytes()
            if OLD in data:
                path.write_bytes(data.replace(OLD, NEW))
                texts += 1

    images = 0
    branding = tree / "chrome/browser/content/branding"
    for path in sorted(branding.glob("*.png")):
        size = png_size(path)
        if size:
            shutil.copyfile(duck_png(icons, *size, scratch), path)
            images += 1
    for path in sorted(branding.glob("*.svg")):
        path.write_text(WORDMARK if "wordmark" in path.name else duck_svg(icons / "libreduck-256.png", 256))
        images += 1
    for path in tree.glob("chrome/browser/skin/classic/browser/preferences/category-librewolf.svg"):
        path.write_text(duck_svg(icons / "libreduck-64.png", 64))
        images += 1

    jar = scratch / "omni.ja"
    subprocess.run(["zip", "-q", "-0", "-r", "-X", "-D", str(jar), "."], cwd=tree, check=True)
    check = subprocess.run(["unzip", "-p", str(jar), "chrome/en-US/locale/branding/brand.properties"],
                           capture_output=True)
    if b"brandShortName=LibreDuck" not in check.stdout:
        sys.exit("rebrand: the rebuilt omni.ja doesn't carry the LibreDuck name")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(jar, dest)
    shutil.rmtree(tree)
    return texts, images


def write_distribution(librewolf, out):
    dist = out / "distribution"
    dist.mkdir(parents=True, exist_ok=True)
    source = librewolf / "distribution/policies.json"
    data = json.loads(source.read_text()) if source.exists() else {}
    policies = data.setdefault("policies", {})
    settings = policies.setdefault("ExtensionSettings", {})
    every = settings.get("*")
    if isinstance(every, dict) and isinstance(every.get("blocked_install_message"), str):
        every["blocked_install_message"] = every["blocked_install_message"].replace("LibreWolf", "LibreDuck")
    # The fire button closes private windows and runs a purple button inside them, so allow private browsing.
    settings["libreduck@local"] = {
        "installation_mode": "allowed",
        "private_browsing": True,
        "default_area": "navbar",
    }
    # DuckDuckGo Privacy Essentials: Email Protection (@duck.com), Privacy Dashboard, tracker blocking.
    settings["jid1-ZAdIEUB7XOzOJw@jetpack"] = {
        "install_url": "https://addons.mozilla.org/firefox/downloads/latest/jid1-ZAdIEUB7XOzOJw@jetpack/latest.xpi",
        "installation_mode": "normal_installed",
        "private_browsing": True,
        "default_area": "navbar",
    }
    policies.setdefault("AIControls", {})["SidebarChatbot"] = {"Value": "available"}
    policies.setdefault("FirefoxHome", {})["TopSites"] = True
    # Help > LibreDuck issues go to LibreDuck, not to LibreWolf's tracker.
    policies["SupportMenu"] = {"Title": "LibreDuck on GitHub", "URL": REPO + "/issues", "AccessKey": "L"}
    (dist / "policies.json").write_text(json.dumps(data, indent=2) + "\n")
    (dist / "distribution.ini").write_text(
        "[Global]\nid=libreduck\nversion=2.2\nabout=LibreDuck\n\n"
        "[Preferences]\napp.distributor=\"LibreDuck\"\napp.distributor.channel=libreduck\n"
        "app.partner.libreduck=libreduck\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--librewolf", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--icons", required=True, type=Path)
    args = ap.parse_args()

    with tempfile.TemporaryDirectory(prefix="libreduck-") as tmp:
        scratch = Path(tmp)
        texts, images = rebrand_jar(args.librewolf / "browser/omni.ja", args.out / "browser/omni.ja",
                                    args.icons, scratch)
        window_icons = 0
        for icon in sorted((args.librewolf / "browser/chrome/icons/default").glob("*.png")):
            size = png_size(icon)
            if size:
                target = args.out / "browser/chrome/icons/default" / icon.name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(duck_png(args.icons, *size, scratch), target)
                window_icons += 1
    write_distribution(args.librewolf, args.out)
    print(f"renamed the product in {texts} interface files, replaced {images} logos and {window_icons} window icons")


if __name__ == "__main__":
    main()
