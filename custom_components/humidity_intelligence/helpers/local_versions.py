"""Local HI-only snapshot helpers.

This module intentionally does not implement restore, rollback, HACS interception,
startup snapshotting, entity creation, or runtime-engine behavior.
"""

from __future__ import annotations

import asyncio
import errno
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from typing import Any, Callable, Iterator

from ..const import DOMAIN

try:  # Home Assistant is optional for direct test harnesses.
    from homeassistant.const import __version__ as HA_VERSION
except Exception:  # pragma: no cover - exercised in local direct tests without HA.
    HA_VERSION = "unknown"


SNAPSHOT_ROOT_DIR = "humidity_intelligence_local_snapshots"
SNAPSHOTS_DIR = "snapshots"
TMP_DIR = "tmp"
_CLEANUP_DIR = ".cleanup"
SNAPSHOT_SCHEMA = 1
LOCAL_VERSION_LOCK_KEY = "_local_versions_lock"
LOCAL_VERSION_STATE_KEY = "local_version_preservation"

DEFAULT_RETAIN_COUNT = 2
MIN_RETAIN_COUNT = 1
MAX_RETAIN_COUNT = 5
DEFAULT_MAX_TOTAL_BYTES = 50 * 1024 * 1024
HARD_MAX_TOTAL_BYTES = 250 * 1024 * 1024
STALE_PARTIAL_SECONDS = 24 * 60 * 60

_SNAPSHOT_ID_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")
_EXCLUDED_DIRS = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
}
_EXCLUDED_FILES = {
    ".DS_Store",
}


