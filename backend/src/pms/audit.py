"""Append-only, hash-chained audit log with an externally stored manifest.

A hash chain alone cannot reveal a truncated tail or a fully re-computed log. The manifest (final head hash,
entry count, file sha256) must be stored separately from the log (different directory / repo / medium) and is
REQUIRED by the CLI verifier. Optional streaming append (`AuditLog(path)`) writes each entry as it happens;
no crash-recovery or write-ahead guarantee is claimed.
"""
from __future__ import annotations
import hashlib
import json
import os
from typing import List, Optional


def _canon(body: dict) -> str:
    return json.dumps(body, sort_keys=True, separators=(",", ":"))


class AuditLog:
    GENESIS = "0" * 64

    def __init__(self, path: Optional[str] = None, fsync: bool = False):
        self.entries: List[dict] = []
        self.head = self.GENESIS
        self._fh = open(path, "w") if path else None
        self._fsync = fsync

    def append(self, kind: str, payload: dict) -> str:
        body = {"seq": len(self.entries), "kind": kind, "payload": payload, "prev": self.head}
        h = hashlib.sha256(_canon(body).encode()).hexdigest()
        body["hash"] = h
        self.entries.append(body)
        self.head = h
        if self._fh:
            self._fh.write(_canon(body) + "\n")
            self._fh.flush()
            if self._fsync:
                os.fsync(self._fh.fileno())
        return h

    def close(self):
        if self._fh:
            self._fh.close()
            self._fh = None

    def write(self, path: str):
        with open(path, "w") as fh:
            for e in self.entries:
                fh.write(_canon(e) + "\n")


def verify_chain(path: str, expected_head: str | None = None,
                 expected_entries: int | None = None) -> tuple[bool, int, str]:
    prev, n = AuditLog.GENESIS, 0
    with open(path) as fh:
        for line in fh:
            e = json.loads(line)
            h = e.pop("hash")
            if e["prev"] != prev or e["seq"] != n:
                return False, n, f"chain broken at seq {n}"
            if hashlib.sha256(_canon(e).encode()).hexdigest() != h:
                return False, n, f"hash mismatch at seq {n}"
            prev, n = h, n + 1
    if expected_head is not None and prev != expected_head:
        return False, n, "head does not match anchor (tail truncated or log rewritten)"
    if expected_entries is not None and n != expected_entries:
        return False, n, f"entry count {n} != anchored {expected_entries}"
    return True, n, prev


def file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def write_manifest(log_path: str, manifest_path: str, head: str, entries: int) -> None:
    os.makedirs(os.path.dirname(manifest_path) or ".", exist_ok=True)
    with open(manifest_path, "w") as fh:
        json.dump({"log": os.path.basename(log_path), "head": head, "entries": entries,
                   "file_sha256": file_sha256(log_path)}, fh, indent=1)


def verify_with_manifest(log_path: str, manifest_path: str) -> tuple[bool, int, str]:
    with open(manifest_path) as fh:
        m = json.load(fh)
    if file_sha256(log_path) != m["file_sha256"]:
        # content differs from what was anchored: still run the chain check for a precise diagnosis
        ok, n, info = verify_chain(log_path, m["head"], m["entries"])
        return False, n, "log file differs from anchored manifest: " + info
    return verify_chain(log_path, m["head"], m["entries"])
