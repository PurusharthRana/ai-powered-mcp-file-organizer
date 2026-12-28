import asyncio
import inspect
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import server


class BaseSandboxTestCase(unittest.TestCase):
    """Redirect server.FOLDER to an isolated temporary sandbox per test."""

    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp_dir.cleanup)
        self.root = Path(self._tmp_dir.name) / "sandbox-downloads"
        self.root.mkdir()
        self.outside = Path(self._tmp_dir.name) / "outside"
        self.outside.mkdir()
        folder_patch = patch.object(server, "FOLDER", self.root)
        folder_patch.start()
        self.addCleanup(folder_patch.stop)
        server.PENDING_PLANS.clear()
        self.addCleanup(server.PENDING_PLANS.clear)


class TestFileOrganizerTools(BaseSandboxTestCase):
    def test_existing_list_and_count_files_preserved(self) -> None:
        (self.root / "notes.txt").write_text("hello", encoding="utf-8")
        (self.root / "resume.pdf").write_bytes(b"12345")
        (self.root / "subdir").mkdir()

        self.assertCountEqual(server.list_files(), ["notes.txt", "resume.pdf"])
        self.assertEqual(server.count_files(), 2)

    def test_scan_files_empty_directory(self) -> None:
        self.assertEqual(server.scan_files(), [])

    def test_scan_files_returns_expected_metadata_and_nested_paths(self) -> None:
        (self.root / "notes.txt").write_bytes(b"abc")
        (self.root / "README").write_bytes(b"")
        sub = self.root / "Documents"
        sub.mkdir()
        (sub / "Report.PDF").write_bytes(b"0123456789")

        result = server.scan_files()

        self.assertEqual(
            result,
            [
                {
                    "name": "Report.PDF",
                    "extension": ".pdf",
                    "relative_path": "Documents/Report.PDF",
                    "size_bytes": 10,
                },
                {
                    "name": "README",
                    "extension": "",
                    "relative_path": "README",
                    "size_bytes": 0,
                },
                {
                    "name": "notes.txt",
                    "extension": ".txt",
                    "relative_path": "notes.txt",
                    "size_bytes": 3,
                },
            ],
        )

    def test_scan_files_does_not_modify_files(self) -> None:
        target = self.root / "data.csv"
        target.write_text("a,b\n1,2\n", encoding="utf-8")
        before_files = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        before_content = target.read_text(encoding="utf-8")

        server.scan_files()

        after_files = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        after_content = target.read_text(encoding="utf-8")
        self.assertEqual(before_files, after_files)
        self.assertEqual(before_content, after_content)

    def test_is_within_root_rejects_outside_paths(self) -> None:
        secret = self.outside / "secret.txt"
        secret.write_text("hidden", encoding="utf-8")
        inside = self.root / "ok.txt"
        inside.write_text("visible", encoding="utf-8")

        self.assertTrue(server._is_within_root(inside, self.root.resolve()))
        self.assertFalse(server._is_within_root(secret, self.root.resolve()))

    def test_scan_files_skips_entries_resolving_outside_root(self) -> None:
        inside = self.root / "ok.txt"
        inside.write_bytes(b"ok")
        escaped = self.root / "escape.txt"
        escaped.write_bytes(b"placeholder")

        outside_target = self.outside / "secret.txt"
        outside_target.write_bytes(b"secret")

        real_resolve = Path.resolve

        def fake_resolve(path_obj: Path, strict: bool = False) -> Path:
            if path_obj.name == "escape.txt":
                return real_resolve(outside_target, strict=strict)
            return real_resolve(path_obj, strict=strict)

        with patch.object(Path, "resolve", fake_resolve):
            self.assertEqual(server.list_files(), ["ok.txt"])
            self.assertEqual(server.count_files(), 1)
            self.assertEqual(
                server.scan_files(),
                [
                    {
                        "name": "ok.txt",
                        "extension": ".txt",
                        "relative_path": "ok.txt",
                        "size_bytes": 2,
                    }
                ],
            )

    def test_missing_authorized_folder_raises_error(self) -> None:
        missing = self.root / "does-not-exist"
        with patch.object(server, "FOLDER", missing):
            with self.assertRaises(FileNotFoundError):
                server.list_files()
            with self.assertRaises(FileNotFoundError):
                server.count_files()
            with self.assertRaises(FileNotFoundError):
                server.scan_files()
            with self.assertRaises(FileNotFoundError):
                server.categorize_files()
            with self.assertRaises(FileNotFoundError):
                server.preview_organization()

    def test_categorize_extension_helper_normalizes_case_and_blank(self) -> None:
        self.assertEqual(server._categorize_extension(".PDF"), "Documents")
        self.assertEqual(server._categorize_extension(" .Jpg "), "Images")
        self.assertEqual(server._categorize_extension(""), "Others")
        self.assertEqual(server._categorize_extension(".unknown"), "Others")

    def test_categorize_files_all_categories(self) -> None:
        samples = {
            "resume.pdf": "Documents",
            "photo.jpg": "Images",
            "expenses.xlsx": "Spreadsheets",
            "slides.pptx": "Presentations",
            "project.zip": "Archives",
            "clip.mp4": "Videos",
            "song.mp3": "Audio",
            "app.py": "Code",
            "mystery.xyz": "Others",
            "LICENSE": "Others",
        }
        for filename in samples:
            (self.root / filename).write_bytes(b"")

        result = server.categorize_files()
        by_name = {item["name"]: item["category"] for item in result}
        self.assertEqual(by_name, samples)

    def test_categorize_files_handles_uppercase_extensions(self) -> None:
        (self.root / "REPORT.PDF").write_bytes(b"")
        (self.root / "PHOTO.JPG").write_bytes(b"")
        (self.root / "SCRIPT.PY").write_bytes(b"")
        (self.root / "BACKUP.ZIP").write_bytes(b"")

        result = server.categorize_files()
        by_name = {item["name"]: (item["extension"], item["category"]) for item in result}
        self.assertEqual(
            by_name,
            {
                "BACKUP.ZIP": (".zip", "Archives"),
                "PHOTO.JPG": (".jpg", "Images"),
                "REPORT.PDF": (".pdf", "Documents"),
                "SCRIPT.PY": (".py", "Code"),
            },
        )

    def test_categorize_files_empty_directory(self) -> None:
        self.assertEqual(server.categorize_files(), [])

    def test_categorize_files_reuses_scan_files(self) -> None:
        fake_scan = [
            {
                "name": "DOC.TXT",
                "extension": ".TXT",
                "relative_path": "nested/DOC.TXT",
                "size_bytes": 42,
            }
        ]
        with patch.object(server, "scan_files", return_value=fake_scan) as mock_scan:
            result = server.categorize_files()

        mock_scan.assert_called_once_with()
        self.assertEqual(
            result,
            [
                {
                    "name": "DOC.TXT",
                    "relative_path": "nested/DOC.TXT",
                    "extension": ".TXT",
                    "category": "Documents",
                }
            ],
        )

    def test_categorize_files_does_not_create_folders_or_move_files(self) -> None:
        (self.root / "notes.txt").write_bytes(b"hi")
        (self.root / "photo.png").write_bytes(b"img")
        before = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))

        server.categorize_files()

        after = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        self.assertEqual(before, after)

    def test_preview_organization_basic_plan_and_pending_storage(self) -> None:
        (self.root / "resume.pdf").write_bytes(b"")
        (self.root / "photo.jpg").write_bytes(b"")
        (self.root / "expenses.xlsx").write_bytes(b"")

        plan = server.preview_organization()

        plan_id = plan["plan_id"]
        self.assertIsInstance(plan_id, str)
        self.assertEqual(plan["status"], "pending")
        self.assertEqual(
            plan["moves"],
            [
                {
                    "source": "expenses.xlsx",
                    "destination": "Spreadsheets/expenses.xlsx",
                    "category": "Spreadsheets",
                    "classification_method": "rule_based",
                },
                {
                    "source": "photo.jpg",
                    "destination": "Images/photo.jpg",
                    "category": "Images",
                    "classification_method": "rule_based",
                },
                {
                    "source": "resume.pdf",
                    "destination": "Documents/resume.pdf",
                    "category": "Documents",
                    "classification_method": "rule_based",
                },
            ],
        )
        self.assertEqual(
            plan["required_directories"],
            ["Documents", "Images", "Spreadsheets"],
        )
        self.assertEqual(plan["conflicts"], [])
        self.assertEqual(plan["total_files_to_move"], 3)
        self.assertIn(plan_id, server.PENDING_PLANS)
        self.assertEqual(server.PENDING_PLANS[plan_id], plan)

    def test_preview_organization_detects_existing_destination_conflict(self) -> None:
        (self.root / "resume.pdf").write_bytes(b"new")
        docs = self.root / "Documents"
        docs.mkdir()
        (docs / "resume.pdf").write_bytes(b"existing")

        plan = server.preview_organization()

        self.assertEqual(plan["moves"], [])
        self.assertEqual(plan["required_directories"], [])
        self.assertEqual(plan["total_files_to_move"], 0)
        self.assertEqual(
            plan["conflicts"],
            [
                {
                    "source": "resume.pdf",
                    "destination": "Documents/resume.pdf",
                    "category": "Documents",
                    "reason": "destination_exists",
                }
            ],
        )

    def test_preview_organization_detects_duplicate_destination_conflict(self) -> None:
        folder_a = self.root / "a"
        folder_b = self.root / "b"
        folder_a.mkdir()
        folder_b.mkdir()
        (folder_a / "notes.txt").write_bytes(b"one")
        (folder_b / "notes.txt").write_bytes(b"two")

        plan = server.preview_organization()

        self.assertEqual(plan["total_files_to_move"], 1)
        self.assertEqual(
            plan["moves"],
            [
                {
                    "source": "a/notes.txt",
                    "destination": "Documents/notes.txt",
                    "category": "Documents",
                    "classification_method": "rule_based",
                },
            ],
        )
        self.assertEqual(
            plan["conflicts"],
            [
                {
                    "source": "b/notes.txt",
                    "destination": "Documents/notes.txt",
                    "category": "Documents",
                    "reason": "duplicate_destination",
                    "collides_with": "a/notes.txt",
                }
            ],
        )

    def test_preview_organization_omits_existing_directories_from_required(self) -> None:
        (self.root / "Documents").mkdir()
        (self.root / "notes.txt").write_bytes(b"")
        (self.root / "photo.png").write_bytes(b"")

        plan = server.preview_organization()

        self.assertEqual(plan["required_directories"], ["Images"])
        self.assertEqual(plan["total_files_to_move"], 2)

    def test_preview_organization_skips_already_organized_files(self) -> None:
        docs = self.root / "Documents"
        docs.mkdir()
        (docs / "resume.pdf").write_bytes(b"")

        plan = server.preview_organization()

        self.assertEqual(plan["moves"], [])
        self.assertEqual(plan["conflicts"], [])
        self.assertEqual(plan["required_directories"], [])
        self.assertEqual(plan["total_files_to_move"], 0)

    def test_preview_organization_rejects_path_traversal(self) -> None:
        malicious = [
            {
                "name": "evil.txt",
                "relative_path": "../../evil.txt",
                "extension": ".txt",
                "category": "Documents",
            }
        ]
        with patch.object(server, "categorize_files", return_value=malicious):
            with self.assertRaises(ValueError):
                server.preview_organization()
        self.assertEqual(server.PENDING_PLANS, {})

    def test_preview_organization_generates_unique_plan_ids(self) -> None:
        (self.root / "notes.txt").write_bytes(b"")

        first = server.preview_organization()
        second = server.preview_organization()

        self.assertNotEqual(first["plan_id"], second["plan_id"])
        self.assertIn(first["plan_id"], server.PENDING_PLANS)
        self.assertIn(second["plan_id"], server.PENDING_PLANS)

    def test_preview_organization_does_not_modify_filesystem(self) -> None:
        (self.root / "notes.txt").write_bytes(b"hello")
        (self.root / "project.zip").write_bytes(b"zip")
        before = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))

        server.preview_organization()

        after = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        self.assertEqual(before, after)

    def test_preview_organization_reuses_categorize_files(self) -> None:
        fake_items = [
            {
                "name": "song.mp3",
                "relative_path": "song.mp3",
                "extension": ".mp3",
                "category": "Audio",
            }
        ]
        with patch.object(server, "categorize_files", return_value=fake_items) as mock_cat:
            plan = server.preview_organization()

        mock_cat.assert_called_once_with()
        self.assertEqual(plan["total_files_to_move"], 1)
        self.assertEqual(plan["required_directories"], ["Audio"])