class LocalVersionError(Exception):
    """Snapshot tooling failure with a stable category for services/diagnostics."""

    def __init__(self, category: str, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.category = category
        self.message = message
        self.details = details or {}

    def as_dict(self) -> dict[str, Any]:
        return {
            "success": False,
            "latest_error_category": self.category,
            "message": self.message,
            "details": self.details,
        }


async def async_create_local_backup(
    hass: Any,
    *,
    retain_count: int = DEFAULT_RETAIN_COUNT,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
    now: datetime | None = None,
    nonce: str | None = None,
    home_assistant_version: str | None = None,
) -> dict[str, Any]:
    """Create one local HI-only snapshot through a single executor job."""

    lock = _local_version_lock(hass)
    async with lock:
        try:
            result = await hass.async_add_executor_job(
                partial(
                    create_local_backup_sync,
                    hass.config.path,
                    retain_count=retain_count,
                    max_total_bytes=max_total_bytes,
                    now=now,
                    nonce=nonce,
                    home_assistant_version=home_assistant_version or HA_VERSION,
                )
            )
        except LocalVersionError as err:
            _set_cached_local_version_status(hass, _error_status("create", err))
            raise

        _set_cached_local_version_status(hass, _compact_status_from_create(result))
        return result


async def async_list_saved_versions(hass: Any) -> dict[str, Any]:
    """List local HI-only snapshots through a single executor job."""

    lock = _local_version_lock(hass)
    async with lock:
        try:
            result = await hass.async_add_executor_job(
                partial(list_saved_versions_sync, hass.config.path)
            )
        except LocalVersionError as err:
            _set_cached_local_version_status(hass, _error_status("list", err))
            raise

        _set_cached_local_version_status(hass, _compact_status_from_list(result))
        return result


async def async_local_version_status(hass: Any) -> dict[str, Any]:
    """Return compact snapshot status for diagnostics/self-check surfaces."""

    try:
        return _compact_status_from_list(await async_list_saved_versions(hass))
    except LocalVersionError as err:
        return _error_status("status", err)


def cached_local_version_status(hass: Any) -> dict[str, Any]:
    """Return the last known compact status without doing filesystem I/O."""

    return (
        (getattr(hass, "data", {}) or {})
        .get(DOMAIN, {})
        .get(LOCAL_VERSION_STATE_KEY, _not_checked_status())
    )


def create_local_backup_sync(
    config_path: Callable[..., str],
    *,
    retain_count: int = DEFAULT_RETAIN_COUNT,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
    now: datetime | None = None,
    nonce: str | None = None,
    home_assistant_version: str = "unknown",
    stale_partial_seconds: int = STALE_PARTIAL_SECONDS,
) -> dict[str, Any]:
    """Create one local HI-only snapshot.

    This function performs blocking filesystem work and must be called from an
    executor when invoked by Home Assistant service handlers.
    """

    created_at = _utc_now(now)
    config_root = _path_from_config(config_path)
    active_root = _active_integration_path(config_path)
    snapshot_root = _snapshot_root(config_path)
    snapshots_root = snapshot_root / SNAPSHOTS_DIR
    tmp_root = snapshot_root / TMP_DIR
    retain_count = _bounded_retain_count(retain_count)
    max_total_bytes = _bounded_max_total_bytes(max_total_bytes)

    manifest = _read_active_manifest(active_root)
    source_manifest = _build_file_manifest(active_root)
    source_hash = _tree_hash(source_manifest)
    snapshot_id = _snapshot_id(manifest["version"], created_at, source_hash)
    partial_id = _safe_id_part(nonce or secrets.token_hex(4))
    partial_dir = tmp_root / f"{snapshot_id}.{partial_id}.partial"
    final_dir = snapshots_root / snapshot_id

    _ensure_snapshot_path(snapshot_root, config_root)
    _ensure_snapshot_path(snapshots_root, snapshot_root)
    _ensure_snapshot_path(tmp_root, snapshot_root)
    _ensure_snapshot_path(partial_dir, snapshot_root)
    _ensure_snapshot_path(final_dir, snapshot_root)
    with _snapshot_directories(snapshot_root) as (root_fd, tmp_fd, snapshots_fd), ExitStack() as staging:
        cleaned_partials = _cleanup_stale_partials(
            tmp_fd, root_fd,
            now=created_at,
            stale_after_seconds=stale_partial_seconds,
        )
        try:
            os.stat(snapshot_id, dir_fd=snapshots_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise LocalVersionError(
                "duplicate_snapshot_id",
                f"Local HI-only snapshot already exists: {snapshot_id}",
                details={"snapshot_id": snapshot_id},
            )
        # Reserve the staging directory itself to check writability and ownership.
        try:
            os.mkdir(partial_dir.name, mode=0o700, dir_fd=tmp_fd)
            partial_fd = staging.enter_context(_directory(partial_dir.name, tmp_fd))
            partial_identity = os.fstat(partial_fd)
        except FileExistsError as err:
            raise LocalVersionError(
                "partial_snapshot_exists",
                f"Partial snapshot path already exists: {partial_dir.name}",
                details={"partial": partial_dir.name},
            ) from err
        except OSError as err:
            raise _local_version_os_error(
                err, "snapshot_root_unwritable", "Unable to create the local HI-only staging directory."
            ) from err

        try:
            os.mkdir(DOMAIN, mode=0o700, dir_fd=partial_fd)
            with _directory(DOMAIN, partial_fd) as package_fd:
                _copy_snapshot_files(active_root, package_fd, source_manifest)
                copied_manifest = _read_manifest(Path("manifest.json"), parent_fd=package_fd)
                if copied_manifest.get("domain") != DOMAIN or copied_manifest.get("version") != manifest["version"]:
                    raise LocalVersionError(
                        "copied_manifest_mismatch",
                        "Copied manifest no longer matches the active Humidity Intelligence manifest.",
                    )
                copied_files = _build_file_manifest(Path("."), parent_fd=package_fd)
            copied_hash = _tree_hash(copied_files)
            if copied_hash != source_hash:
                raise LocalVersionError(
                    "copied_hash_mismatch",
                    "Copied file hash does not match the active integration tree captured before copy.",
                )

            metadata = {
                "schema": SNAPSHOT_SCHEMA,
                "domain": DOMAIN,
                "created_at_utc": _format_created_at(created_at),
                "source": f"/config/custom_components/{DOMAIN}",
                "manifest_version": manifest["version"],
                "manifest_domain": manifest["domain"],
                "snapshot_id": snapshot_id,
                "file_count": len(copied_files),
                "total_bytes": sum(row["size"] for row in copied_files),
                "content_hash": f"sha256:{copied_hash}",
                "home_assistant_version": home_assistant_version or "unknown",
                "created_by": f"{DOMAIN}.create_local_backup",
                "running_code_unchanged_until_restart": True,
            }
            files_payload = {
                "schema": SNAPSHOT_SCHEMA,
                "domain": DOMAIN,
                "snapshot_id": snapshot_id,
                "files": copied_files,
            }
            _write_staged_json(partial_fd, "files.json", files_payload)
            _write_staged_json(partial_fd, "snapshot.json", metadata)
            _validate_snapshot_dir(partial_fd, snapshot_id)
            try:
                current = os.stat(partial_dir.name, dir_fd=tmp_fd, follow_symlinks=False)
                if not stat.S_ISDIR(current.st_mode) or not os.path.samestat(current, partial_identity):
                    raise LocalVersionError("snapshot_finalize_failed", "The staging directory changed before finalization.")
                if not os.path.samestat(snapshots_root.lstat(), os.fstat(snapshots_fd)):
                    raise LocalVersionError("snapshot_finalize_failed", "The saved snapshot directory changed before finalization.")
                os.rename(partial_dir.name, snapshot_id, src_dir_fd=tmp_fd, dst_dir_fd=snapshots_fd)
                if not os.path.samestat(os.stat(snapshot_id, dir_fd=snapshots_fd, follow_symlinks=False), partial_identity):
                    raise LocalVersionError("snapshot_finalize_failed", "The finalized snapshot changed before verification.")
            except OSError as err:
                raise _local_version_os_error(
                    err,
                    "snapshot_finalize_failed",
                    "Failed to finalize local HI-only snapshot.",
                ) from err
        except Exception as error:
            try:
                _remove_snapshot_child(tmp_fd, partial_dir.name, partial_identity, root_fd)
            except (OSError, LocalVersionError) as cleanup_error:
                if isinstance(error, LocalVersionError):
                    if isinstance(cleanup_error, OSError):
                        error.details["cleanup_errno"] = cleanup_error.errno
                    else:
                        error.details["cleanup_error"] = cleanup_error.message
                error.add_note("The incomplete local snapshot could not be cleaned up.")
            raise

        retention = _enforce_retention(
            snapshots_fd, root_fd,
            retain_count=retain_count,
            max_total_bytes=max_total_bytes,
            protected_snapshot_id=snapshot_id,
            published_identity=partial_identity,
        )
    return {
        "success": True,
        "operation": "create",
        "snapshot_id": snapshot_id,
        "created_at_utc": metadata["created_at_utc"],
        "manifest_version": manifest["version"],
        "file_count": metadata["file_count"],
        "total_bytes": metadata["total_bytes"],
        "content_hash": metadata["content_hash"],
        "retained_snapshots": retention["retained_snapshots"],
        "retained_count": len(retention["retained_snapshots"]),
        "deleted_snapshots": retention["deleted_snapshots"],
        "retention_warnings": retention["warnings"],
        "partial_snapshots_cleaned": cleaned_partials,
        "latest_error_category": None,
        "running_code_unchanged_until_restart": True,
        "retention": {
            "retain_count": retain_count,
            "max_total_bytes": max_total_bytes,
            "hard_max_total_bytes": HARD_MAX_TOTAL_BYTES,
        },
    }


def list_saved_versions_sync(config_path: Callable[..., str]) -> dict[str, Any]:
    """List finalized local HI-only snapshots."""

    snapshot_root = _snapshot_root(config_path)
    snapshot_root_exists = False
    snapshot_root_writable = False
    valid: list[dict[str, Any]] = []
    invalid: list[dict[str, Any]] = []
    warnings: list[dict[str, str]] = []

    # Open each storage component relative to its parent. Listing never creates it.
    try:
        with ExitStack() as opened:
            config_fd = opened.enter_context(_directory(_path_from_config(config_path), config_parent=True))
            try:
                root_fd = opened.enter_context(_directory(snapshot_root.name, config_fd))
            except FileNotFoundError:
                pass
            else:
                snapshot_root_exists = True
                snapshot_root_writable = os.access(".", os.W_OK, dir_fd=root_fd)
                warnings = _cleanup_recovery_warnings(root_fd)
                try:
                    snapshots_fd = opened.enter_context(_directory(SNAPSHOTS_DIR, root_fd))
                except FileNotFoundError:
                    pass
                else:
                    checked, invalid = _inspect_snapshots(snapshots_fd)
                    valid = [summary for summary, _identity in checked]
    except OSError as err:
        raise _local_version_os_error(
            err, "snapshot_root_invalid", "Unable to open or list the local HI-only snapshot directories."
        ) from err

    latest = valid[-1] if valid else None
    return {
        "success": True,
        "operation": "list",
        "valid_snapshots": valid,
        "invalid_snapshots": invalid,
        "retention_warnings": warnings,
        "latest_snapshot": latest,
        "retained_count": len(valid),
        "total_size": sum(int(item.get("total_bytes") or 0) for item in valid),
        "snapshot_root_exists": bool(snapshot_root_exists),
        "snapshot_root_writable": snapshot_root_writable,
        "latest_error_category": None,
        "retention": {
            "retain_count": DEFAULT_RETAIN_COUNT,
            "max_total_bytes": DEFAULT_MAX_TOTAL_BYTES,
            "hard_max_total_bytes": HARD_MAX_TOTAL_BYTES,
        },
    }


def _local_version_lock(hass: Any) -> asyncio.Lock:
    domain_data = hass.data.setdefault(DOMAIN, {})
    lock = domain_data.get(LOCAL_VERSION_LOCK_KEY)
    if lock is None:
        lock = asyncio.Lock()
        domain_data[LOCAL_VERSION_LOCK_KEY] = lock
    return lock


def _set_cached_local_version_status(hass: Any, status: dict[str, Any]) -> None:
    hass.data.setdefault(DOMAIN, {})[LOCAL_VERSION_STATE_KEY] = status


def _not_checked_status() -> dict[str, Any]:
    return {
        "feature_status": "available",
        "status": "not_checked",
        "snapshot_root": f"/config/{SNAPSHOT_ROOT_DIR}",
        "snapshot_root_exists": False,
        "snapshot_root_writable": None,
        "snapshot_count": 0,
        "latest_snapshot_id": None,
        "latest_snapshot_version": None,
        "latest_snapshot_created_at_utc": None,
        "latest_create_status": None,
        "retention_warning_count": 0,
        "latest_list_status": None,
        "latest_error_category": None,
        "retention": {
            "retain_count": DEFAULT_RETAIN_COUNT,
            "max_total_bytes": DEFAULT_MAX_TOTAL_BYTES,
            "hard_max_total_bytes": HARD_MAX_TOTAL_BYTES,
        },
    }


def _compact_status_from_create(result: dict[str, Any]) -> dict[str, Any]:
    status = _not_checked_status()
    status.update(
        {
            "status": "created",
            "snapshot_root_exists": True,
            "snapshot_root_writable": True,
            "snapshot_count": result.get("retained_count", 0),
            "latest_snapshot_id": result.get("snapshot_id"),
            "latest_snapshot_version": result.get("manifest_version"),
            "latest_snapshot_created_at_utc": result.get("created_at_utc"),
            "latest_create_status": "success",
            "retention_warning_count": len(result.get("retention_warnings", [])),
            "latest_error_category": None,
            "retention": result.get("retention") or status["retention"],
        }
    )
    return status


def _compact_status_from_list(result: dict[str, Any]) -> dict[str, Any]:
    latest = result.get("latest_snapshot") or {}
    status = _not_checked_status()
    status.update(
        {
            "status": "listed",
            "snapshot_root_exists": bool(result.get("snapshot_root_exists")),
            "snapshot_root_writable": result.get("snapshot_root_writable"),
            "snapshot_count": result.get("retained_count", 0),
            "latest_snapshot_id": latest.get("snapshot_id"),
            "latest_snapshot_version": latest.get("manifest_version"),
            "latest_snapshot_created_at_utc": latest.get("created_at_utc"),
            "latest_list_status": "success",
            "retention_warning_count": len(result.get("retention_warnings", [])),
            "latest_error_category": result.get("latest_error_category"),
            "retention": result.get("retention") or status["retention"],
        }
    )
    return status


def _error_status(operation: str, err: LocalVersionError) -> dict[str, Any]:
    status = _not_checked_status()
    status.update(
        {
            "status": "failed",
            f"latest_{operation}_status": "failed",
            "latest_error_category": err.category,
        }
    )
    return status


def _path_from_config(config_path: Callable[..., str]) -> Path:
    try:
        return Path(config_path()).resolve()
    except TypeError:
        return Path(config_path("")).resolve()


def _active_integration_path(config_path: Callable[..., str]) -> Path:
    return Path(config_path("custom_components", DOMAIN)).resolve()


def _snapshot_root(config_path: Callable[..., str]) -> Path:
    return Path(config_path(SNAPSHOT_ROOT_DIR))


def _ensure_snapshot_path(path: Path, root: Path) -> None:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError as err:
        raise LocalVersionError(
            "snapshot_path_outside_root",
            "Refusing to write outside the configured local HI-only snapshot root.",
            details={"path": path.name},
        ) from err


@contextmanager
def _snapshot_directories(snapshot_root: Path) -> Iterator[tuple[int, int, int]]:
    """Open the two disjoint storage directories once, without accepting links."""
    if not shutil.rmtree.avoids_symlink_attacks or not hasattr(os, "O_NOFOLLOW"):
        raise LocalVersionError("snapshot_delete_unsupported", "Secure local snapshot cleanup is unavailable.")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as opened:
        def open_or_create(parent_fd: int, name: str) -> int:
            try:
                os.mkdir(name, mode=0o700, dir_fd=parent_fd)
            except FileExistsError:
                pass
            fd = os.open(name, flags, dir_fd=parent_fd)
            opened.callback(os.close, fd)
            return fd

        try:
            # HA's configured directory may itself be mounted or linked.
            config_fd = opened.enter_context(_directory(snapshot_root.parent, config_parent=True))
            root_fd = open_or_create(config_fd, snapshot_root.name)
            snapshots_fd = open_or_create(root_fd, SNAPSHOTS_DIR)
            tmp_fd = open_or_create(root_fd, TMP_DIR)
        except OSError as err:
            raise _local_version_os_error(
                err, "snapshot_root_unwritable", "Unable to open the local HI-only snapshot directories."
            ) from err
        yield root_fd, tmp_fd, snapshots_fd


def _read_active_manifest(active_root: Path) -> dict[str, str]:
    if not active_root.exists() or not active_root.is_dir():
        raise LocalVersionError(
            "active_folder_missing",
            "Active Humidity Intelligence custom integration folder was not found.",
        )
    manifest = _read_manifest(active_root / "manifest.json")
    domain = manifest.get("domain")
    version = manifest.get("version")
    if domain != DOMAIN:
        raise LocalVersionError(
            "manifest_domain_mismatch",
            "Active manifest does not belong to Humidity Intelligence.",
            details={"manifest_domain": domain},
        )
    if not version:
        raise LocalVersionError(
            "manifest_version_missing",
            "Active Humidity Intelligence manifest is missing a version.",
        )
    return {"domain": str(domain), "version": str(version)}


@contextmanager
def _directory(name: Path | str, parent_fd: int | None = None, *, config_parent: bool = False) -> Iterator[int]:
    # The configured HA directory may be linked and need only permit traversal.
    # Storage and package directories beneath it must be real, readable directories.
    mode = getattr(os, "O_PATH", getattr(os, "O_SEARCH", os.O_RDONLY)) if config_parent else os.O_RDONLY | os.O_NOFOLLOW
    fd = os.open(name, os.O_DIRECTORY | mode, dir_fd=parent_fd)
    try:
        yield fd
    finally:
        os.close(fd)


def _read_manifest(path: Path, *, parent_fd: int | None = None) -> dict[str, Any]:
    try:
        with os.fdopen(_regular_file(path, parent_fd), "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as err:
        raise LocalVersionError("manifest_missing", "Humidity Intelligence manifest.json was not found.") from err
    except ValueError as err:
        raise LocalVersionError(
            "manifest_corrupt",
            "Humidity Intelligence manifest.json is not valid JSON.",
        ) from err
    except OSError as err:
        raise _local_version_os_error(
            err,
            "manifest_read_failed",
            "Humidity Intelligence manifest.json could not be read.",
        ) from err
    if not isinstance(data, dict):
        raise LocalVersionError(
            "manifest_corrupt",
            "Humidity Intelligence manifest.json must contain a JSON object.",
        )
    return data


def _regular_file(name: Path | str, parent_fd: int | None) -> int:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise LocalVersionError("source_file_read_failed", "Expected a regular local snapshot file.")
    return fd


def _walk_snapshot_directories(
    root: Path, parent_fd: int | None,
) -> Iterator[tuple[str, list[str], list[str], int]]:
    def traversal_error(error: OSError) -> None:
        raise _local_version_os_error(error, "source_file_read_failed", "Unable to read a snapshot directory.") from error

    try:
        yield from os.fwalk(root, dir_fd=parent_fd, onerror=traversal_error)
    except FileNotFoundError as err:
        if parent_fd is None:
            raise LocalVersionError("active_folder_missing", "The active integration directory disappeared during backup.") from err
        raise LocalVersionError("snapshot_package_missing", "The copied package directory disappeared during validation.") from err
    except OSError as err:
        traversal_error(err)


def _build_file_manifest(root: Path, *, parent_fd: int | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for directory, subdirs, files, directory_fd in _walk_snapshot_directories(root, parent_fd):
        subdirs[:] = sorted(name for name in subdirs if name not in _EXCLUDED_DIRS)
        for name in sorted(files):
            if name in _EXCLUDED_FILES:
                continue
            relative = (Path(directory) / name).relative_to(root).as_posix()
            try:
                with os.fdopen(_regular_file(name, directory_fd), "rb") as source:
                    info = os.fstat(source.fileno())
                    digest = hashlib.file_digest(source, "sha256").hexdigest()
            except OSError as err:
                if err.errno == errno.ELOOP:
                    raise LocalVersionError("source_symlink_unsupported", "Local snapshots require regular files.",
                                            details={"path": relative}) from err
                raise _local_version_os_error(err, "source_file_read_failed", "Unable to read snapshot content.") from err
            rows.append({"path": relative, "size": info.st_size, "mtime_ns": info.st_mtime_ns, "sha256": digest})
    rows.sort(key=lambda row: row["path"])
    return rows


def _copy_snapshot_files(source_root: Path, package_fd: int, expected: list[dict[str, Any]]) -> None:
    for row in expected:
        relative = Path(row["path"])
        try:
            with ExitStack() as opened:
                parent_fd = package_fd
                for component in relative.parts[:-1]:
                    try:
                        os.mkdir(component, mode=0o700, dir_fd=parent_fd)
                    except FileExistsError:
                        pass
                    parent_fd = opened.enter_context(_directory(component, parent_fd))
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                fd = os.open(relative.name, flags, 0o600, dir_fd=parent_fd)
                with os.fdopen(fd, "wb") as target, open(
                    source_root / relative, "rb", opener=lambda path, _: _regular_file(path, None),
                ) as source:
                    shutil.copyfileobj(source, target)
                    target.flush()
                    info = os.fstat(source.fileno())
                    if hasattr(info, "st_flags") and os.chflags not in os.supports_fd:
                        # On BSD the stdlib cannot apply chflags via a descriptor.
                        os.fchmod(fd, stat.S_IMODE(info.st_mode))
                        os.utime(fd, ns=(info.st_atime_ns, info.st_mtime_ns))
                    else:
                        shutil.copystat(source.fileno(), fd)
        except OSError as err:
            raise _local_version_os_error(err, "snapshot_copy_failed", "Failed to copy local snapshot content.") from err


def _validate_snapshot_dir(snapshot_fd: int, expected_id: str) -> dict[str, Any]:
    try:
        with os.fdopen(_regular_file("snapshot.json", snapshot_fd), "r", encoding="utf-8") as handle:
            metadata = json.load(handle)
    except FileNotFoundError as err:
        raise LocalVersionError("snapshot_metadata_missing", "Finalized snapshot is missing snapshot.json.") from err
    except ValueError as err:
        raise LocalVersionError(
            "snapshot_metadata_corrupt",
            "Finalized snapshot metadata is not valid JSON.",
        ) from err
    except OSError as err:
        raise _local_version_os_error(
            err,
            "snapshot_metadata_read_failed",
            "Finalized snapshot metadata could not be read.",
        ) from err

    if not isinstance(metadata, dict) or metadata.get("schema") != SNAPSHOT_SCHEMA:
        raise LocalVersionError(
            "snapshot_schema_mismatch",
            "Finalized snapshot metadata schema is not supported.",
        )
    if metadata.get("domain") != DOMAIN or metadata.get("manifest_domain") != DOMAIN:
        raise LocalVersionError(
            "snapshot_domain_mismatch",
            "Finalized snapshot metadata is not for Humidity Intelligence.",
        )
    if metadata.get("snapshot_id") != expected_id:
        raise LocalVersionError(
            "snapshot_id_mismatch",
            "Finalized snapshot folder name does not match snapshot metadata.",
        )

    try:
        with _directory(DOMAIN, snapshot_fd) as package_fd:
            manifest = _read_manifest(Path("manifest.json"), parent_fd=package_fd)
            files = _build_file_manifest(Path("."), parent_fd=package_fd)
    except (FileNotFoundError, NotADirectoryError) as err:
        raise LocalVersionError("snapshot_package_missing", "Finalized snapshot is missing the copied package.") from err
    if manifest.get("domain") != DOMAIN:
        raise LocalVersionError("snapshot_manifest_domain_mismatch", "Finalized snapshot package has a different domain.")
    if str(manifest.get("version") or "") != str(metadata.get("manifest_version") or ""):
        raise LocalVersionError("snapshot_manifest_version_mismatch", "Finalized snapshot package version differs from its metadata.")

    copied_hash = _tree_hash(files)
    if metadata.get("content_hash") != f"sha256:{copied_hash}":
        raise LocalVersionError(
            "snapshot_hash_mismatch",
            "Finalized snapshot content hash does not match copied files.",
        )
    try:
        file_count = int(metadata.get("file_count") or 0)
    except (TypeError, ValueError, OverflowError):
        file_count = -1
    if file_count != len(files):
        raise LocalVersionError(
            "snapshot_file_count_mismatch",
            "Finalized snapshot file count does not match copied files.",
        )
    try:
        total_bytes = int(metadata.get("total_bytes") or 0)
    except (TypeError, ValueError, OverflowError):
        total_bytes = -1
    if total_bytes != sum(row["size"] for row in files):
        raise LocalVersionError(
            "snapshot_total_bytes_mismatch",
            "Finalized snapshot byte count does not match copied files.",
        )

    return {
        "snapshot_id": str(metadata.get("snapshot_id")),
        "created_at_utc": str(metadata.get("created_at_utc")),
        "manifest_version": str(metadata.get("manifest_version")),
        "file_count": file_count,
        "total_bytes": total_bytes,
        "content_hash": str(metadata.get("content_hash")),
        "running_code_unchanged_until_restart": bool(
            metadata.get("running_code_unchanged_until_restart")
        ),
        "pinned": bool(metadata.get("pinned", False)),
    }


def _inspect_snapshots(
    snapshots_fd: int,
) -> tuple[list[tuple[dict[str, Any], os.stat_result]], list[dict[str, str]]]:
    """Validate entries under one open storage directory and record failures individually."""
    checked = []
    invalid = []
    for name in sorted(os.listdir(snapshots_fd)):
        try:
            with _directory(name, snapshots_fd) as child_fd:
                identity = os.fstat(child_fd)
                summary = _validate_snapshot_dir(child_fd, name)
        except LocalVersionError as err:
            invalid.append({"snapshot_id": name, "error_category": err.category, "message": err.message})
        except OSError as err:
            if err.errno in {errno.ENOENT, errno.ENOTDIR, errno.ELOOP}:
                continue
            issue = _local_version_os_error(err, "snapshot_metadata_read_failed", "Unable to read this saved snapshot.")
            invalid.append({"snapshot_id": name, "error_category": issue.category, "message": issue.message})
        else:
            checked.append((summary, identity))
    checked.sort(key=lambda item: (item[0]["created_at_utc"], item[0]["snapshot_id"]))
    return checked, invalid


def _enforce_retention(
    snapshots_fd: int,
    root_fd: int,
    *,
    retain_count: int,
    max_total_bytes: int,
    protected_snapshot_id: str,
    published_identity: os.stat_result,
) -> dict[str, Any]:
    deleted: list[str] = []
    recovery = _cleanup_recovery_warnings(root_fd)
    try:
        checked, warnings = _inspect_snapshots(snapshots_fd)
    except OSError as err:
        issue = _local_version_os_error(
            err, "snapshot_retention_failed", "The retention inventory was unavailable. No backups were confirmed or pruned."
        )
        return {
            "retained_snapshots": [], "deleted_snapshots": [],
            "warnings": [*recovery, {"error_category": issue.category, "message": issue.message}],
        }

    def still_published() -> bool:
        try:
            current = os.stat(protected_snapshot_id, dir_fd=snapshots_fd, follow_symlinks=False)
        except OSError:
            return False
        return os.path.samestat(current, published_identity)

    retained = [item["snapshot_id"] for item, _identity in checked]
    confirmed = any(
        item["snapshot_id"] == protected_snapshot_id and os.path.samestat(identity, published_identity)
        for item, identity in checked
    )
    total = sum(item["total_bytes"] for item, _identity in checked)
    for item, identity in checked:
        if not confirmed or (len(retained) <= retain_count and total <= max_total_bytes):
            break
        name = item["snapshot_id"]
        if item["pinned"] or name == protected_snapshot_id:
            continue
        if not still_published():
            confirmed = False
            break
        try:
            _remove_retained_snapshot(snapshots_fd, name, identity, root_fd)
        except LocalVersionError as err:
            warnings.append({"snapshot_id": name, "error_category": err.category, "message": err.message})
            retained.remove(name)
            break
        retained.remove(name)
        total -= item["total_bytes"]
        deleted.append(name)

    if not confirmed or not still_published():
        retained = [name for name in retained if name != protected_snapshot_id]
        warnings.append({
            "snapshot_id": protected_snapshot_id, "error_category": "published_snapshot_unconfirmed",
            "message": "Retention could not confirm the newly published backup at its saved name. Further pruning was deferred.",
        })
    return {"retained_snapshots": retained, "deleted_snapshots": deleted, "warnings": [*warnings, *recovery]}


@contextmanager
def _cleanup_directory(root_fd: int) -> Iterator[int]:
    with _directory(_CLEANUP_DIR, root_fd) as custody_fd:
        custody = os.fstat(custody_fd)
        if custody.st_uid != os.geteuid() or custody.st_mode & 0o077:
            raise PermissionError(errno.EACCES, "Snapshot cleanup requires a private, owner-only directory.")
        yield custody_fd


def _cleanup_recovery_warnings(root_fd: int) -> list[dict[str, str]]:
    """Surface preserved entries without opening, modifying or retrying them."""
    try:
        with _cleanup_directory(root_fd) as custody_fd:
            names = os.listdir(custody_fd)
    except FileNotFoundError:
        return []
    except OSError as err:
        issue = _local_version_os_error(err, "snapshot_cleanup_inspection_failed",
                                        f"Unable to inspect {_CLEANUP_DIR} in the snapshot store for preserved entries.")
        return [{"error_category": issue.category, "recovery_path": _CLEANUP_DIR, "message": issue.message}]

    # Public results can identify HI's generated tokens without exposing arbitrary
    # file names that an administrator may have placed in this private directory.
    paths = {f"{_CLEANUP_DIR}/{name}" if re.fullmatch(r"[a-f0-9]{32}", name) else _CLEANUP_DIR for name in names}
    return [
        {"error_category": "snapshot_cleanup_pending", "recovery_path": path,
         "message": f"Review preserved cleanup content under {path} in the snapshot store."}
        for path in sorted(paths)
    ]


def _cleanup_stale_partials(
    parent_fd: int,
    root_fd: int,
    *,
    now: datetime,
    stale_after_seconds: int,
) -> list[str]:
    cleaned: list[str] = []
    cutoff = now.timestamp() - stale_after_seconds
    try:
        for name in sorted(os.listdir(parent_fd)):
            if not name.endswith(".partial"):
                continue
            try:
                entry = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            if not stat.S_ISDIR(entry.st_mode) or entry.st_mtime > cutoff:
                continue
            if _remove_snapshot_child(parent_fd, name, entry, root_fd, stale_before=cutoff):
                cleaned.append(name)
    except OSError as err:
        raise _local_version_os_error(err, "snapshot_delete_failed", "Failed to clean up incomplete snapshots.") from err
    return cleaned


def _remove_snapshot_child(
    parent_fd: int, name: str, expected: os.stat_result, root_fd: int, *, stale_before: float | None = None,
) -> bool:
    """Claim a candidate privately before deleting anything; never unlink its public name."""
    with ExitStack() as opened:
        try:
            selected_fd = opened.enter_context(_directory(name, parent_fd))
        except OSError as err:
            if err.errno in {errno.ENOENT, errno.ENOTDIR, errno.ELOOP}:
                return False
            raise
        selected = os.fstat(selected_fd)
        if not os.path.samestat(selected, expected) or (stale_before is not None and selected.st_mtime > stale_before):
            return False
        try:
            os.mkdir(_CLEANUP_DIR, mode=0o700, dir_fd=root_fd)
        except FileExistsError:
            pass
        custody_fd = opened.enter_context(_cleanup_directory(root_fd))
        # An exclusive empty slot can receive only a directory. Any replacement
        # at the original name after this rename stays outside the cleanup.
        claim = secrets.token_hex(16)
        os.mkdir(claim, mode=0o700, dir_fd=custody_fd)
        try:
            os.rename(name, claim, src_dir_fd=parent_fd, dst_dir_fd=custody_fd)
        except OSError as err:
            os.rmdir(claim, dir_fd=custody_fd)
            if err.errno in {errno.ENOENT, errno.ENOTDIR, errno.EISDIR}:
                return False
            raise
        recovery = f"{_CLEANUP_DIR}/{claim}"
        try:
            claimed = os.stat(claim, dir_fd=custody_fd, follow_symlinks=False)
            if not os.path.samestat(claimed, expected) or (stale_before is not None and claimed.st_mtime > stale_before):
                # The original name may already be occupied. Preserve the entire
                # entry for recovery without overwriting anything at that name.
                raise LocalVersionError(
                    "snapshot_delete_failed", f"A changed entry was preserved under {recovery} in the snapshot store."
                )
            shutil.rmtree(claim, dir_fd=custody_fd)
        except OSError as err:
            raise _local_version_os_error(
                err, "snapshot_delete_failed", f"Cleanup was incomplete under {recovery} in the snapshot store."
            ) from err
        return True


def _remove_retained_snapshot(parent_fd: int, name: str, identity: os.stat_result, root_fd: int) -> None:
    try:
        if not _remove_snapshot_child(parent_fd, name, identity, root_fd):
            raise LocalVersionError("snapshot_delete_failed", "The selected snapshot changed during retention.")
    except OSError as err:
        raise _local_version_os_error(err, "snapshot_delete_failed", "Failed to remove a saved snapshot.") from err


def _write_staged_json(parent_fd: int, name: str, payload: dict[str, Any]) -> None:
    # Only the directory rename publishes these files to readers.
    try:
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent_fd)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as err:
        raise _local_version_os_error(err, "snapshot_metadata_write_failed", "Unable to write snapshot metadata.") from err


def _tree_hash(files: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for row in sorted(files, key=lambda item: item["path"]):
        digest.update(str(row["path"]).encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(row["size"]).encode("ascii"))
        digest.update(b"\0")
        digest.update(str(row["sha256"]).encode("ascii"))
        digest.update(b"\0")
    return digest.hexdigest()


def _snapshot_id(version: str, created_at: datetime, content_hash: str) -> str:
    return f"{_safe_id_part(version)}_{created_at.strftime('%Y-%m-%dT%H%M%SZ')}_{content_hash[:7]}"


def _safe_id_part(value: str) -> str:
    text = _SNAPSHOT_ID_SAFE_RE.sub("_", str(value or "").strip())
    return text.strip("._-")[:80] or "unknown"


def _utc_now(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _format_created_at(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _bounded_retain_count(value: int) -> int:
    try:
        count = int(value)
    except (TypeError, ValueError):
        count = DEFAULT_RETAIN_COUNT
    return max(MIN_RETAIN_COUNT, min(MAX_RETAIN_COUNT, count))


def _bounded_max_total_bytes(value: int) -> int:
    try:
        size = int(value)
    except (TypeError, ValueError):
        size = DEFAULT_MAX_TOTAL_BYTES
    return max(1, min(HARD_MAX_TOTAL_BYTES, size))


def _local_version_os_error(err: OSError, default_category: str, message: str) -> LocalVersionError:
    if getattr(err, "errno", None) == errno.ENOSPC:
        category = "filesystem_no_space"
    elif getattr(err, "errno", None) in {errno.EACCES, errno.EPERM, errno.EROFS}:
        category = "filesystem_permission"
    elif isinstance(err, (FileExistsError, NotADirectoryError)):
        category = "snapshot_root_unwritable" if default_category == "snapshot_root_unwritable" else default_category
    else:
        category = default_category
    return LocalVersionError(category, message, details={"errno": getattr(err, "errno", None)})
