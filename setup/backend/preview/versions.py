"""Local version manager for the preview site (initial, previous, current).

Snapshots are stored locally under setup/data/versions/{initial,previous,current}
so switching tabs in the UI is an instant static-file read. Client changes and
merges always target the live `current` version (runner.live_path() / DEMO_REPO
main branch), never whichever snapshot tab happens to be open in the preview.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import tarfile
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

SETUP = Path(__file__).resolve().parents[2]
REPO = SETUP.parent
VERSIONS_DIR = SETUP / "data" / "versions"
DEMO_REPO = SETUP / "data" / "demo_repo"

SLOTS = ("initial", "previous", "current")
_GIT = ["git", "-c", "user.name=War Room Bot", "-c", "user.email=warroom@localhost"]
_LOCK = threading.RLock()


class NoPreviousVersion(RuntimeError):
    """Raised when revert is requested but no previous version exists."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _state_file(root: Path) -> Path:
    return root / "state.json"


def _slot_dir(root: Path, slot: str) -> Path:
    if slot not in SLOTS:
        raise ValueError(f"Invalid version slot: {slot}")
    return root / slot


def _load_state(root: Path) -> Optional[dict]:
    path = _state_file(root)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _save_state(root: Path, state: dict) -> None:
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / f".state-{uuid.uuid4().hex}.json"
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(_state_file(root))


def _dir_digest(path: Path) -> str:
    if not path.is_dir():
        return ""
    hasher = hashlib.sha256()
    files = sorted(
        (p for p in path.rglob("*") if p.is_file() and ".git" not in p.parts),
        key=lambda p: p.relative_to(path).as_posix(),
    )
    for item in files:
        rel = item.relative_to(path).as_posix().encode("utf-8")
        hasher.update(rel)
        hasher.update(b"\0")
        hasher.update(item.read_bytes())
        hasher.update(b"\0")
    return hasher.hexdigest()


def _on_rm_error(func, path, _exc_info) -> None:
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _rmtree(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, onerror=_on_rm_error)


def _replace_dir_from_copy(src: Path, dst: Path) -> None:
    """Copy `src` into `dst` atomically via a sibling staging directory."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    stage = dst.parent / f".stage-{dst.name}-{uuid.uuid4().hex}"
    shutil.copytree(src, stage, ignore=shutil.ignore_patterns(".git"))
    _rmtree(dst)
    stage.replace(dst)


def _sync_live_dir(src: Path, dst: Path) -> None:
    """Replace contents of `dst` with files from `src` in-place (preserving `dst` itself)."""
    dst.mkdir(parents=True, exist_ok=True)
    for child in list(dst.iterdir()):
        if child.name == ".git":
            continue
        if child.is_dir():
            _rmtree(child)
        else:
            os.chmod(child, stat.S_IWRITE)
            child.unlink()
    for child in src.iterdir():
        if child.name == ".git":
            continue
        target = dst / child.name
        if child.is_dir():
            shutil.copytree(child, target)
        else:
            shutil.copy2(child, target)


def _remove_slot(root: Path, slot: str) -> None:
    _rmtree(_slot_dir(root, slot))


def _move_slot(root: Path, src_slot: str, dst_slot: str) -> None:
    src = _slot_dir(root, src_slot)
    dst = _slot_dir(root, dst_slot)
    if not src.is_dir():
        raise FileNotFoundError(f"Missing version slot: {src_slot}")
    _rmtree(dst)
    src.replace(dst)


def _git_text(args: list[str], cwd: Path) -> str:
    res = subprocess.run([*_GIT, *args], cwd=cwd, check=True, capture_output=True, text=True)
    return res.stdout.strip()


def _git_bytes(args: list[str], cwd: Path) -> bytes:
    res = subprocess.run([*_GIT, *args], cwd=cwd, check=True, capture_output=True)
    return res.stdout


def _is_demo_repo_live(live: Path) -> bool:
    if not (DEMO_REPO / ".git").exists():
        return False
    try:
        return live.resolve() == (DEMO_REPO / "demo_app").resolve()
    except OSError:
        return False


def _git_commits(demo_repo: Path) -> list[str]:
    out = _git_text(["rev-list", "--first-parent", "HEAD"], cwd=demo_repo)
    return [line.strip() for line in out.splitlines() if line.strip()]


def _commit_subject(demo_repo: Path, commit: str) -> str:
    try:
        return _git_text(["log", "-1", "--format=%s", commit], cwd=demo_repo)
    except subprocess.CalledProcessError:
        return ""


def _extract_commit_tree(demo_repo: Path, commit: str, dst: Path) -> bool:
    """Extract `<commit>:demo_app` into `dst` without touching `demo_repo`'s working tree."""
    try:
        raw = _git_bytes(["archive", "--format=tar", f"{commit}:demo_app"], cwd=demo_repo)
    except subprocess.CalledProcessError:
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    stage = dst.parent / f".stage-{dst.name}-{uuid.uuid4().hex}"
    stage.mkdir(parents=True, exist_ok=True)
    try:
        stage_root = stage.resolve()
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tf:
            for member in tf.getmembers():
                if not member.name or member.name in (".", "./"):
                    continue
                target = (stage_root / member.name).resolve()
                if not target.is_relative_to(stage_root):
                    continue
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                elif member.isfile():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    src_f = tf.extractfile(member)
                    if src_f is not None:
                        with src_f:
                            target.write_bytes(src_f.read())
        if dst.exists():
            shutil.rmtree(dst)
        stage.replace(dst)
        return True
    except Exception:
        if stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
        return False


