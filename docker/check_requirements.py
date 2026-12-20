# Run in the image build: docker/requirements.txt is installed with --no-deps, so a package that an upstream merge
# adds or bumps in requirements.txt would otherwise build fine and only fail when the server starts.
import sys
from importlib.metadata import PackageNotFoundError, version

from packaging.requirements import Requirement

unmet = []
for line in open("requirements.txt"):
    line = line.split("#")[0].strip()
    if not line:
        continue
    req = Requirement(line)
    if req.marker and not req.marker.evaluate():
        continue
    try:
        installed = version(req.name)
    except PackageNotFoundError:
        installed = "not installed"
    else:
        if req.specifier.contains(installed, prereleases=True):
            continue
    unmet.append(f"{req} (installed: {installed})")

if unmet:
    sys.exit("docker/requirements.txt does not meet requirements.txt; rerun the uv pip compile command in docker/requirements.in:\n  " + "\n  ".join(unmet))
