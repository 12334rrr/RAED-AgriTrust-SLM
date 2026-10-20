"""Stream a private project into authenticated encrypted volumes; restore safely.

The 32-byte transfer key is a separate local file, never an archive member.
No credential values or secret-file hashes are printed. Optional dependencies
cryptography and zstandard are imported only when a transfer is performed.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import time
import uuid

MAGIC = b"RAEDPK02"
BLOCK = 4 * 1024 * 1024
FORMAT = "raed-private-transfer-v2"
EXCLUDED = ("outputs/migration", "outputs/migration-keys", "data/interim/migration")
STATIC_TOP = {".git", ".github", ".claude", ".workbuddy", "src", "tests", "scripts", "docs",
              "configs", "prompts", "infra", "experiments"}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def atomic_json(path, obj):
    path = Path(path)
    temp = path.with_name(path.name + ".partial")
    temp.write_bytes(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n")
    os.replace(temp, path)


def keys(master, bundle_id):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    if len(master) != 32:
        raise ValueError("Transfer key must contain exactly 32 binary bytes.")
    material = HKDF(algorithm=hashes.SHA256(), length=64,
                    salt=bytes.fromhex(bundle_id), info=b"raed-private-transfer-v2").derive(master)
    return material[:32], material[32:]


def owner_only(path):
    """Restrict only a newly created key/secret file; never print identities."""
    path = Path(path)
    if os.name != "nt":
        path.chmod(0o700 if path.is_dir() else 0o600)
        return
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    sid = subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         "[System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value"],
        creationflags=flags, text=True).strip()
    grant = f"*{sid}:(OI)(CI)(F)" if path.is_dir() else f"*{sid}:(F)"
    result = subprocess.run(["icacls.exe", str(path), "/inheritance:r", "/grant:r", grant],
                            capture_output=True, creationflags=flags)
    if result.returncode:
        raise OSError("Could not restrict access to the transfer key/secret file.")


def safe_relative(name):
    if not isinstance(name, str) or not name or "\\" in name or ":" in name or "\x00" in name:
        raise ValueError("Invalid archive path.")
    p = PurePosixPath(name)
    if p.is_absolute() or any(part in ("", ".", "..") for part in p.parts) or str(p) != name:
        raise ValueError("Unsafe archive path.")
    return p


def inventory(root):
    root = Path(root).resolve()
    rows, directories = [], []
    todo = [root]
    while todo:
        folder = todo.pop()
        for p in sorted(folder.iterdir(), key=lambda x: x.name):
            rel = p.relative_to(root).as_posix()
            if any(rel == prefix or rel.startswith(prefix + "/") for prefix in EXCLUDED):
                continue
            if p.is_symlink() or getattr(p, "is_junction", lambda: False)():
                raise ValueError("Snapshot contains a link/junction; explicitly resolve its scope first.")
            safe_relative(rel)
            s = p.stat()
            if p.is_dir():
                directories.append({"path": rel, "mtime_ns": s.st_mtime_ns})
                todo.append(p)
            elif p.is_file():
                if rel.startswith(".git/") and rel.endswith(".lock"):
                    raise ValueError("Git is being written; retry after its transaction finishes.")
                rows.append({"path": rel, "bytes": s.st_size, "mtime_ns": s.st_mtime_ns,
                             "mode": stat.S_IMODE(s.st_mode)})
            else:
                raise ValueError("Snapshot contains a nonregular filesystem object.")
    return sorted(rows, key=lambda x: x["path"]), sorted(directories, key=lambda x: x["path"])


def same_stat(path, row):
    s = Path(path).stat()
    return s.st_size == row["bytes"] and s.st_mtime_ns == row["mtime_ns"]


class VolumeWriter:
    """Independent AES-GCM message per volume, well below the GCM size limit."""
    def __init__(self, folder, master, bundle_id, limit, min_free_bytes=0):
        if not 1024 <= limit <= 8 * 1024 ** 3:
            raise ValueError("Volume payload must be between 1 KiB and 8 GiB.")
        self.folder, self.bundle_id, self.limit = Path(folder), bundle_id, limit
        self.enc_key, self.mac_key = keys(master, bundle_id)
        self.min_free_bytes = min_free_bytes
        self.parts, self.file, self.encryptor = [], None, None
        self.payload = self.compressed_bytes = 0
        self.closed = False

    def writable(self):
        return True

    def _raw_write(self, data):
        self.file.write(data)
        self.digest.update(data)
        self.file_bytes += len(data)

    def _open(self):
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        if self.min_free_bytes and shutil.disk_usage(self.folder).free < self.min_free_bytes + self.limit:
            raise OSError("Insufficient free space for another volume; original files are untouched.")
        number = len(self.parts) + 1
        name = f"project.part-{number:05d}.raedenc"
        nonce = os.urandom(12)
        info = {"format": FORMAT, "bundle_id": self.bundle_id, "index": number,
                "compression": "zstd", "cipher": "AES-256-GCM", "nonce": nonce.hex()}
        header = canonical(info)
        aad = MAGIC + struct.pack(">I", len(header)) + header
        self.file = (self.folder / name).open("xb")
        self.name, self.file_bytes, self.digest, self.payload = name, 0, hashlib.sha256(), 0
        self.encryptor = Cipher(algorithms.AES(self.enc_key), modes.GCM(nonce)).encryptor()
        self.encryptor.authenticate_additional_data(aad)
        self._raw_write(aad)

    def _finish_part(self):
        if self.file is None:
            return
        self._raw_write(self.encryptor.finalize())
        self._raw_write(self.encryptor.tag)
        self.file.flush()
        self.file.close()
        self.parts.append({"name": self.name, "index": len(self.parts) + 1,
                           "bytes": self.file_bytes, "payload_bytes": self.payload,
                           "sha256": self.digest.hexdigest()})
        self.file = self.encryptor = None

    def write(self, data):
        if self.closed:
            raise ValueError("Encrypted writer is closed.")
        view = memoryview(data)
        total = len(view)
        while view:
            if self.file is None:
                self._open()
            n = min(len(view), self.limit - self.payload)
            self._raw_write(self.encryptor.update(view[:n]))
            self.payload += n
            self.compressed_bytes += n
            view = view[n:]
            if self.payload == self.limit:
                self._finish_part()
        return total

    def flush(self):
        if self.file:
            self.file.flush()

    def finish(self):
        self._finish_part()
        self.closed = True

    def abort(self):
        if self.file:
            self.file.close()
            self.file = None
        self.closed = True


class HashingFile:
    def __init__(self, file):
        self.file, self.digest, self.bytes = file, hashlib.sha256(), 0

    def read(self, n=-1):
        data = self.file.read(n)
        self.digest.update(data)
        self.bytes += len(data)
        return data


def add_bytes(tar, name, data):
    info = tarfile.TarInfo(name)
    info.size, info.mode, info.mtime = len(data), 0o600, int(time.time())
    tar.addfile(info, io.BytesIO(data))


def git_state(root):
    def call(args):
        result = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                                env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
        if result.returncode:
            return None
        return result.stdout.decode("utf-8", errors="replace").strip()
    return {"head": call(["rev-parse", "HEAD"]), "status": call(["status", "--porcelain"]),
            "remote": call(["remote", "get-url", "origin"])}


def pack(root, out, key_file, metadata_dir=None, volume_bytes=2 * 1024 ** 3,
         level=3, threads=2, freeze_static=True, min_free_bytes=0, progress_seconds=30):
    import zstandard as zstd
    root, out, key_file = Path(root).resolve(), Path(out).resolve(), Path(key_file).resolve()
    if out.exists() or key_file.exists():
        raise FileExistsError("Choose unused output and transfer-key paths.")
    if out == root or (out.is_relative_to(root) and not out.is_relative_to(root / "outputs/migration")):
        raise ValueError("An in-project bundle must be below outputs/migration.")
    if key_file.is_relative_to(root) and not key_file.is_relative_to(root / "outputs/migration-keys"):
        raise ValueError("An in-project transfer key must be below outputs/migration-keys.")
    if key_file.is_relative_to(out):
        raise ValueError("The transfer key must be stored separately from the bundle.")
    snapshot_git = git_state(root)
    rows, dirs = inventory(root)
    if not any(row["path"] == ".env" for row in rows):
        raise ValueError("Requested .env is missing; refusing an incomplete secret migration.")
    bundle_id = uuid.uuid4().hex
    work = root / "data/interim/migration" / bundle_id
    work.mkdir(parents=True)
    out.mkdir(parents=True)
    key_file.parent.mkdir(parents=True, exist_ok=True)
    master = os.urandom(32)
    with key_file.open("xb") as file:
        file.write(master)
    owner_only(key_file)
    static = work / "_static"
    static.mkdir()
    owner_only(static)
    (static / "_TRANSFER_OWNED").write_text(bundle_id, encoding="ascii")
    snapshot_file = work / "_snapshot-files.jsonl"
    total_bytes = sum(r["bytes"] for r in rows)
    started, last_progress, done_bytes = time.monotonic(), 0.0, 0
    sink = None
    atomic_json(work / "_invocation.json", {"pid": os.getpid(), "root": str(root),
                                          "out": str(out), "key_file": str(key_file),
                                          "files": len(rows), "source_bytes": total_bytes})
    print(json.dumps({"phase": "snapshot", "pid": os.getpid(), "files": len(rows),
                      "source_bytes": total_bytes}), flush=True)
    try:
        # Freeze small code/docs/config plus Git state, not the 240 GB data tree.
        if freeze_static:
            for row in rows:
                top = PurePosixPath(row["path"]).parts[0]
                if top in STATIC_TOP or "/" not in row["path"]:
                    source, frozen = root / row["path"], static / row["path"]
                    if not same_stat(source, row):
                        raise ValueError("A static source file changed during inventory.")
                    frozen.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, frozen)
                    if not same_stat(source, row) or not same_stat(frozen, row):
                        raise ValueError("A static source file changed while freezing.")
                    if row["path"] == ".env":
                        owner_only(frozen)
            if git_state(root)["head"] != snapshot_git["head"]:
                raise ValueError("Git changed while freezing; choose a fresh snapshot.")
        sink = VolumeWriter(out, master, bundle_id, volume_bytes, min_free_bytes)
        compressor = zstd.ZstdCompressor(level=level, threads=threads, write_checksum=True)
        with snapshot_file.open("wb") as records:
            with compressor.stream_writer(sink, closefd=False) as compressed:
                with tarfile.open(mode="w|", fileobj=compressed, bufsize=BLOCK,
                                  copybufsize=BLOCK, format=tarfile.PAX_FORMAT) as tar:
                    for directory in dirs:
                        info = tarfile.TarInfo("project/" + directory["path"])
                        info.type, info.mode = tarfile.DIRTYPE, 0o755
                        info.mtime = directory["mtime_ns"] / 1e9
                        tar.addfile(info)
                    for number, row in enumerate(rows, 1):
                        frozen = static / row["path"]
                        source = frozen if frozen.is_file() else root / row["path"]
                        if not same_stat(source, row):
                            raise ValueError("An input file changed before it was archived.")
                        info = tarfile.TarInfo("project/" + row["path"])
                        info.size = row["bytes"]
                        info.mode = 0o600 if row["path"] == ".env" else row["mode"]
                        info.mtime = row["mtime_ns"] / 1e9
                        with source.open("rb") as file:
                            reader = HashingFile(file)
                            tar.addfile(info, reader)
                        if reader.bytes != row["bytes"] or not same_stat(source, row):
                            raise ValueError("An input file changed while it was archived.")
                        records.write(canonical({**row, "sha256": reader.digest.hexdigest()}) + b"\n")
                        done_bytes += row["bytes"]
                        now = time.monotonic()
                        if now - last_progress >= progress_seconds:
                            print(json.dumps({"phase": "archive", "files": number, "total_files": len(rows),
                                              "source_bytes": done_bytes, "total_source_bytes": total_bytes,
                                              "compressed_bytes": sink.compressed_bytes,
                                              "elapsed_seconds": round(now - started, 1)}), flush=True)
                            last_progress = now
                    # Data must remain stable through completion; later new files
                    # belong to a subsequent snapshot, never this frozen file set.
                    for row in rows:
                        if not (static / row["path"]).is_file() and not same_stat(root / row["path"], row):
                            raise ValueError("A data input changed during the snapshot.")
                    records.flush()
                    with snapshot_file.open("rb") as file:
                        info = tarfile.TarInfo("__migration__/snapshot-files.jsonl")
                        info.size, info.mode = snapshot_file.stat().st_size, 0o600
                        tar.addfile(info, file)
                    internal = {"format": FORMAT, "bundle_id": bundle_id, "files": len(rows),
                                "source_bytes": total_bytes, "git": snapshot_git,
                                "directories": dirs, "env_included_exact_bytes": True,
                                "excluded_prefixes": list(EXCLUDED),
                                "scope": "project-root snapshot; no host SSH/Codex credentials"}
                    add_bytes(tar, "__migration__/snapshot.json", canonical(internal))
                    if metadata_dir:
                        metadata_dir = Path(metadata_dir).resolve()
                        for source in sorted(metadata_dir.rglob("*")):
                            if source.is_file():
                                rel = source.relative_to(metadata_dir).as_posix()
                                safe_relative(rel)
                                info = tarfile.TarInfo("__migration__/environment/" + rel)
                                info.size, info.mode = source.stat().st_size, 0o600
                                with source.open("rb") as file:
                                    tar.addfile(info, file)
        sink.finish()
        result = {"format": FORMAT, "bundle_id": bundle_id, "compression": "zstd",
                  "cipher": "AES-256-GCM-per-volume", "key_derivation": "HKDF-SHA256",
                  "files": len(rows), "source_bytes": total_bytes, "env_included": True,
                  "compressed_bytes": sink.compressed_bytes, "parts": sink.parts,
                  "created_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                  "snapshot_git_head": snapshot_git["head"], "verification": "not_yet_verified"}
        result["manifest_hmac_sha256"] = hmac.new(sink.mac_key, canonical(result), hashlib.sha256).hexdigest()
        atomic_json(out / "transfer.json", result)
        print(json.dumps({"phase": "pack_complete", "files": len(rows), "parts": len(sink.parts),
                          "source_bytes": total_bytes, "encrypted_bytes": sum(p["bytes"] for p in sink.parts),
                          "elapsed_seconds": round(time.monotonic() - started, 1)}), flush=True)
        return result
    except BaseException:
        if sink:
            sink.abort()
        (out / "INCOMPLETE.txt").write_text("Do not restore: packing did not finish.\n", encoding="utf-8")
        raise
    finally:
        # Delete only the temporary static clone created and marked by this call.
        if static.resolve().is_relative_to(work.resolve()) and not static.is_symlink() and (static / "_TRANSFER_OWNED").exists():
            def writable_retry(func, path, _exc):
                os.chmod(path, stat.S_IWRITE)
                func(path)
            if sys.version_info >= (3, 12):
                shutil.rmtree(static, onexc=writable_retry)
            else:
                shutil.rmtree(static, onerror=writable_retry)


def load_bundle(folder, key_file):
    folder = Path(folder).resolve()
    obj = json.loads((folder / "transfer.json").read_text(encoding="utf-8"))
    if obj.get("format") != FORMAT or not isinstance(obj.get("parts"), list) or not obj["parts"]:
        raise ValueError("Unknown or empty transfer format.")
    master = Path(key_file).read_bytes()
    enc, mac = keys(master, obj["bundle_id"])
    supplied = obj.get("manifest_hmac_sha256", "")
    unsigned = {k: v for k, v in obj.items() if k != "manifest_hmac_sha256"}
    expected = hmac.new(mac, canonical(unsigned), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(supplied, expected):
        raise ValueError("Wrong key or unauthenticated transfer manifest.")
    for index, part in enumerate(obj["parts"], 1):
        expected_name = f"project.part-{index:05d}.raedenc"
        if part.get("index") != index or part.get("name") != expected_name:
            raise ValueError("Incorrect volume sequence.")
        if not 0 <= part.get("payload_bytes", -1) <= 8 * 1024 ** 3:
            raise ValueError("Invalid encrypted volume length.")
        p = folder / expected_name
        if not p.is_file() or p.is_symlink() or p.stat().st_size != part["bytes"]:
            raise ValueError("An encrypted volume is missing or has the wrong size.")
    return obj, enc


class DecryptReader(io.RawIOBase):
    def __init__(self, folder, obj, enc_key, progress_seconds=30):
        self.folder, self.obj, self.enc_key = Path(folder), obj, enc_key
        self.index, self.file, self.remaining = 0, None, 0
        self.bytes, self.last_progress, self.started = 0, 0.0, time.monotonic()
        self.progress_seconds = progress_seconds

    def readable(self):
        return True

    def _open(self):
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        part = self.obj["parts"][self.index]
        self.file = (self.folder / part["name"]).open("rb")
        self.before = os.fstat(self.file.fileno())
        magic = self.file.read(len(MAGIC))
        length_raw = self.file.read(4)
        if magic != MAGIC or len(length_raw) != 4:
            raise ValueError("Invalid encrypted volume header.")
        length = struct.unpack(">I", length_raw)[0]
        if not 1 <= length <= 4096:
            raise ValueError("Invalid encrypted header length.")
        header = self.file.read(length)
        aad = magic + length_raw + header
        info = json.loads(header)
        if info.get("format") != FORMAT or info.get("bundle_id") != self.obj["bundle_id"] or info.get("index") != self.index + 1:
            raise ValueError("Encrypted volume identity does not match.")
        nonce = bytes.fromhex(info["nonce"])
        if len(nonce) != 12:
            raise ValueError("Invalid AES-GCM nonce.")
        self.remaining = part["bytes"] - len(aad) - 16
        if self.remaining != part["payload_bytes"]:
            raise ValueError("Encrypted payload length does not match.")
        self.file.seek(-16, os.SEEK_END)
        self.tag = self.file.read(16)
        self.file.seek(len(aad))
        self.digest = hashlib.sha256(aad)
        self.decryptor = Cipher(algorithms.AES(self.enc_key), modes.GCM(nonce, self.tag)).decryptor()
        self.decryptor.authenticate_additional_data(aad)

    def _finish(self):
        self.decryptor.finalize()
        self.digest.update(self.tag)
        part = self.obj["parts"][self.index]
        if not hmac.compare_digest(self.digest.hexdigest(), part["sha256"]):
            raise ValueError("Encrypted volume hash mismatch.")
        after = os.fstat(self.file.fileno())
        if (self.before.st_size, self.before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError("Encrypted input changed while reading.")
        self.file.close()
        self.file = None
        self.index += 1

    def read(self, size=-1):
        size = BLOCK if size is None or size < 0 else size
        if size == 0:
            return b""
        while self.index < len(self.obj["parts"]):
            if self.file is None:
                self._open()
            if not self.remaining:
                self._finish()
                continue
            encrypted = self.file.read(min(size, self.remaining))
            if not encrypted:
                raise ValueError("Truncated encrypted volume.")
            self.digest.update(encrypted)
            self.remaining -= len(encrypted)
            self.bytes += len(encrypted)
            now = time.monotonic()
            if now - self.last_progress >= self.progress_seconds:
                print(json.dumps({"phase": "decrypt_verify", "volume": self.index + 1,
                                  "volumes": len(self.obj["parts"]), "encrypted_bytes_read": self.bytes,
                                  "elapsed_seconds": round(now - self.started, 1)}), flush=True)
                self.last_progress = now
            return self.decryptor.update(encrypted)
        return b""

    def readinto(self, buffer):
        data = self.read(len(buffer))
        buffer[:len(data)] = data
        return len(data)

    def close(self):
        if self.file:
            self.file.close()
            self.file = None
        super().close()


def check_authentication(folder, obj, enc_key):
    with DecryptReader(folder, obj, enc_key) as reader:
        while reader.read(BLOCK):
            pass


def inspect_payload(folder, obj, enc_key, stage=None):
    """Hash every original file, optionally extracting only after pass-1 auth."""
    import zstandard as zstd
    actual, seen, internal_manifest, internal_snapshot, env_metadata = {}, set(), None, None, {}
    windows_seen = set()
    started, last_progress, done_bytes = time.monotonic(), 0.0, 0
    with DecryptReader(folder, obj, enc_key) as encrypted:
        with zstd.ZstdDecompressor().stream_reader(encrypted, closefd=False, read_across_frames=True) as decoded:
            with tarfile.open(mode="r|", fileobj=decoded, bufsize=BLOCK) as tar:
                for member in tar:
                    p = safe_relative(member.name)
                    if p.parts[0] not in ("project", "__migration__") or len(p.parts) < 2:
                        raise ValueError("Archive contains an out-of-scope member.")
                    if member.name in seen:
                        raise ValueError("Archive contains duplicate paths.")
                    seen.add(member.name)
                    if os.name == "nt":
                        folded = member.name.casefold()
                        if folded in windows_seen:
                            raise ValueError("Archive has Windows path case collisions.")
                        windows_seen.add(folded)
                    if member.isdir():
                        if stage:
                            (stage / Path(*p.parts)).mkdir(parents=True, exist_ok=True)
                        continue
                    if not member.isfile():
                        raise ValueError("Links and special archive members are not restored.")
                    source = tar.extractfile(member)
                    if p.parts[0] == "__migration__":
                        if member.size > 64 * 1024 * 1024:
                            raise ValueError("Migration metadata is unexpectedly large.")
                        data = source.read()
                        if member.name == "__migration__/snapshot-files.jsonl":
                            internal_manifest = data
                        elif member.name == "__migration__/snapshot.json":
                            internal_snapshot = json.loads(data)
                        else:
                            env_metadata[member.name] = data
                        if stage:
                            target = stage / Path(*p.parts)
                            target.parent.mkdir(parents=True, exist_ok=True)
                            target.write_bytes(data)
                        continue
                    rel = PurePosixPath(*p.parts[1:]).as_posix()
                    target = stage / Path(*p.parts) if stage else None
                    if target:
                        target.parent.mkdir(parents=True, exist_ok=True)
                    digest, count = hashlib.sha256(), 0
                    output = target.open("xb") if target else None
                    try:
                        while True:
                            data = source.read(BLOCK)
                            if not data:
                                break
                            digest.update(data)
                            count += len(data)
                            if output:
                                output.write(data)
                    finally:
                        if output:
                            output.close()
                    if count != member.size:
                        raise ValueError("Truncated original file.")
                    actual[rel] = {"bytes": count, "sha256": digest.hexdigest()}
                    done_bytes += count
                    now = time.monotonic()
                    if now - last_progress >= 30:
                        print(json.dumps({"phase": "payload_verify" if not stage else "restore",
                                          "files": len(actual), "source_bytes": done_bytes,
                                          "elapsed_seconds": round(now - started, 1)}), flush=True)
                        last_progress = now
            # Tar EOF is earlier than compression/encryption EOF. Authenticate
            # and validate the frame tail too, before publishing restored files.
            while decoded.read(BLOCK):
                pass
        while encrypted.read(BLOCK):
            pass
    if internal_manifest is None or internal_snapshot is None:
        raise ValueError("Snapshot verification metadata is missing.")
    entries = [json.loads(line) for line in internal_manifest.splitlines() if line]
    expected = {r["path"]: r for r in entries}
    if len(expected) != len(entries) or set(actual) != set(expected) or len(actual) != obj["files"]:
        raise ValueError("Restored file set does not match the snapshot.")
    if internal_snapshot.get("bundle_id") != obj["bundle_id"] or sum(r["bytes"] for r in entries) != obj["source_bytes"]:
        raise ValueError("Snapshot summary does not match its authenticated manifest.")
    for rel, row in expected.items():
        safe_relative(rel)
        if actual[rel] != {"bytes": row["bytes"], "sha256": row["sha256"]}:
            raise ValueError("An original-file hash does not match.")
        if stage:
            target = stage / "project" / Path(*PurePosixPath(rel).parts)
            os.utime(target, ns=(row["mtime_ns"], row["mtime_ns"]))
            if os.name != "nt":
                target.chmod(row["mode"])
    if ".env" not in actual or not obj.get("env_included"):
        raise ValueError("Requested secret environment file was not restored.")
    if stage:
        for d in reversed(internal_snapshot["directories"]):
            safe_relative(d["path"])
            target = stage / "project" / Path(*PurePosixPath(d["path"]).parts)
            os.utime(target, ns=(d["mtime_ns"], d["mtime_ns"]))
        owner_only(stage / "project/.env")
    return {"files": len(actual), "source_bytes": done_bytes, "env_verified": True,
            "all_file_hashes_verified": True, "git_head": internal_snapshot["git"]["head"]}


def verify(folder, key_file):
    obj, enc = load_bundle(folder, key_file)
    # This check emits no plaintext and validates every AEAD tag and file hash.
    result = inspect_payload(folder, obj, enc)
    atomic_json(Path(folder) / "VERIFIED.json", {**result, "format": FORMAT,
                                               "bundle_id": obj["bundle_id"]})
    print(json.dumps({"phase": "verified", **result}), flush=True)
    return result


def restore(folder, key_file, target):
    folder, target = Path(folder).resolve(), Path(target).resolve()
    if target.exists():
        raise FileExistsError("Restore target must not exist; existing data is never overwritten.")
    if target == target.parent or target.is_relative_to(folder) or folder.is_relative_to(target):
        raise ValueError("Restore target must be separate from the transfer bundle.")
    obj, enc = load_bundle(folder, key_file)
    check_authentication(folder, obj, enc)
    target.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(target.parent).free < obj["source_bytes"] + 2 * 1024 ** 3:
        raise OSError("Target disk needs snapshot size plus at least 2 GiB free.")
    stage = target.parent / f"_restore-{target.name}-{uuid.uuid4().hex}"
    stage.mkdir()
    try:
        owner_only(stage)
        result = inspect_payload(folder, obj, enc, stage=stage)
        # Preserve encrypted-internal metadata in a project-owned runtime folder.
        meta_target = stage / "project/outputs/migration-restored" / obj["bundle_id"]
        meta_target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(stage / "__migration__", meta_target)
        atomic_json(meta_target / "RESTORED.json", result)
        owner_only(stage / "project")
        os.replace(stage / "project", target)
        stage.rmdir()
        print(json.dumps({"phase": "restored", "target": str(target), **result}), flush=True)
        return result
    except BaseException:
        if stage.exists():
            # This is exactly the unique staging directory created above.
            if stage.resolve().parent != target.parent.resolve() or stage.is_symlink() or not stage.name.startswith("_restore-"):
                raise RuntimeError("Refusing cleanup outside owned restore staging.")
            shutil.rmtree(stage)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("pack")
    create.add_argument("--root", type=Path, required=True)
    create.add_argument("--out", type=Path, required=True)
    create.add_argument("--key-file", type=Path, required=True)
    create.add_argument("--metadata-dir", type=Path)
    create.add_argument("--volume-gib", type=float, default=2)
    create.add_argument("--level", type=int, default=3)
    create.add_argument("--threads", type=int, default=2)
    create.add_argument("--min-free-gib", type=float, default=8)
    for command in ("verify", "restore"):
        item = commands.add_parser(command)
        item.add_argument("--bundle", type=Path, required=True)
        item.add_argument("--key-file", type=Path, required=True)
        if command == "restore":
            item.add_argument("--target", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "pack":
            pack(args.root, args.out, args.key_file, args.metadata_dir,
                 int(args.volume_gib * 1024 ** 3), args.level, args.threads,
                 min_free_bytes=int(args.min_free_gib * 1024 ** 3))
        elif args.command == "verify":
            verify(args.bundle, args.key_file)
        else:
            restore(args.bundle, args.key_file, args.target)
    except Exception as exc:
        # Never print file contents, environment variables, keys, or raw headers.
        print(json.dumps({"phase": "failed", "error_type": type(exc).__name__,
                          "reason": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