def _meta(commit: Optional[str], digest: str, label: str) -> dict:
    return {
        "commit": commit,
        "digest": digest,
        "label": label,
        "updated_at": _now_iso(),
    }


def _reseed_from_live(root: Path, live: Path, commit: Optional[str], label: str) -> dict:
    _remove_slot(root, "previous")
    _replace_dir_from_copy(live, _slot_dir(root, "initial"))
    _replace_dir_from_copy(live, _slot_dir(root, "current"))
    digest = _dir_digest(live)
    state = {
        "initial": _meta(commit, digest, "Initial project"),
        "previous": None,
        "current": _meta(commit, digest, label),
    }
    _save_state(root, state)
    return state


def sync_versions(live_dir_fn: Callable[[], Path], root: Optional[Path] = None) -> dict:
    """Ensure local version snapshots match the live site and return the public status."""
    vroot = root or VERSIONS_DIR
    with _LOCK:
        live = Path(live_dir_fn())
        if not live.is_dir():
            return _format_status(vroot, None)

        state = _load_state(vroot)
        has_initial = _slot_dir(vroot, "initial").is_dir()
        has_current = _slot_dir(vroot, "current").is_dir()

        if _is_demo_repo_live(live):
            state = _sync_git_repo(vroot, live, state, has_initial and has_current)
        else:
            state = _sync_plain_dir(vroot, live, state, has_initial and has_current)
        return _format_status(vroot, state)


def _sync_git_repo(vroot: Path, live: Path, state: Optional[dict], ready: bool) -> dict:
    commits = _git_commits(DEMO_REPO)
    if not commits:
        return state or {}
    head = commits[0]
    root_commit = commits[-1]

    if not ready or state is None or not isinstance(state.get("initial"), dict) or not isinstance(state.get("current"), dict):
        if len(commits) == 1:
            return _reseed_from_live(vroot, live, head, "Initial project")
        _extract_commit_tree(DEMO_REPO, root_commit, _slot_dir(vroot, "initial"))
        prev_sha = commits[1]
        _extract_commit_tree(DEMO_REPO, prev_sha, _slot_dir(vroot, "previous"))
        _replace_dir_from_copy(live, _slot_dir(vroot, "current"))
        state = {
            "initial": _meta(root_commit, _dir_digest(_slot_dir(vroot, "initial")), "Initial project"),
            "previous": _meta(prev_sha, _dir_digest(_slot_dir(vroot, "previous")), _commit_subject(DEMO_REPO, prev_sha) or "Previous version"),
            "current": _meta(head, _dir_digest(live), _commit_subject(DEMO_REPO, head) or "Current version"),
        }
        _save_state(vroot, state)
        return state

    initial_commit = state["initial"].get("commit")
    current_commit = state["current"].get("commit")

    # Detect POST /dev/reset (re-initialized repo)
    if root_commit != initial_commit or (len(commits) == 1 and head != current_commit):
        return _reseed_from_live(vroot, live, head, "Initial project")

    # Detect new merge(s) on main
    if head != current_commit:
        if len(commits) >= 2 and commits[1] == current_commit:
            _move_slot(vroot, "current", "previous")
            state["previous"] = dict(state["current"])
        elif len(commits) >= 2:
            prev_sha = commits[1]
            if _extract_commit_tree(DEMO_REPO, prev_sha, _slot_dir(vroot, "previous")):
                state["previous"] = _meta(
                    prev_sha,
                    _dir_digest(_slot_dir(vroot, "previous")),
                    _commit_subject(DEMO_REPO, prev_sha) or "Previous version",
                )
        _replace_dir_from_copy(live, _slot_dir(vroot, "current"))
        state["current"] = _meta(head, _dir_digest(live), _commit_subject(DEMO_REPO, head) or "Current version")
        _save_state(vroot, state)

    return state


