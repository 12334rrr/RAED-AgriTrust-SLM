"""Capture portable Anaconda specs, without exporting global secret variables."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
from urllib.parse import urlsplit, urlunsplit


def public_url(value):
    if not isinstance(value, str) or "://" not in value:
        return value
    split = urlsplit(value)
    host = split.hostname or ""
    if split.port:
        host += ":" + str(split.port)
    path = re.sub(r"/t/[^/]+/", "/", split.path)
    digest = split.fragment if re.fullmatch(r"[0-9a-fA-F]{32}|[0-9a-fA-F]{64}", split.fragment) else ""
    return urlunsplit((split.scheme, host, path, "", digest))


def conda(args):
    result = subprocess.run([sys.executable, "-m", "conda", *args], capture_output=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError("Conda metadata export failed; raw output is withheld.")
    return result.stdout.decode("utf-8")


def capture(out):
    import yaml
    out = Path(out).resolve()
    if out.exists():
        raise FileExistsError("Choose a new environment-metadata directory.")
    out.mkdir(parents=True)
    payload = json.loads(conda(["env", "export", "--prefix", sys.prefix, "--no-builds", "--json"]))
    payload.pop("prefix", None)
    variables_removed = bool(payload.pop("variables", None))
    payload["name"] = "raed-agritrust-migration"
    payload["channels"] = [public_url(x) for x in payload.get("channels", [])]
    omitted_local, dependencies = [], []
    for row in payload.get("dependencies", []):
        if isinstance(row, dict) and "pip" in row:
            clean = []
            for entry in row["pip"]:
                if "file:" in entry or entry.startswith(("-e ", "--editable ")) or "raed-agritrust-slm" in entry.lower():
                    omitted_local.append(entry.split(" ", 1)[0])
                    continue
                if " @ " in entry:
                    name, url = entry.split(" @ ", 1)
                    entry = name + " @ " + public_url(url)
                else:
                    entry = re.sub(r"https?://[^\s]+", lambda m: public_url(m.group()), entry)
                clean.append(entry)
            if clean:
                dependencies.append({"pip": clean})
        else:
            dependencies.append(row)
    payload["dependencies"] = dependencies
    (out / "environment-full.yml").write_text(
        yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8", newline="\n")
    explicit = conda(["list", "--prefix", sys.prefix, "--explicit"])
    clean_explicit = "\n".join(public_url(line) if "://" in line else line for line in explicit.splitlines()) + "\n"
    (out / "environment-win-64-explicit.txt").write_text(clean_explicit, encoding="utf-8", newline="\n")
    packages = sorted(
        [{"name": d.metadata.get("Name", "unknown"), "version": d.version} for d in importlib.metadata.distributions()],
        key=lambda x: x["name"].casefold())
    import conda as conda_package
    metadata = {"python": platform.python_version(), "platform": platform.platform(),
                "machine": platform.machine(), "conda_version": conda_package.__version__,
                "packages": packages, "global_conda_variables_omitted": variables_removed,
                "local_editable_requirements_omitted": omitted_local,
                "channel_credentials_removed": True,
                "project_env_restored_from_encrypted_payload": True}
    (out / "runtime-packages.json").write_text(
        json.dumps(metadata, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
    names = ["pyarrow", "cryptography", "zstandard", "requests", "beautifulsoup4", "pyyaml", "tqdm"]
    versions = {d["name"].casefold(): d["version"] for d in packages}
    minimal = {"name": "raed-agritrust-migration", "channels": ["conda-forge"],
               "dependencies": ["python=" + platform.python_version(),
                                *[name + "=" + versions[name] for name in names if name in versions],
                                "pip"]}
    (out / "environment-minimal.yml").write_text(
        yaml.safe_dump(minimal, sort_keys=False), encoding="utf-8", newline="\n")
    print(json.dumps({"environment_files": 4, "package_versions_recorded": len(packages),
                      "python": metadata["python"], "conda_version": metadata["conda_version"],
                      "secret_values_printed": False}), flush=True)
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    capture(args.out)


if __name__ == "__main__":
    main()