class TestApprovalWorkflow(BaseSandboxTestCase):
    def _create_sample_plan(self) -> dict[str, object]:
        (self.root / "notes.txt").write_bytes(b"hello")
        (self.root / "photo.jpg").write_bytes(b"image")
        return server.preview_organization()

    def test_execute_rejects_missing_plan(self) -> None:
        with self.assertRaises(server.PlanValidationError):
            asyncio.run(server.execute_organization("missing-id", "deadbeef"))

    def test_execute_rejects_unapproved_plan_without_elicitation(self) -> None:
        plan = self._create_sample_plan()
        with self.assertRaises(server.PlanValidationError):
            asyncio.run(
                server.execute_organization(str(plan["plan_id"]), str(plan["plan_digest"]))
            )
        self.assertTrue((self.root / "notes.txt").exists())
        self.assertFalse((self.root / "Documents").exists())

    def test_record_approval_rejects_untrusted_llm_sources(self) -> None:
        plan = self._create_sample_plan()
        for bad_source in ("llm", "model", "tool_arg", "user_prompt_text", ""):
            with self.assertRaises(server.PlanValidationError):
                server.record_trusted_approval(
                    str(plan["plan_id"]),
                    str(plan["plan_digest"]),
                    approval_source=bad_source,
                )
        self.assertEqual(server.PENDING_PLANS[str(plan["plan_id"])]["status"], "pending")

    def test_execute_rejects_rejected_plan(self) -> None:
        plan = self._create_sample_plan()
        plan_id = str(plan["plan_id"])
        digest = str(plan["plan_digest"])

        server.record_trusted_approval(plan_id, digest, approval_source="host_ui")
        rejected = server.reject_organization_plan(plan_id)
        self.assertEqual(rejected["status"], "rejected")

        with self.assertRaises(server.PlanValidationError):
            asyncio.run(server.execute_organization(plan_id, digest))
        self.assertTrue((self.root / "notes.txt").exists())

    def test_execute_rejects_expired_plan_and_updates_status(self) -> None:
        plan = self._create_sample_plan()
        plan_id = str(plan["plan_id"])
        digest = str(plan["plan_digest"])
        future = float(plan["expires_at"]) + 10.0

        with patch.object(time, "time", return_value=future):
            with self.assertRaises(server.PlanValidationError):
                server.record_trusted_approval(plan_id, digest, approval_source="host_ui")
            self.assertEqual(server.PENDING_PLANS[plan_id]["status"], "expired")
            with self.assertRaises(server.PlanValidationError):
                asyncio.run(server.execute_organization(plan_id, digest))

    def test_execute_rejects_modified_plan_payload(self) -> None:
        plan = self._create_sample_plan()
        plan_id = str(plan["plan_id"])
        digest = str(plan["plan_digest"])

        # Tamper with stored plan after creation.
        moves = server.PENDING_PLANS[plan_id]["moves"]
        assert isinstance(moves, list)
        moves.append({
            "source": "injected.txt",
            "destination": "Documents/injected.txt",
            "category": "Documents",
        })

        with self.assertRaises(server.PlanValidationError):
            server.record_trusted_approval(plan_id, digest, approval_source="host_ui")

    def test_execute_rejects_mismatched_expected_digest(self) -> None:
        plan = self._create_sample_plan()
        with self.assertRaises(server.PlanValidationError):
            server.record_trusted_approval(
                str(plan["plan_id"]),
                "0" * 64,
                approval_source="host_ui",
            )

    def test_execute_rejects_stale_filesystem_change(self) -> None:
        plan = self._create_sample_plan()
        plan_id = str(plan["plan_id"])
        digest = str(plan["plan_digest"])

        # Modify source file after preview.
        (self.root / "notes.txt").write_bytes(b"hello world modified")

        with self.assertRaises(server.PlanValidationError):
            server.record_trusted_approval(plan_id, digest, approval_source="host_ui")

    def test_execute_rejects_plan_with_conflicts(self) -> None:
        (self.root / "notes.txt").write_bytes(b"new")
        docs = self.root / "Documents"
        docs.mkdir()
        (docs / "notes.txt").write_bytes(b"existing")
        plan = server.preview_organization()

        with self.assertRaises(server.PlanValidationError):
            server.record_trusted_approval(
                str(plan["plan_id"]),
                str(plan["plan_digest"]),
                approval_source="host_ui",
            )

    def test_execute_succeeds_once_and_rejects_reexecution(self) -> None:
        plan = self._create_sample_plan()
        plan_id = str(plan["plan_id"])
        digest = str(plan["plan_digest"])

        server.record_trusted_approval(plan_id, digest, approval_source="operator_cli")
        result = asyncio.run(server.execute_organization(plan_id, digest))

        self.assertEqual(result["status"], "executed")
        self.assertEqual(result["total_files_moved"], 2)
        self.assertTrue((self.root / "Documents" / "notes.txt").exists())
        self.assertTrue((self.root / "Images" / "photo.jpg").exists())
        self.assertFalse((self.root / "notes.txt").exists())

        with self.assertRaises(server.PlanValidationError):
            asyncio.run(server.execute_organization(plan_id, digest))

    def test_execute_with_mcp_elicitation_accept_exact_plan_id(self) -> None:
        plan = self._create_sample_plan()
        plan_id = str(plan["plan_id"])
        digest = str(plan["plan_digest"])

        ctx = SimpleNamespace(
            elicit=AsyncMock(
                return_value=SimpleNamespace(
                    action="accept",
                    data=server.PlanApprovalConfirmation(confirm=True, plan_id=plan_id),
                )
            )
        )

        result = asyncio.run(server.execute_organization(plan_id, digest, ctx=ctx))

        ctx.elicit.assert_awaited_once()
        self.assertEqual(result["status"], "executed")
        self.assertEqual(result["total_files_moved"], 2)
        self.assertEqual(server.PENDING_PLANS[plan_id]["approval_source"], "mcp_elicitation")

    def test_execute_with_mcp_elicitation_rejects_wrong_id_decline_and_errors(self) -> None:
        plan = self._create_sample_plan()
        plan_id = str(plan["plan_id"])
        digest = str(plan["plan_digest"])

        bad_responses = [
            SimpleNamespace(
                action="accept",
                data=server.PlanApprovalConfirmation(confirm=True, plan_id="wrong-id"),
            ),
            SimpleNamespace(
                action="accept",
                data=server.PlanApprovalConfirmation(confirm=False, plan_id=plan_id),
            ),
            SimpleNamespace(action="decline", data=None),
            SimpleNamespace(action="cancel", data=None),
        ]
        for response in bad_responses:
            ctx = SimpleNamespace(elicit=AsyncMock(return_value=response))
            with self.assertRaises(server.PlanValidationError):
                asyncio.run(server.execute_organization(plan_id, digest, ctx=ctx))

        unsupported_ctx = SimpleNamespace(
            elicit=AsyncMock(side_effect=RuntimeError("elicitation not supported"))
        )
        with self.assertRaises(server.PlanValidationError):
            asyncio.run(server.execute_organization(plan_id, digest, ctx=unsupported_ctx))

        self.assertTrue((self.root / "notes.txt").exists())
        self.assertFalse((self.root / "Documents").exists())

    def test_execute_tool_schema_has_no_llm_approval_parameter(self) -> None:
        sig = inspect.signature(server.execute_organization)
        forbidden = {"approved", "confirmed", "consent", "user_approved", "approval"}
        self.assertTrue(forbidden.isdisjoint(sig.parameters.keys()))

    def test_tool_annotations_mark_readonly_and_destructive_correctly(self) -> None:
        tools_by_name = {t.name: t for t in server.mcp._tool_manager.list_tools()}
        for name in (
            "list_files",
            "count_files",
            "scan_files",
            "categorize_files",
            "preview_organization",
            "get_plan_status",
        ):
            self.assertTrue(tools_by_name[name].annotations.readOnlyHint, name)
            self.assertFalse(tools_by_name[name].annotations.destructiveHint, name)

        self.assertFalse(tools_by_name["execute_organization"].annotations.readOnlyHint)
        self.assertTrue(tools_by_name["execute_organization"].annotations.destructiveHint)
        self.assertFalse(tools_by_name["reject_organization_plan"].annotations.destructiveHint)

    def test_get_plan_status_and_reject_edge_cases(self) -> None:
        with self.assertRaises(server.PlanValidationError):
            server.get_plan_status("missing")
        with self.assertRaises(server.PlanValidationError):
            server.reject_organization_plan("missing")

        plan = self._create_sample_plan()
        plan_id = str(plan["plan_id"])
        digest = str(plan["plan_digest"])

        future = float(plan["expires_at"]) + 1.0
        with patch.object(time, "time", return_value=future):
            status = server.get_plan_status(plan_id)
            self.assertEqual(status["status"], "expired")

        # Cannot reject an already executed plan.
        plan2 = self._create_sample_plan()
        plan2_id = str(plan2["plan_id"])
        plan2_digest = str(plan2["plan_digest"])
        server.record_trusted_approval(plan2_id, plan2_digest, approval_source="host_ui")
        asyncio.run(server.execute_organization(plan2_id, plan2_digest))
        with self.assertRaises(server.PlanValidationError):
            server.reject_organization_plan(plan2_id)


if __name__ == "__main__":
    unittest.main()