def _sync_plain_dir(vroot: Path, live: Path, state: Optional[dict], ready: bool) -> dict:
    digest = _dir_digest(live)
    if not ready or state is None or not isinstance(state.get("initial"), dict) or not isinstance(state.get("current"), dict):
        return _reseed_from_live(vroot, live, None, "Initial project")

    if digest != state["current"].get("digest"):
        _move_slot(vroot, "current", "previous")
        state["previous"] = dict(state["current"])
        _replace_dir_from_copy(live, _slot_dir(vroot, "current"))
        state["current"] = _meta(None, digest, "Current version")
        _save_state(vroot, state)

    return state


def revert_to_previous(live_dir_fn: Callable[[], Path], root: Optional[Path] = None) -> dict:
    """Promote `previous` to `current`, delete old `current`, and clear `previous`."""
    vroot = root or VERSIONS_DIR
    with _LOCK:
        sync_versions(live_dir_fn, root=vroot)
        state = _load_state(vroot)
        prev_dir = _slot_dir(vroot, "previous")
        if state is None or not state.get("previous") or not prev_dir.is_dir():
            raise NoPreviousVersion("No previous version is available to restore.")

        live = Path(live_dir_fn())
        prev_meta = dict(state["previous"])

        if _is_demo_repo_live(live):
            prev_commit = prev_meta.get("commit")
            reverted_git = False
            if prev_commit:
                try:
                    subprocess.run(
                        [*_GIT, "merge-base", "--is-ancestor", prev_commit, "HEAD"],
                        cwd=DEMO_REPO,
                        check=True,
                        capture_output=True,
                    )
                    _git_text(["reset", "--hard", prev_commit], cwd=DEMO_REPO)
                    reverted_git = True
                except subprocess.CalledProcessError:
                    reverted_git = False
            if not reverted_git:
                _sync_live_dir(prev_dir, live)
                _git_text(["add", "-A", "demo_app"], cwd=DEMO_REPO)
                status = _git_text(["status", "--porcelain", "--", "demo_app"], cwd=DEMO_REPO)
                if status:
                    _git_text(["commit", "-m", "Revert to previous version"], cwd=DEMO_REPO)
                prev_meta["commit"] = _git_text(["rev-parse", "HEAD"], cwd=DEMO_REPO)
        else:
            # Never mutate the shared <repo>/demo_app seed folder directly.
            try:
                is_seed = live.resolve() == (REPO / "demo_app").resolve()
            except OSError:
                is_seed = False
            if not is_seed:
                _sync_live_dir(prev_dir, live)

        _remove_slot(vroot, "current")
        _move_slot(vroot, "previous", "current")
        _remove_slot(vroot, "previous")

        prev_meta["digest"] = _dir_digest(_slot_dir(vroot, "current"))
        prev_meta["updated_at"] = _now_iso()
        state["current"] = prev_meta
        state["previous"] = None
        _save_state(vroot, state)

        return _format_status(vroot, state)


def slot_dir(slot: str, live_dir_fn: Callable[[], Path], root: Optional[Path] = None) -> Optional[Path]:
    """Return the local directory for `slot` ('initial', 'previous', 'current'), or None if absent."""
    if slot not in SLOTS:
        return None
    vroot = root or VERSIONS_DIR
    sync_versions(live_dir_fn, root=vroot)
    target = _slot_dir(vroot, slot)
    return target if target.is_dir() else None


def _format_slot(root: Path, slot: str, meta: Optional[dict]) -> dict:
    exists = meta is not None and _slot_dir(root, slot).is_dir()
    if not exists or meta is None:
        return {"exists": False, "label": "", "updated_at": None, "commit": None}
    return {
        "exists": True,
        "label": meta.get("label") or "",
        "updated_at": meta.get("updated_at"),
        "commit": meta.get("commit"),
    }


def _format_status(root: Path, state: Optional[dict]) -> dict:
    state = state or {}
    initial = _format_slot(root, "initial", state.get("initial"))
    previous = _format_slot(root, "previous", state.get("previous"))
    current = _format_slot(root, "current", state.get("current"))
    return {
        "initial": initial,
        "previous": previous,
        "current": current,
        "can_revert": previous["exists"],
    }
