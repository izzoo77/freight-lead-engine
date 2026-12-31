"""Auto-update: run by the Start files before the app opens.

Checks GitHub for a newer version of the program and, if there is one,
downloads it and replaces the program files. It never touches your own
files (the "data" folder and "Daily Lead Sheets"). If there's no internet
or anything goes wrong, it simply keeps the version you have.
"""
import io
import json
import os
import shutil
import ssl
import sys
import tempfile
import urllib.request
import zipfile

REPO = "izzoo77/freight-lead-engine"
BRANCH = "main"
HERE = os.path.dirname(os.path.abspath(__file__))
VERSION_FILE = os.path.join(HERE, ".version")
UA = {"User-Agent": "FreightLeadEngine-updater"}

# Program files/folders that get replaced. Start files are left alone on purpose
# (they are running while this runs), and so is everything you created.
UPDATE_DIRS = ["engine", "web"]
UPDATE_FILES = ["app.py", "updater.py", "HOW TO USE - READ ME FIRST.txt"]


def _get(url, timeout):
    # Certificates are always checked: we only install code that really came from GitHub.
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
        return r.read()


def latest_sha():
    data = json.loads(_get(f"https://api.github.com/repos/{REPO}/commits/{BRANCH}", 8))
    return data["sha"]


def current_sha():
    try:
        with open(VERSION_FILE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def install(sha):
    raw = _get(f"https://codeload.github.com/{REPO}/zip/{sha}", 60)
    with tempfile.TemporaryDirectory() as tmp:
        zipfile.ZipFile(io.BytesIO(raw)).extractall(tmp)
        (top,) = [d for d in os.listdir(tmp) if os.path.isdir(os.path.join(tmp, d))]
        src = os.path.join(tmp, top)
        # Sanity check before touching anything: the new version must compile.
        for rel in ["app.py"] + [os.path.join("engine", n) for n in os.listdir(os.path.join(src, "engine")) if n.endswith(".py")]:
            with open(os.path.join(src, rel), encoding="utf-8") as f:
                compile(f.read(), rel, "exec")
        for d in UPDATE_DIRS:
            dst = os.path.join(HERE, d)
            staged = dst + ".new"
            shutil.rmtree(staged, ignore_errors=True)
            shutil.copytree(os.path.join(src, d), staged)  # copy fully first...
            shutil.rmtree(dst, ignore_errors=True)
            os.rename(staged, dst)                           # ...then swap in
        for name in UPDATE_FILES:
            if os.path.exists(os.path.join(src, name)):
                shutil.copy2(os.path.join(src, name), os.path.join(HERE, name))
    with open(VERSION_FILE, "w", encoding="utf-8") as f:
        f.write(sha)


def main():
    # The developer's own copy (a git folder) is never overwritten.
    if os.path.isdir(os.path.join(HERE, ".git")) and "--force" not in sys.argv:
        return
    try:
        print("Checking for updates...", flush=True)
        sha = latest_sha()
        if sha == current_sha():
            print("You have the latest version.", flush=True)
            return
        print("A new version is available. Updating...", flush=True)
        install(sha)
        print("Updated to the latest version.", flush=True)
    except Exception as e:
        print(f"Couldn't check for updates ({type(e).__name__}). Starting the version you have.", flush=True)


if __name__ == "__main__":
    main()
