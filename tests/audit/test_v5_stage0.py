"""Offline checks of audit evidence and credential boundaries; no app imports."""
import ast
import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts/audit" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


audit = load_script("v5_stage0")
checks = load_script("v5_stage0_checks")


class AuditBoundaryTests(unittest.TestCase):
    def test_private_env_and_keys_are_excluded_but_contracts_remain_visible(self):
        for name in (".env", "apps/api/.env.local", "secret.pem", "leadscore.db"):
            self.assertTrue(audit.private_file(name), name)
        for name in (".env.example", "apps/api/.env.production.example", "app/config.py"):
            self.assertFalse(audit.private_file(name), name)

    def test_environment_never_inherits_application_secrets_or_node_hooks(self):
        with patch.dict("os.environ", {"PATH": "tool-path", "OPENAI_API_KEY": "sentinel-secret",
                                       "DATABASE_URL": "production-db", "NODE_OPTIONS": "untrusted-hook"}, clear=True):
            env = checks.clean_environment()
        self.assertEqual(env["PATH"], "tool-path")
        self.assertEqual(env["DATABASE_URL"], "sqlite+aiosqlite:///:memory:")
        self.assertNotIn("OPENAI_API_KEY", env)
        self.assertNotIn("NODE_OPTIONS", env)

    def test_url_credentials_and_queries_are_redacted(self):
        result = audit.redact("https://user:sentinel@example.com/repo.git?token=sentinel")
        self.assertNotIn("sentinel", result)
        self.assertNotIn("user:", result)

    def test_flag_defaults_are_static_and_sensitive_names_redacted(self):
        self.assertEqual(audit.literal(ast.parse("False", mode="eval").body), False)
        self.assertEqual(audit.literal(ast.parse("Field(default=True)", mode="eval").body), True)
        self.assertEqual(audit.literal(ast.parse("dangerous()", mode="eval").body), "DYNAMIC_OR_UNKNOWN")
        self.assertEqual(audit.literal(ast.parse("'sentinel'", mode="eval").body, "API_KEY"), "REDACTED")

    def test_zip_comparison_separates_line_endings_content_and_missing_files(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "source.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("repo/apps/api/a.py", "same\n")
                z.writestr("repo/apps/web/a.ts", "old\n")
                z.writestr("repo/.env", "DO_NOT_READ=sentinel")
                z.writestr("repo/../../outside.txt", "unsafe")
            result = audit.compare_archive(path, {"apps/api/a.py": b"same\r\n",
                                                   "apps/web/a.ts": b"new\n", "new.py": b"new"})
        self.assertEqual(result["line_endings_only_count"], 1)
        self.assertEqual(result["content_changed"], ["apps/web/a.ts"])
        self.assertEqual(result["only_current"], ["new.py"])
        self.assertEqual(result["only_archive"], [])
        self.assertEqual(result["missing_required_directories"], [])


if __name__ == "__main__":
    unittest.main()
