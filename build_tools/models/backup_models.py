"""Backup of the pinned Hugging Face models as private GitHub release assets.

So the app never depends on a model staying online. Not shipped with the app.

    venv/Scripts/python build_tools/models/backup_models.py snapshot
    venv/Scripts/python build_tools/models/backup_models.py publish [--tag models-YYYY-MM-DD]
    venv/Scripts/python build_tools/models/backup_models.py restore --tag <tag> --dest <dir>
    venv/Scripts/python build_tools/models/backup_models.py verify [--dir <dir>]

``snapshot`` copies every pinned repo (``model_registry.pinned_repos``) at its
pinned commit into ``models_backup/`` (gitignored), splits files above the
GitHub asset limit and writes ``manifest.json`` (SHA-256 of every file).
``publish`` uploads the parts to a release of this (private) repo with ``gh``.
``restore`` downloads a release, rejoins and verifies the files into
``<dest>/<owner--name>/``; point ``EASYKARAOKE_MODEL_DIR`` at ``<dest>`` and
the app loads from there (``src/core/alignment/model_source.py``).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from src.core.alignment.model_registry import MODELS, pinned_repos  # noqa: E402

BACKUP_DIR = REPO / "models_backup"
PART_BYTES = 1_900_000_000  # GitHub release assets: < 2 GiB each
PATTERNS = ["*.json", "*.safetensors", "*.pt", "*.txt", "*.model", "README.md"]
# Repos the app only reads partially (the kana model takes just the encoder's
# config; its weights come from the kana checkpoint).
REPO_PATTERNS = {
    "reazon-research/japanese-wav2vec2-large": ["config.json", "README.md"],
}
CHUNK = 16 * 1024 * 1024


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def _folder(repo_id: str) -> str:
    return repo_id.replace("/", "--")


def _license(repo_id: str) -> str:
    for spec in MODELS.values():
        if spec.repo_id == repo_id:
            return spec.license_id
    return "see upstream README"


def snapshot(out: Path = BACKUP_DIR) -> Path:
    from huggingface_hub import snapshot_download

    out.mkdir(parents=True, exist_ok=True)
    manifest = {"created": dt.date.today().isoformat(), "models": {}}
    for repo_id, revision in sorted(pinned_repos().items()):
        target = out / _folder(repo_id)
        snapshot_download(
            repo_id,
            revision=revision,
            local_dir=target,
            allow_patterns=REPO_PATTERNS.get(repo_id, PATTERNS),
        )
        files = {}
        for path in sorted(p for p in target.rglob("*") if p.is_file()):
            if ".cache" in path.parts or path.name.endswith(".part"):
                continue
            rel = path.relative_to(target).as_posix()
            files[rel] = {"sha256": _sha256(path), "bytes": path.stat().st_size}
        manifest["models"][repo_id] = {
            "revision": revision,
            "license": _license(repo_id),
            "url": f"https://huggingface.co/{repo_id}",
            "files": files,
        }
        print(f"{repo_id}@{revision[:10]}: {len(files)} files", flush=True)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return out


def _assets(src: Path, staging: Path) -> list[Path]:
    """Flat release assets: ``<owner--name>__<file>[.partNN]`` + manifest."""
    manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
    assets = [src / "manifest.json"]
    for repo_id, entry in manifest["models"].items():
        for rel, meta in entry["files"].items():
            path = src / _folder(repo_id) / rel
            flat = f"{_folder(repo_id)}__{rel.replace('/', '__')}"
            if meta["bytes"] <= PART_BYTES:
                link = staging / flat
                shutil.copyfile(path, link)
                assets.append(link)
                continue
            with path.open("rb") as handle:
                index = 0
                while True:
                    part = staging / f"{flat}.part{index:02d}"
                    written = 0
                    with part.open("wb") as out:
                        while written < PART_BYTES:
                            block = handle.read(min(CHUNK, PART_BYTES - written))
                            if not block:
                                break
                            out.write(block)
                            written += len(block)
                    if written == 0:
                        part.unlink()
                        break
                    assets.append(part)
                    index += 1
    return assets


def _notes(src: Path) -> str:
    manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
    lines = [
        "Private backup of the Hugging Face models EasyKaraoke loads at pinned "
        "revisions. Restore: `build_tools/models/backup_models.py restore`.",
        "",
        "| Model | Revision | License |",
        "|---|---|---|",
    ]
    for repo_id, entry in manifest["models"].items():
        lines.append(f"| [{repo_id}]({entry['url']}) | `{entry['revision']}` | {entry['license']} |")
    lines += ["", "Each model keeps its upstream license; copies are for personal backup."]
    return "\n".join(lines)


def publish(tag: str, src: Path = BACKUP_DIR) -> None:
    with tempfile.TemporaryDirectory(dir=src) as staging:
        assets = _assets(src, Path(staging))
        notes = Path(staging) / "NOTES.md"
        notes.write_text(_notes(src), encoding="utf-8")
        subprocess.run(
            ["gh", "release", "create", tag, "--title", f"Model backup {tag}",
             "--notes-file", str(notes), "--latest=false", *map(str, assets)],
            check=True,
        )
    print(f"published {len(assets)} assets to release {tag}")


def restore(tag: str, dest: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["gh", "release", "download", tag, "-D", tmp], check=True)
        tmp_path = Path(tmp)
        manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
        for repo_id, entry in manifest["models"].items():
            target = dest / _folder(repo_id)
            target.mkdir(parents=True, exist_ok=True)
            for rel, meta in entry["files"].items():
                flat = f"{_folder(repo_id)}__{rel.replace('/', '__')}"
                out = target / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                parts = sorted(tmp_path.glob(f"{flat}.part*")) or [tmp_path / flat]
                with out.open("wb") as handle:
                    for part in parts:
                        with part.open("rb") as piece:
                            shutil.copyfileobj(piece, handle, CHUNK)
                if _sha256(out) != meta["sha256"]:
                    raise SystemExit(f"hash mismatch: {repo_id}/{rel}")
            (target / ".complete").write_text(entry["revision"], encoding="utf-8")
            print(f"restored {repo_id}@{entry['revision'][:10]}")
    print(f"set EASYKARAOKE_MODEL_DIR={dest}")


def verify(src: Path = BACKUP_DIR) -> bool:
    manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
    ok = True
    for repo_id, entry in manifest["models"].items():
        for rel, meta in entry["files"].items():
            path = src / _folder(repo_id) / rel
            good = path.exists() and _sha256(path) == meta["sha256"]
            ok &= good
            if not good:
                print(f"BAD {repo_id}/{rel}")
    print("all files verified" if ok else "verification FAILED")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("snapshot")
    pub = sub.add_parser("publish")
    pub.add_argument("--tag", default=f"models-{dt.date.today().isoformat()}")
    res = sub.add_parser("restore")
    res.add_argument("--tag", required=True)
    res.add_argument("--dest", type=Path, required=True)
    ver = sub.add_parser("verify")
    ver.add_argument("--dir", type=Path, default=BACKUP_DIR)
    args = parser.parse_args()
    if args.command == "snapshot":
        snapshot()
    elif args.command == "publish":
        publish(args.tag)
    elif args.command == "restore":
        restore(args.tag, args.dest)
    else:
        return 0 if verify(args.dir) else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
