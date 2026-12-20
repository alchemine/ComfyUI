# Install every pack in packs.json that custom_nodes/ does not have yet, at the recorded commit or zip,
# and apply patches/<pack>.patch. Then copy files/<pack>/ into every pack, including ones already there.
# The comfyui service in docker/compose.yaml runs it each time the container starts, before the server.
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
CUSTOM_NODES = Path("/app/custom_nodes")


def run(*args, cwd=None):
    # GIT_TERMINAL_PROMPT=0: a repository that is gone fails at once instead of asking for a username.
    subprocess.run(args, cwd=cwd, check=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})


def install_git(dest, url, commit):
    run("git", "init", "-q", str(dest))
    run("git", "remote", "add", "origin", url, cwd=dest)
    run("git", "fetch", "-q", "--depth", "1", "origin", commit, cwd=dest)
    run("git", "checkout", "-q", "FETCH_HEAD", cwd=dest)
    if (dest / ".gitmodules").exists():
        run("git", "submodule", "update", "-q", "--init", "--recursive", "--depth", "1", cwd=dest)


def install_zip(dest, url, sha256, subdir=None):
    with urllib.request.urlopen(url) as r:
        data = r.read()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError(f"{url}: sha256 does not match packs.json")
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "pack.zip"
        archive.write_bytes(data)
        zipfile.ZipFile(archive).extractall(Path(tmp) / "out")
        shutil.move(Path(tmp) / "out" / (subdir or ""), dest)


def install(name, source):
    # Build in a side folder so a failed install is retried on the next start instead of being skipped.
    partial = CUSTOM_NODES / f".{name}.partial"
    shutil.rmtree(partial, ignore_errors=True)
    if "git" in source:
        install_git(partial, source["git"], source["commit"])
    else:
        install_zip(partial, source["zip"], source["sha256"], source.get("subdir"))
    patch = HERE / "patches" / f"{name}.patch"
    if patch.exists():
        run("git", "apply", str(patch), cwd=partial)
    partial.rename(CUSTOM_NODES / name)


failed = []
for name, source in json.loads((HERE / "packs.json").read_text()).items():
    if not (CUSTOM_NODES / name).exists():
        print(f"installing {name}", flush=True)  # noqa: T201
        try:
            install(name, source)
        except (subprocess.CalledProcessError, OSError, ValueError) as e:
            print(f"failed {name}: {e}", flush=True)  # noqa: T201
            failed.append(name)
            continue
    files = HERE / "files" / name
    if files.exists():
        shutil.copytree(files, CUSTOM_NODES / name, dirs_exist_ok=True)
if failed:
    sys.exit(f"could not install {', '.join(failed)}; fix their entries in docker/custom_nodes/packs.json")
