# Record the custom node packs in ../../custom_nodes into packs.json and patches/, so install.py can rebuild them.
# Run on the host from the repo root after adding, updating or patching a pack: python3 docker/custom_nodes/freeze.py
# A patch holds the edits to the pack's own files (tracked files, or the files of its zip); files the pack writes at runtime are not kept.
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
PACKS_JSON = HERE / "packs.json"
PATCHES = HERE / "patches"


def git(pack, *args):
    return subprocess.run(["git", "-C", str(pack), *args], capture_output=True, check=True).stdout


def https_url(url):
    # Clone over https so a machine without this user's SSH key can install the pack.
    return re.sub(r"^git@github\.com:", "https://github.com/", url)


def release(version):
    parts = [int(p) for p in version.split(".")]
    while parts and parts[-1] == 0:
        parts.pop()
    return parts


def registry_url(pack):
    # Packs installed from the Comfy Registry carry a .tracking file and the registry name and version in pyproject.toml.
    # The registry may spell the version longer (pyproject 1.23, registry 1.23.0), so match it by value.
    project = tomllib.loads((pack / "pyproject.toml").read_text())["project"]
    with urllib.request.urlopen(f"https://api.comfy.org/nodes/{project['name']}/versions") as r:
        versions = json.load(r)
    return next(v["downloadUrl"] for v in versions if release(v["version"]) == release(project["version"]))


def zip_diff(pack, data, subdir):
    # Commit the zip's files to a scratch repository, lay the pack's copies of the same files over them and diff.
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "pack"
        zipfile.ZipFile(io.BytesIO(data)).extractall(Path(tmp) / "out")
        shutil.move(Path(tmp) / "out" / (subdir or ""), repo)
        git(repo, "init", "-q")
        # Keep line endings byte for byte: a pack's .gitattributes (text=auto) would turn its CRLF files into LF
        # here, and the patch would then not apply to the zip that install.py unpacks.
        (repo / ".git" / "info" / "attributes").write_text("* -text\n")
        git(repo, "add", "-A", "-f")
        git(repo, "-c", "user.name=freeze", "-c", "user.email=freeze@localhost", "commit", "-q", "-m", "zip")
        for rel in git(repo, "ls-files", "-z").decode().split("\0"):
            if not rel:
                continue
            if (pack / rel).is_file():
                shutil.copyfile(pack / rel, repo / rel)
            else:
                (repo / rel).unlink()
        return git(repo, "diff", "HEAD", "--binary")


old = json.loads(PACKS_JSON.read_text()) if PACKS_JSON.exists() else {}
packs = {}
PATCHES.mkdir(exist_ok=True)
for patch in PATCHES.glob("*.patch"):
    patch.unlink()

for pack in sorted((ROOT / "custom_nodes").iterdir(), key=lambda p: p.name.lower()):
    # Skips __pycache__ and dot folders such as ComfyUI-Manager's .disabled, which ComfyUI does not load.
    if not pack.is_dir() or pack.name == "__pycache__" or pack.name.startswith("."):
        continue
    if (pack / ".git").exists():
        commit = git(pack, "rev-parse", "HEAD").decode().strip()
        if old.get(pack.name, {}).get("commit") == commit:
            # Same commit: keep the recorded URL, which may be a mirror written by hand when the origin is gone.
            packs[pack.name] = old[pack.name]
        else:
            packs[pack.name] = {"git": https_url(git(pack, "remote", "get-url", "origin").decode().strip()), "commit": commit}
        diff = git(pack, "diff", "HEAD", "--binary")
    else:
        if (pack / ".tracking").exists():
            source = {"zip": registry_url(pack)}
        elif pack.name in old:
            # Neither git nor registry (e.g. a release zip): keep the source written by hand.
            source = dict(old[pack.name])
        else:
            print(f"skipped {pack.name}: no git remote or registry entry, add its source to {PACKS_JSON.name} by hand", file=sys.stderr)  # noqa: T201
            continue
        with urllib.request.urlopen(source["zip"]) as r:
            data = r.read()
        source["sha256"] = hashlib.sha256(data).hexdigest()
        packs[pack.name] = source
        diff = zip_diff(pack, data, source.get("subdir"))
    if diff:
        (PATCHES / f"{pack.name}.patch").write_bytes(diff)

PACKS_JSON.write_text(json.dumps(packs, indent=2) + "\n")
print(f"{len(packs)} packs, {len(list(PATCHES.glob('*.patch')))} patches")  # noqa: T201
