"""Regression coverage for the deterministic external-controller package."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
import unittest.mock


ROOT = pathlib.Path(__file__).resolve().parents[1]
BUILDER_PATH = ROOT / "scripts" / "build_controller_package.py"
WORKFLOW_PATH = ROOT / ".github" / "workflows" / "controller-package.yml"
UPLOAD_ARTIFACT_V7_SHA = "cf430e030ddbb5b0abf93d22962f4752f3646cd9"
ATTEST_V4_2_2_SHA = "1e69f48acb82d1966a394da916b4c1698aa569d6"


def _load_builder():
    spec = importlib.util.spec_from_file_location("build_controller_package", BUILDER_PATH)
    if spec is None or spec.loader is None:
        raise AssertionError("controller package builder could not be imported")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


BUILDER = _load_builder()


def _git(*arguments: str, text: bool = True):
    return subprocess.check_output(["git", *arguments], cwd=ROOT, text=text)


class ControllerPackageTests(unittest.TestCase):
    def test_explicit_package_version_contracts(self) -> None:
        for version in ("2.0.12", "2.0.12-rc.1"):
            self.assertEqual("hi-package-public-v20-conventional-1", BUILDER._contract_for_version(version))
        for version in ("2.1.0-beta.1", "2.1.0-rc.1", "2.1.0", "2.1.1-beta.1", "2.1.1-beta.2", "2.1.1-beta.3", "2.1.1-beta.4", "2.1.1-rc.1", "2.1.1"):
            self.assertEqual("hi-package-public-v21-conventional-1", BUILDER._contract_for_version(version))
        for version in ("2.1.2-beta.1", "2.1.2-rc.1", "2.1.2", "2.1.3-beta.1", "2.1.3-rc.1", "2.1.3"):
            self.assertEqual("hi-package-public-v21-conventional-1", BUILDER._contract_for_version(version))
        for version in ("2.2.0-beta.1", "2.2.0-beta.2", "2.2.0-beta.3", "2.2.0-beta.4", "2.2.0-beta.5", "2.2.0-beta.6", "2.2.0-rc.1", "2.2.0"):
            self.assertEqual("hi-package-public-v22-conventional-1", BUILDER._contract_for_version(version))
        self.assertEqual("hi-package-public-v23-conventional-1", BUILDER._contract_for_version("2.3.0-beta.1"))
        self.assertEqual("hi-package-public-v23-conventional-1", BUILDER._contract_for_version("2.3.0-beta.2"))
        self.assertEqual("hi-package-public-v23-conventional-1", BUILDER._contract_for_version("2.3.0-beta.3"))
        self.assertEqual("hi-package-public-v23-conventional-1", BUILDER._contract_for_version("2.3.0-beta.4"))
        self.assertEqual("hi-package-public-v23-conventional-1", BUILDER._contract_for_version("2.3.0-beta.5"))
        self.assertEqual("hi-package-public-v23-conventional-1", BUILDER._contract_for_version("2.3.0-beta.6"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.7"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.8"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.9"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-rc.2"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.1-beta.1"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.1-rc.1"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.1"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-rc.1"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.23"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.22"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.21"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.20"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.19"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.18"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.17"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.16"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.15"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.14"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.13"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.12"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.11"))
        self.assertEqual(BUILDER.V23_CONTRACT_ID, BUILDER._contract_for_version("2.3.0-beta.10"))
        for version in (
            "2.3.1+build", "2.3.01", "2.3.1-stable", "2.3.2",
            "2.3.1-beta.01", "2.3.1-beta.2", "2.3.1-beta.1+build",
            "2.3.1-rc.01", "2.3.1-rc.2", "2.3.1-rc.1+build",
            "2.3.0-beta.01", "2.3.0-beta.02", "2.3.0-beta.03", "2.3.0-beta.04", "2.3.0-beta.05", "2.3.0-beta.06", "2.3.0-beta.07", "2.3.0-beta.08", "2.3.0-beta.09", "2.3.0-beta.010", "2.3.0-beta.24", "2.3.0-beta.023", "2.3.0-beta.022", "2.3.0-beta.021", "2.3.0-beta.020", "2.3.0-beta.019", "2.3.0-beta.018", "2.3.0-beta.017", "2.3.0-beta.016", "2.3.0-beta.015", "2.3.0-beta.014", "2.3.0-beta.013", "2.3.0-beta.012", "2.3.0-beta.011", "2.3.0-rc.01", "2.3.0-rc.3", "2.3.0-rc.02", "2.3.0-rc.2+build", "2.3.0-rc.1+build", "2.3.0+build",
            "2.1.3-beta.01", "2.1.3-beta.1+build", "2.1.3-beta.2", "2.1.3-rc.2", "2.1.3-rc.01", "2.1.4",
            "2.2.0-beta.01", "2.2.0-beta.7", "2.2.0-rc.2", "2.2.0-rc.01", "2.2.1", "3.0.0", "2.1.0-beta.0", "2.1.0-alpha.1", "2.1.0-beta.01",
        ):
            with self.subTest(version=version), self.assertRaises(BUILDER.PackageBuildError):
                BUILDER._contract_for_version(version)

    def test_current_commit_build_is_deterministic_and_complete(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = pathlib.Path(temporary)
            first = base / "first"
            second = base / "second"
            first_summary = BUILDER.build_package(ROOT, "HEAD", first)
            second_summary = BUILDER.build_package(ROOT, "HEAD", second)

            self.assertEqual(first_summary, second_summary)
            self.assertEqual("public_patch_1", first_summary["source_profile"])
            release_line = first_summary["manifest_version"].partition("-")[0].rsplit(".", 1)[0]
            expected_contract = {
                "2.0": "hi-package-public-v20-conventional-1",
                "2.1": "hi-package-public-v21-conventional-1",
                "2.2": "hi-package-public-v22-conventional-1",
                "2.3": "hi-package-public-v23-conventional-1",
            }[release_line]
            self.assertEqual(expected_contract, first_summary["contract_id"])
            tracked_package = _git("ls-tree", "-r", "--name-only", "HEAD", BUILDER.SOURCE_PREFIX).splitlines()
            expected_count = len(tracked_package)
            self.assertEqual(expected_count, first_summary["file_count"])

            first_files = {
                path.relative_to(first).as_posix(): path.read_bytes()
                for path in first.rglob("*")
                if path.is_file()
            }
            second_files = {
                path.relative_to(second).as_posix(): path.read_bytes()
                for path in second.rglob("*")
                if path.is_file()
            }
            self.assertEqual(first_files, second_files)
            self.assertEqual(expected_count + 1, len(first_files))
            self.assertIn("humidity_intelligence/ui/badge_history.js", first_files)

            manifest = json.loads(first_files["artifact-manifest.json"])
            self.assertEqual(first_summary["package_hash"], manifest["package_hash"])
            self.assertEqual(first_summary["commit"], manifest["commit"])
            self.assertEqual(first_summary["tree_hash"], manifest["tree_hash"])
            self.assertEqual(expected_count, len(manifest["files"]))
            for source_path in tracked_package:
                relative = source_path.removeprefix("custom_components/")
                self.assertIn(relative, first_files)

            digest = hashlib.sha256()
            for item in sorted(manifest["files"], key=lambda value: value["relative_path"]):
                relative_path = item["relative_path"]
                content = first_files[f"humidity_intelligence/{relative_path}"]
                self.assertEqual(item["size"], len(content))
                self.assertEqual(item["sha256"], hashlib.sha256(content).hexdigest())
                self.assertFalse(item["executable"])
                self.assertEqual(
                    content,
                    _git(
                        "cat-file",
                        "blob",
                        item["blob_hash"],
                        text=False,
                    ),
                )
                digest.update(relative_path.encode("utf-8"))
                digest.update(b"\0")
                digest.update(item["sha256"].encode("ascii"))
                digest.update(b"\0")
                digest.update(str(item["size"]).encode("ascii"))
                digest.update(b"\0")
                digest.update(b"0\0")
            self.assertEqual(manifest["package_hash"], digest.hexdigest())

    def test_guidance_package_rejects_missing_files_and_wrong_version(self) -> None:
        source_prefix = BUILDER.SOURCE_PREFIX + "/"
        tree = BUILDER._parse_tree(ROOT, "HEAD")
        manifest_id = next(oid for _, _, oid, path in tree if path == source_prefix + "manifest.json")
        # Historical inventories must not inherit newer setup markers from HEAD.
        initializer_id = next(oid for _, _, oid, path in tree if path == source_prefix + "__init__.py")
        guidance_paths = BUILDER.V22_BETA2_GUIDANCE_FILES | {BUILDER.V22_REPORT_FILE} | BUILDER.V22_OPENING_FILES | {BUILDER.V22_COMBINED_FILE, BUILDER.V22_RESPONSE_FILE}
        answers = {"mcp.py", "helpers/answers.py", "helpers/output_binding.py",
                   "helpers/score_reading.py", "ui/stability_dialog.js"}
        help_files = {"helpers/dashboard_help.py", "helpers/dashboard_topics.py", "helpers/dashboard_live.py"}
        household = {"household.py", "household_publications.py", "helpers/household_answers.py",
                     "helpers/household_guidance.py"}
        beta3 = guidance_paths | answers | help_files | household
        assist = {"assist.py", "helpers/assist_agents.py"}
        stable23 = beta3 | assist | BUILDER.V23_ROOM_FILES | {
            BUILDER.V23_CONVERSATION_FILE, BUILDER.V23_ENVIRONMENT_FILE,
        }
        baseline = [row for row in tree if row[-1].removeprefix(source_prefix) not in
                    stable23 | {"helpers/evidence_request.py"}]
        read_blob = BUILDER._read_blob
        for version, paths, error in (
            ("2.3.1", stable23, "Required V2.3 file is missing: helpers/evidence_request.py"),
            ("2.3.1-beta.1", stable23, "Required V2.3 file is missing: helpers/evidence_request.py"),
            ("2.3.1-rc.1", stable23, "Required V2.3 file is missing: helpers/evidence_request.py"),
            ("2.3.0", stable23 | {"helpers/evidence_request.py"}, "Structured requests require"),
            ("2.2.0-beta.1", BUILDER.V22_GUIDANCE_FILES - {"outdoor/model.py"}, "Required guidance file is missing"),
            ("2.2.0-beta.2", BUILDER.V22_GUIDANCE_FILES, "Required guidance file is missing"),
            ("2.2.0-beta.2", BUILDER.V22_BETA2_GUIDANCE_FILES, "Required guidance file is missing: outdoor/reports.py"),
            ("2.2.0-beta.3", BUILDER.V22_BETA2_GUIDANCE_FILES, "Required guidance file is missing: outdoor/reports.py"),
            ("2.2.0-beta.4", BUILDER.V22_BETA2_GUIDANCE_FILES, "Required guidance file is missing: outdoor/reports.py"),
            ("2.2.0-beta.5", guidance_paths - {"outdoor/openings.py"}, "Required guidance file is missing: outdoor/openings.py"),
            ("2.2.0-beta.6", guidance_paths - {BUILDER.V22_RESPONSE_FILE}, "Required guidance file is missing: outdoor/response.py"),
            ("2.2.0-rc.1", guidance_paths - {BUILDER.V22_RESPONSE_FILE}, "Required guidance file is missing: outdoor/response.py"),
            ("2.2.0", guidance_paths - {BUILDER.V22_RESPONSE_FILE}, "Required guidance file is missing: outdoor/response.py"),
            ("2.2.0", guidance_paths | {"mcp.py"}, "Native answer files require"),
            *((version, beta3 - {path}, f"Required V2.3 file is missing: {path}")
              for version in ("2.3.0-beta.3", "2.3.0-beta.4")
              for path in sorted(household | help_files | answers)),
            ("2.3.0-beta.2", beta3, "Household answer files require"),
            ("2.3.0-beta.4", beta3, "Required V2.3 file is missing: assist.py"),
            *((version, beta3 | assist | {BUILDER.V23_CONVERSATION_FILE}
               | ({"helpers/attention.py", "helpers/equipment.py", "helpers/environment.py"} - {path}),
               f"Required V2.3 file is missing: {path}")
              for version in ("2.3.0-beta.18", "2.3.0-beta.19", "2.3.0-beta.20", "2.3.0-beta.21", "2.3.0-beta.22", "2.3.0-beta.23", "2.3.0-rc.1", "2.3.0-rc.2", "2.3.0")
              for path in ("helpers/attention.py", "helpers/equipment.py", "helpers/environment.py")),
            *(("2.3.0-beta.17", beta3 | assist | {BUILDER.V23_CONVERSATION_FILE, BUILDER.V23_ENVIRONMENT_FILE, path},
               "Room and equipment explanations require")
              for path in ("helpers/attention.py", "helpers/equipment.py")),
            ("2.3.0-beta.17", beta3 | assist | {BUILDER.V23_CONVERSATION_FILE},
             "Required V2.3 file is missing: helpers/environment.py"),
            ("2.3.0-beta.16", beta3 | assist | {BUILDER.V23_CONVERSATION_FILE},
             "Required V2.3 file is missing: helpers/environment.py"),
            ("2.3.0-beta.15", beta3 | assist | {BUILDER.V23_CONVERSATION_FILE},
             "Required V2.3 file is missing: helpers/environment.py"),
            ("2.3.0-beta.14", beta3 | assist | {BUILDER.V23_CONVERSATION_FILE},
             "Required V2.3 file is missing: helpers/environment.py"),
            ("2.3.0-beta.13", beta3 | assist | {BUILDER.V23_CONVERSATION_FILE, BUILDER.V23_ENVIRONMENT_FILE},
             "Badge evidence requires"),
            ("2.3.0-beta.13", beta3 | assist, "Required V2.3 file is missing: helpers/conversation.py"),
            ("2.3.0-beta.12", beta3 | assist, "Required V2.3 file is missing: helpers/conversation.py"),
            ("2.3.0-beta.11", beta3 | assist, "Required V2.3 file is missing: helpers/conversation.py"),
            ("2.3.0-beta.10", beta3 | assist, "Required V2.3 file is missing: helpers/conversation.py"),
            ("2.3.0-beta.9", beta3 | assist, "Required V2.3 file is missing: helpers/conversation.py"),
            ("2.3.0-beta.8", beta3 | assist, "Required V2.3 file is missing: helpers/conversation.py"),
            ("2.3.0-beta.7", beta3 | assist, "Required V2.3 file is missing: helpers/conversation.py"),
            ("2.3.0-beta.6", beta3 | assist | {BUILDER.V23_CONVERSATION_FILE},
             "Conversational evidence requires"),
            ("2.3.0-beta.5", beta3, "Required V2.3 file is missing: assist.py"),
            *((version, (beta3 | assist) - {path}, f"Required V2.3 file is missing: {path}")
              for version in ("2.3.0-beta.5", "2.3.0-beta.6")
              for path in sorted(assist | household | help_files | answers)),
            ("2.2.0", guidance_paths | assist, "Assist answer files require"),
            *((version, beta3 | assist, "Signed-in Assist postdates this candidate")
              for version in ("2.3.0-beta.3", "2.3.0-beta.4")),
            *(("2.3.0-beta.4", (beta3 | assist) - {path}, f"Required V2.3 file is missing: {path}")
              for path in sorted(assist)),
            *(("2.3.0-beta.2", (guidance_paths | answers | help_files) - {path},
                f"Required V2.3 file is missing: {path}") for path in sorted(help_files)),
            *((version, (guidance_paths | answers) - {path},
               f"Required V2.3 file is missing: {path}")
              for version in ("2.3.0-beta.1", "2.3.0-beta.2")
              for path in sorted(answers | {"outdoor/response.py"})),
            ("2.1.3", {"ui/ventilation_header.js"}, "Guidance files require the V2.2"),
        ):
            manifest = json.dumps({"domain": BUILDER.DOMAIN, "version": version}).encode()
            def blob(repository, oid):
                if oid == manifest_id:
                    return manifest
                if oid == initializer_id:
                    if version == "2.3.0-beta.4" and paths == beta3:
                        return b"async def _async_configure_assist(): pass"
                    return b"# Pre-Assist initializer"
                if oid == "1" * 40:
                    return b"from .reports import ReportClock"
                if oid == "0" * 40:
                    return b"fixture"
                return read_blob(repository, oid)

            extra = [("100644", "blob", ("1" if path == "outdoor/sensor.py" else "0") * 40, source_prefix + path)
                     for path in paths]
            with (self.subTest(version=version), tempfile.TemporaryDirectory() as temp,
                  unittest.mock.patch.object(BUILDER, "_parse_tree", return_value=baseline + extra),
                  unittest.mock.patch.object(BUILDER, "_read_blob", side_effect=blob)):
                with self.assertRaisesRegex(BUILDER.PackageBuildError, error):
                    BUILDER.build_package(ROOT, "HEAD", pathlib.Path(temp) / "package")

    def test_controller_requires_the_high_resolution_card_image(self) -> None:
        image = BUILDER.SOURCE_PREFIX + "/brand/icon@2x.png"
        tree = [row for row in BUILDER._parse_tree(ROOT, "HEAD") if row[-1] != image]
        with (tempfile.TemporaryDirectory() as temp,
              unittest.mock.patch.object(BUILDER, "_parse_tree", return_value=tree)):
            output = pathlib.Path(temp) / "package"
            with self.assertRaisesRegex(BUILDER.PackageBuildError, "brand/icon@2x.png"):
                BUILDER.build_package(ROOT, "HEAD", output)
            self.assertFalse((output / "artifact-manifest.json").exists())

    def test_builder_refuses_an_existing_output_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = pathlib.Path(temporary) / "existing"
            output.mkdir()
            with self.assertRaisesRegex(BUILDER.PackageBuildError, "already exists"):
                BUILDER.build_package(ROOT, "HEAD", output)

    def test_builder_blocks_high_confidence_private_key_material(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = pathlib.Path(temporary) / "blocked"
            with unittest.mock.patch.object(
                BUILDER,
                "_read_blob",
                return_value=b"-----BEGIN " + b"OPENSSH PRIVATE KEY-----\n",
            ):
                with self.assertRaisesRegex(BUILDER.PackageBuildError, "private-key"):
                    BUILDER.build_package(ROOT, "HEAD", output)

    def test_scenario_is_excluded_without_allowing_other_tools_runtime_paths(self) -> None:
        real_tree = BUILDER._parse_tree(ROOT, "HEAD")
        for path in ("tools/rogue.py", "tools/stability-scenario-other/rogue.py", "tools/household_adapter-other/rogue.py"):
            with self.subTest(path=path), tempfile.TemporaryDirectory() as temporary:
                with unittest.mock.patch.object(
                    BUILDER, "_parse_tree",
                    return_value=real_tree + [("100644", "blob", "0" * 40, path)],
                ):
                    with self.assertRaisesRegex(BUILDER.PackageBuildError, "not classified"):
                        BUILDER.build_package(ROOT, "HEAD", pathlib.Path(temporary) / "package")
        with tempfile.TemporaryDirectory() as temporary:
            output = pathlib.Path(temporary) / "package"
            BUILDER.build_package(ROOT, "HEAD", output)
            self.assertFalse((output / "tools").exists())
            manifest = json.loads((output / "artifact-manifest.json").read_text())
            self.assertTrue(all(not item["relative_path"].startswith("tools/") for item in manifest["files"]))

    def test_separate_household_companion_does_not_change_the_hi_payload(self) -> None:
        tree = BUILDER._parse_tree(ROOT, "HEAD")
        prefix = "tools/household_adapter/"
        base = [row for row in tree if not row[-1].startswith(prefix)]
        extra = [("100644", "blob", "0" * 40, prefix + name) for name in
                 ("client.py", "hi_household_adapter/manifest.json", "hi_household_adapter/transport.py")]
        with tempfile.TemporaryDirectory() as temporary:
            with unittest.mock.patch.object(BUILDER, "_parse_tree", return_value=base):
                before = BUILDER.build_package(ROOT, "HEAD", pathlib.Path(temporary) / "before")
            with unittest.mock.patch.object(BUILDER, "_parse_tree", return_value=base + extra):
                after = BUILDER.build_package(ROOT, "HEAD", pathlib.Path(temporary) / "after")
            self.assertEqual(before, after)

    def test_workflow_is_branch_bound_pinned_and_release_independent(self) -> None:
        workflow = WORKFLOW_PATH.read_text(encoding="utf-8")

        self.assertIn("github.ref == 'refs/heads/senyo888-patch-1'", workflow)
        self.assertIn("name: humidity-intelligence-controller-package", workflow)
        self.assertIn("retention-days: 7", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertIn("scripts/security/scan_secrets.sh tracked", workflow)
        self.assertIn('python3 "tests 2/test_controller_package.py"', workflow)
        self.assertIn(f"actions/upload-artifact@{UPLOAD_ARTIFACT_V7_SHA} # v7", workflow)
        self.assertIn(f"actions/attest@{ATTEST_V4_2_2_SHA} # v4.2.2", workflow)
        self.assertIn("id-token: write", workflow)
        self.assertIn("attestations: write", workflow)
        self.assertNotIn("workflow_dispatch", workflow)
        self.assertNotIn("releases:", workflow)
        self.assertNotIn("packages: write", workflow)
        self.assertNotIn("contents: write", workflow)


if __name__ == "__main__":
    unittest.main()
