"""Direct tests for local HI-only snapshot tooling."""

from __future__ import annotations

import asyncio
import errno
import importlib.util
import json
import os
import pathlib
import shutil
import sys
import tempfile
import types
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch


ROOT = pathlib.Path(__file__).resolve().parents[1]
INTEGRATION_ROOT = ROOT / "custom_components" / "humidity_intelligence"
PKG = "hi_local_versions_testpkg"
FIXED_NOW = datetime(2026, 5, 22, 13, 4, 55, tzinfo=timezone.utc)


def _install_package_scaffold() -> None:
    pkg = types.ModuleType(PKG)
    pkg.__path__ = [str(ROOT)]
    sys.modules[PKG] = pkg

    helpers = types.ModuleType(f"{PKG}.helpers")
    helpers.__path__ = [str(INTEGRATION_ROOT / "helpers")]
    sys.modules[f"{PKG}.helpers"] = helpers


def _load_module(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_local_versions_module():
    _install_package_scaffold()
    _load_module(f"{PKG}.const", INTEGRATION_ROOT / "const.py")
    return _load_module(f"{PKG}.helpers.local_versions", INTEGRATION_ROOT / "helpers" / "local_versions.py")


def _write(path: pathlib.Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def _write_manifest(folder: pathlib.Path, *, domain: str = "humidity_intelligence", version: str | None = "2.0.5") -> None:
    payload = {"domain": domain, "name": "Humidity Intelligence"}
    if version is not None:
        payload["version"] = version
    _write(folder / "manifest.json", json.dumps(payload, sort_keys=True))


def _create_active_tree(config_root: pathlib.Path, *, version: str = "2.0.5") -> pathlib.Path:
    active = config_root / "custom_components" / "humidity_intelligence"
    _write_manifest(active, version=version)
    _write(active / "__init__.py", "# active package\n")
    _write(active / "services.py", "SERVICE = 'fixture'\n")
    _write(active / "__pycache__" / "ignored.pyc", "compiled")
    _write(active / ".DS_Store", "ignored")
    return active


def _config_path(root: pathlib.Path):
    def path(*parts: str) -> str:
        return str(root.joinpath(*parts))

    return path


def _create_snapshot(module, config_root: pathlib.Path, **kwargs):
    return module.create_local_backup_sync(
        _config_path(config_root),
        now=kwargs.pop("now", FIXED_NOW),
        nonce=kwargs.pop("nonce", "nonce"),
        home_assistant_version=kwargs.pop("home_assistant_version", "2026.5.2"),
        **kwargs,
    )


def _snapshot_root(config_root: pathlib.Path) -> pathlib.Path:
    return config_root / "humidity_intelligence_local_snapshots"


def _snapshot_dirs(config_root: pathlib.Path) -> list[pathlib.Path]:
    root = _snapshot_root(config_root) / "snapshots"
    if not root.exists():
        return []
    return sorted(path for path in root.iterdir() if path.is_dir())


def _snapshot_meta(path: pathlib.Path) -> dict:
    return json.loads((path / "snapshot.json").read_text(encoding="utf-8"))


def _assert_error_category(err: Exception, category: str) -> None:
    assert getattr(err, "category", None) == category


def test_create_snapshot_writes_metadata_files_and_no_host_paths():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        config_root = pathlib.Path(tmp)
        _create_active_tree(config_root)

        result = _create_snapshot(module, config_root)

        assert result["success"] is True
        assert result["manifest_version"] == "2.0.5"
        assert result["snapshot_id"].startswith("2.0.5_2026-05-22T130455Z_")
        assert result["file_count"] == 3
        assert result["total_bytes"] > 0
        assert result["retained_count"] == 1
        assert result["deleted_snapshots"] == []

        snapshot_dir = _snapshot_dirs(config_root)[0]
        assert snapshot_dir.name == result["snapshot_id"]
        assert (snapshot_dir / "humidity_intelligence" / "manifest.json").exists()
        assert not (snapshot_dir / "humidity_intelligence" / "__pycache__").exists()
        assert not (snapshot_dir / "humidity_intelligence" / ".DS_Store").exists()
        assert not list((_snapshot_root(config_root) / "tmp").glob("*.partial"))

        metadata = _snapshot_meta(snapshot_dir)
        assert metadata["schema"] == 1
        assert metadata["domain"] == "humidity_intelligence"
        assert metadata["source"] == "/config/custom_components/humidity_intelligence"
        assert metadata["manifest_domain"] == "humidity_intelligence"
        assert metadata["manifest_version"] == "2.0.5"
        assert metadata["home_assistant_version"] == "2026.5.2"
        assert metadata["created_by"] == "humidity_intelligence.create_local_backup"
        assert metadata["running_code_unchanged_until_restart"] is True
        assert metadata["content_hash"].startswith("sha256:")

        files = json.loads((snapshot_dir / "files.json").read_text(encoding="utf-8"))
        rendered = json.dumps({"metadata": metadata, "files": files}, sort_keys=True)
        assert str(config_root) not in rendered
        assert "__pycache__" not in rendered
        assert ".DS_Store" not in rendered


def test_create_rejects_missing_active_folder():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        try:
            _create_snapshot(module, pathlib.Path(tmp))
        except module.LocalVersionError as err:
            _assert_error_category(err, "active_folder_missing")
        else:
            raise AssertionError("Missing active folder should fail")


def test_create_rejects_missing_corrupt_wrong_domain_and_versionless_manifest():
    module = _load_local_versions_module()
    cases = [
        ("manifest_missing", lambda active: None),
        ("manifest_corrupt", lambda active: _write(active / "manifest.json", "{not-json")),
        ("manifest_domain_mismatch", lambda active: _write_manifest(active, domain="other_domain")),
        ("manifest_version_missing", lambda active: _write_manifest(active, version=None)),
    ]

    for category, setup in cases:
        with tempfile.TemporaryDirectory() as tmp:
            config_root = pathlib.Path(tmp)
            active = config_root / "custom_components" / "humidity_intelligence"
            active.mkdir(parents=True)
            setup(active)
            try:
                _create_snapshot(module, config_root)
            except module.LocalVersionError as err:
                _assert_error_category(err, category)
            else:
                raise AssertionError(f"{category} should fail")


def test_create_reports_unwritable_root_and_enospc_without_leaving_partial(monkeypatch=None):
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        config_root = pathlib.Path(tmp)
        _create_active_tree(config_root)
        (_snapshot_root(config_root)).write_text("not a directory", encoding="utf-8")

        try:
            _create_snapshot(module, config_root)
        except module.LocalVersionError as err:
            _assert_error_category(err, "snapshot_root_unwritable")
        else:
            raise AssertionError("Snapshot root path conflict should fail")

    with tempfile.TemporaryDirectory() as tmp:
        config_root = pathlib.Path(tmp)
        _create_active_tree(config_root)
        original_copy = module.shutil.copyfileobj

        def raise_enospc(src, dst):
            raise OSError(errno.ENOSPC, "No space left on device")

        module.shutil.copyfileobj = raise_enospc
        try:
            try:
                _create_snapshot(module, config_root)
            except module.LocalVersionError as err:
                _assert_error_category(err, "filesystem_no_space")
            else:
                raise AssertionError("ENOSPC should fail")
        finally:
            module.shutil.copyfileobj = original_copy

        tmp_root = _snapshot_root(config_root) / "tmp"
        assert not list(tmp_root.glob("*.partial"))


def test_read_only_filesystem_error_category_is_stable():
    module = _load_local_versions_module()

    err = module._local_version_os_error(
        OSError(errno.EROFS, "Read-only file system"),
        "snapshot_root_unwritable",
        "Local HI-only snapshot root is not writable.",
    )

    assert err.category == "filesystem_permission"


def test_create_preserves_existing_entries_at_the_former_probe_name():
    module = _load_local_versions_module()
    for linked in (False, True):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _create_active_tree(root)
            store = _snapshot_root(root)
            store.mkdir()
            entry = store / ".hi_snapshot_write_test"
            if linked:
                entry.symlink_to("absent")
            else:
                entry.write_bytes(b"preserve this entry")
            identity = entry.lstat()

            assert _create_snapshot(module, root)["success"]
            assert os.path.samestat(identity, entry.lstat())
            if linked:
                assert os.readlink(entry) == "absent"
                assert not (store / "absent").exists()
            else:
                assert entry.read_bytes() == b"preserve this entry"


def test_staging_write_failure_is_reported_without_cleanup():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        _create_active_tree(root)
        mkdir = os.mkdir

        def deny_staging(path, *args, **kwargs):
            if pathlib.Path(path).name.endswith(".partial"):
                raise PermissionError(errno.EACCES, "Staging unavailable")
            return mkdir(path, *args, **kwargs)

        with patch.object(os, "mkdir", deny_staging):
            try:
                _create_snapshot(module, root)
            except module.LocalVersionError as err:
                _assert_error_category(err, "filesystem_permission")
            else:
                raise AssertionError("Staging failure should be reported")
        assert not _snapshot_dirs(root)
        assert not list((_snapshot_root(root) / "tmp").iterdir())


def test_stale_partial_cleanup_is_scoped_to_snapshot_tmp_root():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        config_root = pathlib.Path(tmp)
        _create_active_tree(config_root)
        saved = _create_snapshot(module, config_root, now=FIXED_NOW.replace(second=1))
        saved_dir = _snapshot_dirs(config_root)[0]
        metadata = (saved_dir / "snapshot.json").read_bytes()
        tmp_root = _snapshot_root(config_root) / "tmp"
        stale = tmp_root / "old.partial"
        fresh = tmp_root / "fresh.partial"
        outside = config_root / "custom_components" / "humidity_intelligence.partial"
        stale.mkdir(parents=True)
        fresh.mkdir(parents=True)
        outside.mkdir(parents=True)
        old_time = FIXED_NOW.timestamp() - (module.STALE_PARTIAL_SECONDS + 60)
        fresh_time = FIXED_NOW.timestamp()
        for path, stamp in ((stale, old_time), (fresh, fresh_time), (outside, old_time)):
            pathlib.Path(path / "marker").write_text("x", encoding="utf-8")
            shutil.os.utime(path, (stamp, stamp))

        result = _create_snapshot(module, config_root)

        assert result["partial_snapshots_cleaned"] == ["old.partial"]
        assert not stale.exists()
        assert fresh.exists()
        assert outside.exists()
        assert saved["snapshot_id"] in result["retained_snapshots"]
        assert (saved_dir / "snapshot.json").read_bytes() == metadata


def test_cleanup_never_reads_through_a_link_to_classify_a_partial():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        _create_active_tree(root)
        tmp_root = _snapshot_root(root) / "tmp"
        tmp_root.mkdir(parents=True)
        alias = tmp_root / "alias.partial"
        alias.symlink_to("absent", target_is_directory=True)
        (tmp_root / "notes.partial").write_text("keep")
        stat_entry = os.stat

        def check_stat(path, *args, **kwargs):
            if isinstance(path, (str, pathlib.Path)) and pathlib.Path(path).name == alias.name:
                assert kwargs.get("follow_symlinks") is False, "Inspect the entry itself"
            return stat_entry(path, *args, **kwargs)

        with patch.object(os, "stat", check_stat):
            result = _create_snapshot(module, root)
        assert result["partial_snapshots_cleaned"] == []
        assert alias.is_symlink()
        assert (tmp_root / "notes.partial").read_text() == "keep"


def test_cleanup_preserves_a_replacement_directory():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        parent = pathlib.Path(tmp)
        original = parent / "old.partial"
        original.mkdir()
        expected = original.stat()
        original.rename(parent / "moved")
        original.mkdir()
        (original / "marker").write_bytes(b"new")
        parent_fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            assert not module._remove_snapshot_child(parent_fd, original.name, expected, parent_fd)
        finally:
            os.close(parent_fd)
        assert (original / "marker").read_bytes() == b"new"


def test_storage_directory_alias_is_rejected_before_staging():
    module = _load_local_versions_module()
    for component in ("root", "tmp", "snapshots"):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _create_active_tree(root)
            store = _snapshot_root(root)
            if component == "root":
                alias, other = store, root / "other"
            else:
                store.mkdir()
                alias, other = store / component, store / "other"
            other.mkdir()
            alias.symlink_to(other, target_is_directory=True)
            try:
                _create_snapshot(module, root)
            except module.LocalVersionError as err:
                _assert_error_category(err, "snapshot_root_unwritable")
            else:
                raise AssertionError("Local backup storage requires distinct, real directories")
            assert list(other.iterdir()) == []
            assert alias.is_symlink()


def test_failed_copy_only_cleans_its_own_staging_directory():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        _create_active_tree(root)
        staging = _snapshot_root(root) / "tmp"

        def interrupted_copy(source, destination_fd, expected):
            partial, = staging.glob("*.partial")
            partial.rename(staging / "moved")
            partial.mkdir()
            (partial / "marker").write_bytes(b"new")
            raise module.LocalVersionError("snapshot_copy_failed", "Interrupted copy")

        with patch.object(module, "_copy_snapshot_files", interrupted_copy):
            try:
                _create_snapshot(module, root)
            except module.LocalVersionError as err:
                _assert_error_category(err, "snapshot_copy_failed")
            else:
                raise AssertionError("Failed copy should be reported")
        replacement, = staging.glob("*.partial")
        assert (replacement / "marker").read_bytes() == b"new"
        assert not _snapshot_dirs(root)


def test_copy_and_validation_stay_with_reserved_directory_if_tmp_is_renamed():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        active = _create_active_tree(root)
        source = active / "nested" / "package.py"
        _write(source, "value = 1\n")
        source.chmod(0o640)
        os.utime(source, (FIXED_NOW.timestamp(), FIXED_NOW.timestamp()))
        store = _snapshot_root(root)
        old_tmp, new_tmp = store / "moved", store / "tmp"
        copy_files = module._copy_snapshot_files

        def move_tmp_then_copy(source, package_fd, expected):
            new_tmp.rename(old_tmp)
            new_tmp.mkdir()
            copy_files(source, package_fd, expected)

        with patch.object(module, "_copy_snapshot_files", move_tmp_then_copy):
            created = _create_snapshot(module, root)
        listed = module.list_saved_versions_sync(_config_path(root))
        assert listed["invalid_snapshots"] == []
        assert listed["latest_snapshot"]["content_hash"] == created["content_hash"]
        copied = store / "snapshots" / created["snapshot_id"] / module.DOMAIN / "nested" / "package.py"
        assert copied.read_bytes() == source.read_bytes()
        assert copied.stat().st_mode == source.stat().st_mode
        assert copied.stat().st_mtime_ns == source.stat().st_mtime_ns
        assert list(new_tmp.iterdir()) == list(old_tmp.iterdir()) == []


def test_duplicate_snapshot_id_is_rejected():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        config_root = pathlib.Path(tmp)
        _create_active_tree(config_root)
        first = _create_snapshot(module, config_root)

        try:
            _create_snapshot(module, config_root)
        except module.LocalVersionError as err:
            _assert_error_category(err, "duplicate_snapshot_id")
        else:
            raise AssertionError("Duplicate snapshot ID should fail")

        assert [path.name for path in _snapshot_dirs(config_root)] == [first["snapshot_id"]]


def test_bad_copied_hash_is_rejected_and_partial_is_removed():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        config_root = pathlib.Path(tmp)
        _create_active_tree(config_root)
        original_copy = module.shutil.copyfileobj

        def corrupt_copy(src, dst):
            result = original_copy(src, dst)
            if pathlib.Path(src.name).name == "services.py":
                dst.write(b"corrupted after copy\n")
            return result

        module.shutil.copyfileobj = corrupt_copy
        try:
            try:
                _create_snapshot(module, config_root)
            except module.LocalVersionError as err:
                _assert_error_category(err, "copied_hash_mismatch")
            else:
                raise AssertionError("Copied hash mismatch should fail")
        finally:
            module.shutil.copyfileobj = original_copy

        assert not _snapshot_dirs(config_root)
        assert not list((_snapshot_root(config_root) / "tmp").glob("*.partial"))


def test_active_tree_change_during_copy_is_rejected():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        config_root = pathlib.Path(tmp)
        _create_active_tree(config_root)
        original_copy = module.shutil.copyfileobj

        def change_source_then_copy(src, dst):
            if pathlib.Path(src.name).name == "services.py":
                pathlib.Path(src.name).write_text("changed during copy\n", encoding="utf-8")
            return original_copy(src, dst)

        module.shutil.copyfileobj = change_source_then_copy
        try:
            try:
                _create_snapshot(module, config_root)
            except module.LocalVersionError as err:
                _assert_error_category(err, "copied_hash_mismatch")
            else:
                raise AssertionError("Active source change should fail copied hash verification")
        finally:
            module.shutil.copyfileobj = original_copy

        assert not _snapshot_dirs(config_root)


def test_retention_deletes_oldest_unpinned_snapshots_and_preserves_latest():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        config_root = pathlib.Path(tmp)
        active = _create_active_tree(config_root)

        ids = []
        for idx, second in enumerate((1, 2, 3), start=1):
            _write(active / "payload.txt", "x" * idx)
            result = _create_snapshot(
                module,
                config_root,
                now=datetime(2026, 5, 22, 13, 4, second, tzinfo=timezone.utc),
                nonce=f"nonce{idx}",
                retain_count=2,
            )
            ids.append(result["snapshot_id"])

        assert [path.name for path in _snapshot_dirs(config_root)] == ids[-2:]

    with tempfile.TemporaryDirectory() as tmp:
        config_root = pathlib.Path(tmp)
        active = _create_active_tree(config_root)

        for idx, second in enumerate((1, 2), start=1):
            _write(active / "payload.txt", "x" * (1024 * idx))
            result = _create_snapshot(
                module,
                config_root,
                now=datetime(2026, 5, 22, 13, 5, second, tzinfo=timezone.utc),
                nonce=f"byte{idx}",
                retain_count=5,
                max_total_bytes=1500,
            )

        assert [path.name for path in _snapshot_dirs(config_root)] == [result["snapshot_id"]]


def test_list_saved_versions_reports_valid_invalid_latest_and_size():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        config_root = pathlib.Path(tmp)
        active = _create_active_tree(config_root)
        first = _create_snapshot(
            module,
            config_root,
            now=datetime(2026, 5, 22, 13, 1, 1, tzinfo=timezone.utc),
            nonce="one",
        )
        _write(active / "payload.txt", "new")
        second = _create_snapshot(
            module,
            config_root,
            now=datetime(2026, 5, 22, 13, 2, 1, tzinfo=timezone.utc),
            nonce="two",
        )
        invalid = _snapshot_root(config_root) / "snapshots" / "invalid_snapshot"
        invalid.mkdir(parents=True)

        result = module.list_saved_versions_sync(_config_path(config_root))

        assert result["success"] is True
        assert [item["snapshot_id"] for item in result["valid_snapshots"]] == [
            first["snapshot_id"],
            second["snapshot_id"],
        ]
        assert result["latest_snapshot"]["snapshot_id"] == second["snapshot_id"]
        assert result["retained_count"] == 2
        assert result["total_size"] > 0
        assert result["invalid_snapshots"][0]["snapshot_id"] == "invalid_snapshot"
        assert result["invalid_snapshots"][0]["error_category"] == "snapshot_metadata_missing"


def test_listing_keeps_healthy_backups_when_other_entries_cannot_open():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        _create_active_tree(root)
        created = _create_snapshot(module, root)
        saved = _snapshot_root(root) / "snapshots"
        for name in ("gone", "unreadable"):
            (saved / name).mkdir()
        open_directory = module._directory

        def simulate_open(name, *args, **kwargs):
            if name == "gone" and args:
                raise FileNotFoundError(errno.ENOENT, "Already removed")
            if name == "unreadable" and args:
                raise PermissionError(errno.EACCES, "Permission denied")
            return open_directory(name, *args, **kwargs)

        with patch.object(module, "_directory", simulate_open):
            result = module.list_saved_versions_sync(_config_path(root))
        assert result["latest_snapshot"]["snapshot_id"] == created["snapshot_id"]
        assert [(row["snapshot_id"], row["error_category"]) for row in result["invalid_snapshots"]] == [
            ("unreadable", "filesystem_permission")
        ]


def test_listing_opens_real_storage_without_creating_missing_directories():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        store = _snapshot_root(root)
        for storage_exists in (False, True):
            if storage_exists:
                store.mkdir()
            listed = module.list_saved_versions_sync(_config_path(root))
            assert listed["valid_snapshots"] == []
            assert listed["snapshot_root_exists"] == storage_exists
            assert store.exists() == storage_exists
            assert not (store / module.SNAPSHOTS_DIR).exists()

    for linked_component in (module.SNAPSHOT_ROOT_DIR, module.SNAPSHOTS_DIR):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _create_active_tree(root)
            _create_snapshot(module, root)
            store = _snapshot_root(root)
            source = store if linked_component == module.SNAPSHOT_ROOT_DIR else store / module.SNAPSHOTS_DIR
            real = root / "saved"
            source.rename(real)
            source.symlink_to(real, target_is_directory=True)
            try:
                module.list_saved_versions_sync(_config_path(root))
            except module.LocalVersionError as err:
                _assert_error_category(err, "snapshot_root_invalid")
            else:
                raise AssertionError("A linked storage component was accepted by listing")


def test_create_and_list_allow_search_only_access_to_the_config_directory():
    if not (hasattr(os, "O_PATH") or hasattr(os, "O_SEARCH")):
        return  # This platform's standard library provides no search-only descriptor.
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp) / "config"
        _create_active_tree(root)
        root.chmod(0o300)
        try:
            result = _create_snapshot(module, root)
            listed = module.list_saved_versions_sync(_config_path(root))
            assert listed["latest_snapshot"]["snapshot_id"] == result["snapshot_id"]
        finally:
            root.chmod(0o700)


def test_ordinary_decoder_errors_are_categorized_per_backup():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        active = _create_active_tree(root)
        first = _create_snapshot(module, root, now=FIXED_NOW.replace(second=1))
        second = _create_snapshot(module, root, now=FIXED_NOW.replace(second=2))
        saved = _snapshot_root(root) / module.SNAPSHOTS_DIR
        marker = "unsupported_numeric_value"
        (saved / first["snapshot_id"] / "snapshot.json").write_text(marker)
        (saved / second["snapshot_id"] / module.DOMAIN / "manifest.json").write_text(marker)

        def decode(handle):
            content = handle.read()
            if content == marker:
                raise ValueError("Numeric value outside decoder limits")
            return json.loads(content)

        with patch.object(json, "load", decode):
            result = _create_snapshot(module, root, retain_count=1)
            listed = module.list_saved_versions_sync(_config_path(root))
            (active / "manifest.json").write_text(marker)
            try:
                _create_snapshot(module, root)
            except module.LocalVersionError as err:
                _assert_error_category(err, "manifest_corrupt")
            else:
                raise AssertionError("An active manifest decoder failure was not reported")
        expected = {first["snapshot_id"]: "snapshot_metadata_corrupt", second["snapshot_id"]: "manifest_corrupt"}
        for issues in (result["retention_warnings"], listed["invalid_snapshots"]):
            assert {item["snapshot_id"]: item["error_category"] for item in issues} == expected
        assert listed["latest_snapshot"]["snapshot_id"] == result["snapshot_id"]
        assert result["deleted_snapshots"] == []


def test_manifest_traversal_failure_before_first_entry_has_a_service_category():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        _create_active_tree(root)
        with patch.object(os, "fwalk", side_effect=FileNotFoundError(errno.ENOENT, "Source no longer present")):
            try:
                _create_snapshot(module, root)
            except module.LocalVersionError as err:
                _assert_error_category(err, "active_folder_missing")
            else:
                raise AssertionError("Snapshot creation must report a missing inventory root")
        assert not _snapshot_root(root).exists()


def test_retention_warns_about_unreadable_backup_and_prunes_only_verified_candidates():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        _create_active_tree(root)
        older = _create_snapshot(module, root, now=FIXED_NOW.replace(second=1))
        readable = _create_snapshot(module, root, now=FIXED_NOW.replace(second=2))
        saved = _snapshot_root(root) / module.SNAPSHOTS_DIR
        inaccessible = saved / older["snapshot_id"]
        metadata = (inaccessible / "snapshot.json").read_bytes()
        hass = _FakeHass(root)
        open_directory = module._directory

        def open_readable(name, *args, **kwargs):
            if name == inaccessible.name:
                raise PermissionError(errno.EACCES, "Fixture permission denied")
            return open_directory(name, *args, **kwargs)

        with patch.object(module, "_directory", open_readable):
            result = asyncio.run(module.async_create_local_backup(hass, retain_count=1, now=FIXED_NOW))
        assert result["success"] and result["snapshot_id"] in result["retained_snapshots"]
        assert (saved / result["snapshot_id"] / "snapshot.json").is_file()
        assert result["retained_count"] == 1
        assert result["deleted_snapshots"] == [readable["snapshot_id"]]
        assert (inaccessible / "snapshot.json").read_bytes() == metadata
        assert [(w["snapshot_id"], w["error_category"]) for w in result["retention_warnings"]] == [
            (inaccessible.name, "filesystem_permission"),
        ]
        status = module.cached_local_version_status(hass)
        assert status["latest_snapshot_id"] == result["snapshot_id"]
        assert status["latest_create_status"] == "success"
        assert status["retention_warning_count"] == 1


def test_published_id_survives_unavailable_retention_inventory():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        _create_active_tree(root)
        older = _create_snapshot(module, root, now=FIXED_NOW.replace(second=1))
        with patch.object(module, "_inspect_snapshots", side_effect=PermissionError(errno.EACCES, "Unavailable")):
            result = _create_snapshot(module, root, retain_count=1)
        listed = module.list_saved_versions_sync(_config_path(root))
        assert [item["snapshot_id"] for item in listed["valid_snapshots"]] == [older["snapshot_id"], result["snapshot_id"]]
        assert result["success"]
        assert result["retained_snapshots"] == [] and result["retained_count"] == 0
        assert result["deleted_snapshots"] == []
        warning, = result["retention_warnings"]
        assert warning["error_category"] == "filesystem_permission"


def test_unconfirmed_publication_defers_pruning_and_reports_only_confirmed_older_backups():
    module = _load_local_versions_module()
    for observation in ("missing", "different_directory"):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _create_active_tree(root)
            older_ids = [_create_snapshot(module, root, now=FIXED_NOW.replace(second=i))["snapshot_id"] for i in (1, 2)]
            inspect = module._inspect_snapshots

            def inventory(snapshots_fd):
                checked, invalid = inspect(snapshots_fd)
                previous = [(item, identity) for item, identity in checked if item["snapshot_id"] in older_ids]
                if observation == "different_directory":
                    published, = [item for item, _identity in checked if item["snapshot_id"] not in older_ids]
                    previous.append((published, root.stat()))
                return previous, invalid

            with patch.object(module, "_inspect_snapshots", inventory):
                result = _create_snapshot(module, root, retain_count=1, max_total_bytes=1)
            assert result["success"]
            assert result["retained_snapshots"] == older_ids and result["retained_count"] == 2
            assert result["deleted_snapshots"] == []
            warning, = result["retention_warnings"]
            assert (warning["snapshot_id"], warning["error_category"]) == (result["snapshot_id"], "published_snapshot_unconfirmed")
            assert [path.name for path in _snapshot_dirs(root)] == [*older_ids, result["snapshot_id"]]


def test_retention_rechecks_publication_before_each_removal_and_before_reporting():
    module = _load_local_versions_module()
    for after_scan, target_count, expected_deletions in (
        (True, 1, 0),   # The backup moves after inventory, before any pruning.
        (False, 1, 1),  # It moves between two planned deletions.
        (False, 2, 1),  # It moves after the only planned deletion.
        (True, 3, 0),   # The final report must recheck even with no pruning.
    ):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            _create_active_tree(root)
            older = [_create_snapshot(module, root, now=FIXED_NOW.replace(second=i))["snapshot_id"] for i in (1, 2)]
            saved = _snapshot_root(root) / module.SNAPSHOTS_DIR
            moved = root / "moved-backup"
            inspect, remove = module._inspect_snapshots, module._remove_retained_snapshot

            def move_published():
                new_path, = [path for path in saved.iterdir() if path.name not in older]
                new_path.rename(moved)

            def complete_scan(fd):
                checked, warnings = inspect(fd)
                if after_scan:
                    move_published()
                return checked, warnings

            def remove_then_move(*args):
                remove(*args)
                if not moved.exists():
                    move_published()

            with patch.object(module, "_inspect_snapshots", complete_scan), patch.object(module, "_remove_retained_snapshot", remove_then_move):
                result = _create_snapshot(module, root, retain_count=target_count)
            assert result["success"] and _snapshot_meta(moved)["snapshot_id"] == result["snapshot_id"]
            assert result["deleted_snapshots"] == older[:expected_deletions]
            assert result["retained_snapshots"] == older[expected_deletions:]
            assert result["retained_count"] == len(older) - expected_deletions
            warning, = result["retention_warnings"]
            assert warning["error_category"] == "published_snapshot_unconfirmed"
            assert [path.name for path in _snapshot_dirs(root)] == result["retained_snapshots"]


def test_cleanup_releases_public_name_before_removing_the_selected_directory():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        _create_active_tree(root)
        first = _create_snapshot(module, root, now=FIXED_NOW.replace(second=1))
        retired = _snapshot_root(root) / module.SNAPSHOTS_DIR / first["snapshot_id"]
        identity = retired.stat()
        remove_tree = shutil.rmtree

        def record_removal(claim, *, dir_fd):
            # A new writer can now reuse the public name independently.
            assert not retired.exists()
            assert os.path.samestat(os.stat(claim, dir_fd=dir_fd), identity)
            retired.mkdir()
            remove_tree(claim, dir_fd=dir_fd)

        with patch.object(shutil, "rmtree", wraps=remove_tree, side_effect=record_removal):
            result = _create_snapshot(module, root, retain_count=1)
        assert result["deleted_snapshots"] == [first["snapshot_id"]]
        assert not result["retention_warnings"]
        assert retired.is_dir() and not os.path.samestat(retired.stat(), identity)


def test_retention_cleanup_failure_returns_published_id_and_preserved_copy_location():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        _create_active_tree(root)
        first = _create_snapshot(module, root, now=FIXED_NOW.replace(second=1))
        failure = OSError(errno.EIO, "Temporary cleanup failure")
        with patch.object(shutil, "rmtree", wraps=shutil.rmtree, side_effect=failure):
            result = _create_snapshot(module, root, retain_count=1)
        assert result["success"]
        assert result["retained_snapshots"] == [result["snapshot_id"]]
        assert result["deleted_snapshots"] == []
        warning, = result["retention_warnings"]
        assert warning["snapshot_id"] == first["snapshot_id"]
        assert warning["error_category"] == "snapshot_delete_failed"
        store = _snapshot_root(root)
        preserved, = (store / module._CLEANUP_DIR).iterdir()
        assert preserved.relative_to(store).as_posix() in warning["message"]
        assert _snapshot_meta(preserved)["snapshot_id"] == first["snapshot_id"]
        recovery = preserved.relative_to(store).as_posix()
        marker = preserved / "recovery-note"
        marker.write_text("Kept for inspection", encoding="utf-8")
        hass = _FakeHass(root)
        listed = asyncio.run(module.async_list_saved_versions(hass))
        assert listed["latest_snapshot"]["snapshot_id"] == result["snapshot_id"]
        assert listed["invalid_snapshots"] == []
        assert module.cached_local_version_status(hass)["retention_warning_count"] == 1
        following = _create_snapshot(module, root, now=FIXED_NOW.replace(second=58), retain_count=1)
        for operation in (listed, following):
            pending, = operation["retention_warnings"]
            assert pending["error_category"] == "snapshot_cleanup_pending"
            assert pending["recovery_path"] == recovery
            assert recovery in pending["message"]
        assert following["retained_snapshots"] == [following["snapshot_id"]]
        assert following["deleted_snapshots"] == [result["snapshot_id"]]
        assert marker.read_text(encoding="utf-8") == "Kept for inspection"



class _FakeConfig:
    def __init__(self, root: pathlib.Path):
        self._root = root

    def path(self, *parts):
        return str(self._root.joinpath(*parts))


class _FakeHass:
    def __init__(self, root: pathlib.Path):
        self.config = _FakeConfig(root)
        self.data = {}
        self.executor_calls = 0

    async def async_add_executor_job(self, func, *args):
        self.executor_calls += 1
        await asyncio.sleep(0)
        return func(*args)


def test_async_helpers_use_executor_and_global_lock_for_rapid_calls():
    module = _load_local_versions_module()
    with tempfile.TemporaryDirectory() as tmp:
        config_root = pathlib.Path(tmp)
        _create_active_tree(config_root)
        hass = _FakeHass(config_root)

        async def run_two():
            results = await asyncio.gather(
                module.async_create_local_backup(hass, now=FIXED_NOW, nonce="same"),
                module.async_create_local_backup(hass, now=FIXED_NOW, nonce="same"),
                return_exceptions=True,
            )
            listed = await module.async_list_saved_versions(hass)
            return results, listed

        results, listed = asyncio.run(run_two())
        successes = [item for item in results if isinstance(item, dict) and item.get("success")]
        failures = [item for item in results if isinstance(item, module.LocalVersionError)]

        assert len(successes) == 1
        assert len(failures) == 1
        assert failures[0].category == "duplicate_snapshot_id"
        assert hass.executor_calls >= 3
        assert module.LOCAL_VERSION_LOCK_KEY in hass.data["humidity_intelligence"]
        assert listed["retained_count"] == 1


def test_helper_is_runtime_isolated_and_services_are_documented():
    module = _load_local_versions_module()
    helper_source = (INTEGRATION_ROOT / "helpers" / "local_versions.py").read_text(encoding="utf-8")
    services_source = (INTEGRATION_ROOT / "services.py").read_text(encoding="utf-8")
    services_yaml = (INTEGRATION_ROOT / "services.yaml").read_text(encoding="utf-8")

    assert "automations.engine" not in helper_source
    assert "async_request_evaluate" not in helper_source
    assert "ui.register" not in helper_source
    assert "create_local_backup_sync" in helper_source
    assert "list_saved_versions_sync" in helper_source

    assert 'SERVICE_CREATE_LOCAL_BACKUP = "create_local_backup"' in services_source
    assert 'SERVICE_LIST_SAVED_VERSIONS = "list_saved_versions"' in services_source
    assert "async_create_local_backup" in services_source
    assert "async_list_saved_versions" in services_source
    assert "SERVICE_CREATE_LOCAL_BACKUP" in services_source.split("async_unregister_services", 1)[1]
    assert "SERVICE_LIST_SAVED_VERSIONS" in services_source.split("async_unregister_services", 1)[1]

    assert "create_local_backup:" in services_yaml
    assert "list_saved_versions:" in services_yaml
    assert "local HI-only snapshot" in services_yaml
    assert "not a Home Assistant backup" in services_yaml
    assert "does not change running code" in services_yaml


if __name__ == "__main__":
    tests = [
        (name, value)
        for name, value in sorted(globals().items())
        if name.startswith("test_") and callable(value)
    ]
    for name, test in tests:
        test()
    print(f"{len(tests)} local version sanity checks passed.")
