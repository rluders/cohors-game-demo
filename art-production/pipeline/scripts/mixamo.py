#!/usr/bin/env python3
"""Sets up the optional Mixamo provider. Nothing here runs by itself, and the factory works without it.

    uv run scripts/mixamo.py setup    fetch the tested version of V1xel/mixamo-mcp and its browser (about 500 MB)
    uv run scripts/mixamo.py login    open its browser, so that YOU sign in to Adobe; no password is asked for or stored by us
    uv run scripts/mixamo.py check    start the server and ask it whether the session is alive
    uv run scripts/mixamo.py forget   delete the browser profile, and with it the Adobe session

Read this first: Mixamo has no public API. Adobe states that automated access to its sites needs its express permission
(https://www.adobe.com/robots.txt), and your account is the one that would be used. Downloading clips by hand and putting
them into art-production/animations/incoming needs none of this.

The server stays outside the repository, in $XDG_DATA_HOME/cohors-asset-factory, because it has no licence that would allow
us to pass it on. Turn the provider on for the service with COHORS_FACTORY_MIXAMO=on.
"""
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.animations import Mixamo, ProviderError  # noqa: E402
from factory.config import Config  # noqa: E402

SOURCE = "https://github.com/V1xel/mixamo-mcp"
COMMIT = "8bdb0a3ed91fdc1fadc469701e09ecb0bdb7aefd"  # 5 April 2026; read line by line before it was chosen

# Runs inside their checkout. Their own loop takes the empty page between two redirects for a signed-in one and closes the
# window too early, so this one waits until the page has been stable for ten seconds, and then looks again without a window.
LOGIN = """
import sys, time
import browser
from screens.auth import is_logged_in

def inside(page):
    try:
        html = page.content()
        return is_logged_in(page.url, html) and "navbar" in html
    except Exception:
        return False

page = browser._launch(headless=False)
page.goto(browser.MIXAMO_URL + "/#/", wait_until="domcontentloaded")
calm, end = 0, time.time() + 1800
while calm < 10 and time.time() < end:
    if page.is_closed():
        sys.exit(1)
    calm = calm + 1 if inside(page) else 0
    try:
        page.wait_for_timeout(1000)
    except Exception:
        sys.exit(1)
browser._close()
page = browser._launch(headless=True)
page.goto(browser.MIXAMO_URL, wait_until="networkidle")
page.wait_for_timeout(4000)
good = calm >= 10 and inside(page)
browser._close()
sys.exit(0 if good else 1)
"""


def sh(*command, cwd=None):
    subprocess.run([str(c) for c in command], cwd=cwd, check=True)


def main():
    cfg = Config.load(mixamo=True)
    home, what = cfg.mixamo_home(), sys.argv[1] if len(sys.argv) == 2 else ""
    python = home / ".venv/bin/python"
    if what == "setup":
        if not (home / ".git").is_dir():
            home.parent.mkdir(parents=True, exist_ok=True)
            sh("git", "clone", "--quiet", "--no-checkout", SOURCE, home)
        sh("git", "fetch", "--quiet", "origin", COMMIT, cwd=home)
        sh("git", "checkout", "--quiet", "--detach", COMMIT, cwd=home)
        sh("uv", "venv", "--quiet", "--allow-existing", home / ".venv")
        # mcp 2 moved the server class that this version imports
        sh("uv", "pip", "install", "--quiet", "--python", python, "playwright>=1.44,<2", "beautifulsoup4>=4.12,<5", "mcp>=1.0,<2")
        sh(python, "-m", "playwright", "install", "chromium")
        print("Ready. Next: uv run scripts/mixamo.py login")
    elif not python.is_file():
        sys.exit(__doc__)
    elif what == "login":
        if subprocess.run([str(python), "-c", LOGIN], cwd=home).returncode:
            sys.exit("Not signed in. Run login again and keep the window open until it closes by itself.")
        print("Signed in. The session stays in", home / "browser_profile")
    elif what == "check":
        try:
            print(Mixamo(cfg).session())
        except ProviderError as e:
            sys.exit(str(e))
    elif what == "forget":
        shutil.rmtree(home / "browser_profile", ignore_errors=True)
        print("The browser profile is gone.")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
