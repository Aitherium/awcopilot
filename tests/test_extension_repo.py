"""Zero-dependency validation suite for the awcopilot browser extension repository."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DIST_DIR = REPO_ROOT / "dist"

EXPECTED_UNPACKED_EXTENSION_ID = "hlmfknhcfhjjngckfpacgleffckpmphe"
EXPECTED_CWS_EXTENSION_ID = "peeojgjhjficedkncdejbfnacooodbak"
EXPECTED_NATIVE_HOST = "com.aitherium.awconnect"

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".venv", "venv"}
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2", ".ttf", ".zip"}

# Contract §5 forbidden owner-infra strings + 0.0.0.0 loopback violation check
FORBIDDEN_PATTERNS = [
    re.compile(r"0\.0\.0\.0"),
    re.compile(r"192\.168\.0\.33"),
    re.compile(r"192\.168\.1\.112"),
    re.compile(r"192\.168\.1\.121"),
    re.compile(r"100\.64\.0\.(1|2|8|31)\b"),
    re.compile(r"\bspark\.local\b", re.IGNORECASE),
    re.compile(r"\bdgx[-_]spark\b", re.IGNORECASE),
    re.compile(r"\bawnix0\b", re.IGNORECASE),
    re.compile(r"\bdesktop-wsl\b", re.IGNORECASE),
    re.compile(r"\boptiplex\b", re.IGNORECASE),
    re.compile(r"\bwzns\b", re.IGNORECASE),
    re.compile(r"\bgarg0\b", re.IGNORECASE),
    re.compile(r"\btnt_garg\b", re.IGNORECASE),
    re.compile(r"AitherOS-Fresh"),
    re.compile(r"D:\\aitheros-ui", re.IGNORECASE),
    re.compile(r"D:\\AitherOS-Data", re.IGNORECASE),
    re.compile(r"C:\\AitherOS", re.IGNORECASE),
    re.compile(r"aither_secret\.py"),
    re.compile(r"gateway\.aitherium\.com", re.IGNORECASE),
    re.compile(r"shadowbroker\.aitherium\.com", re.IGNORECASE),
    re.compile(r"get\.aitherium\.com", re.IGNORECASE),
]


def _derive_chrome_extension_id(pubkey_b64: str) -> str:
    der = base64.b64decode(pubkey_b64)
    digest = hashlib.sha256(der).hexdigest()[:32]
    return "".join(chr(ord("a") + int(ch, 16)) for ch in digest)


class TestAwcopilotExtensionRepo(unittest.TestCase):
    def test_manifest_mv3_schema_and_asset_integrity(self) -> None:
        manifest_path = DIST_DIR / "manifest.json"
        self.assertTrue(manifest_path.is_file(), "dist/manifest.json missing")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        self.assertEqual(manifest.get("manifest_version"), 3)
        self.assertEqual(manifest.get("name"), "awcopilot")

        version = str(manifest.get("version") or "")
        self.assertRegex(version, r"^\d+\.\d+\.\d+([.-][A-Za-z0-9.]+)?$", f"Invalid semver: {version!r}")

        min_chrome = int(str(manifest.get("minimum_chrome_version") or "0").split(".")[0])
        self.assertGreaterEqual(min_chrome, 116)

        referenced: list[str] = []
        for icon in (manifest.get("icons") or {}).values():
            referenced.append(str(icon))
        action = manifest.get("action") or {}
        if isinstance(action.get("default_icon"), dict):
            referenced.extend(str(v) for v in action["default_icon"].values())
        elif isinstance(action.get("default_icon"), str):
            referenced.append(action["default_icon"])
        if action.get("default_popup"):
            referenced.append(str(action["default_popup"]))
        side_panel = manifest.get("side_panel") or {}
        if side_panel.get("default_path"):
            referenced.append(str(side_panel["default_path"]))
        if manifest.get("options_page"):
            referenced.append(str(manifest["options_page"]))
        bg = manifest.get("background") or {}
        if bg.get("service_worker"):
            referenced.append(str(bg["service_worker"]))
        for cs in manifest.get("content_scripts") or []:
            referenced.extend(str(p) for p in cs.get("js") or [])
            referenced.extend(str(p) for p in cs.get("css") or [])

        self.assertTrue(referenced, "Expected referenced assets in manifest.json")
        missing = [rel for rel in referenced if not (DIST_DIR / rel).is_file()]
        self.assertEqual(missing, [], f"Missing dist/ assets referenced by manifest.json: {missing}")

    def test_pinned_manifest_key_derives_expected_unpacked_extension_id(self) -> None:
        manifest = json.loads((DIST_DIR / "manifest.json").read_text(encoding="utf-8"))
        key = manifest.get("key")
        self.assertIsInstance(key, str)
        self.assertTrue(len(key) > 100)
        derived_id = _derive_chrome_extension_id(key)
        self.assertEqual(derived_id, EXPECTED_UNPACKED_EXTENSION_ID)

    def test_native_messaging_host_contract_in_service_worker(self) -> None:
        sw_path = DIST_DIR / "service-worker.js"
        self.assertTrue(sw_path.is_file(), "dist/service-worker.js missing")
        sw_text = sw_path.read_text(encoding="utf-8", errors="ignore")
        self.assertIn(EXPECTED_NATIVE_HOST, sw_text)

    def test_zero_owner_infra_leaks_or_wildcard_binds_across_repo(self) -> None:
        self_path = Path(__file__).resolve()
        violations: list[str] = []
        for path in REPO_ROOT.rglob("*"):
            if path.is_dir() or any(part in SKIP_DIRS for part in path.parts):
                continue
            if path.resolve() == self_path:
                continue
            if path.suffix.lower() in BINARY_SUFFIXES:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for pat in FORBIDDEN_PATTERNS:
                if pat.search(text):
                    violations.append(f"{path.relative_to(REPO_ROOT)} matched {pat.pattern}")
        self.assertEqual(violations, [], f"Forbidden infra/wildcard violations: {violations}")

    def test_github_metadata_and_docs_use_canonical_awcopilot_and_license(self) -> None:
        github_dir = REPO_ROOT / ".github"
        for path in github_dir.rglob("*"):
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                self.assertNotIn(
                    "Aitherium/AitherConnect",
                    text,
                    f"Legacy Aitherium/AitherConnect link still in {path.relative_to(REPO_ROOT)}",
                )

        canonical_cws = f"https://chromewebstore.google.com/detail/awcopilot/{EXPECTED_CWS_EXTENSION_ID}"
        for rel in ("README.md", "docs/llms.txt", "docs/index.html"):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(canonical_cws, text, f"{rel} missing canonical CWS URL")
            self.assertNotIn("/detail/awconnect/", text, f"{rel} still uses legacy /detail/awconnect/")

        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("<script src=", readme)
        self.assertNotIn(f"{EXPECTED_CWS_EXTENSION_ID}**", readme)
        self.assertIn("MITNC-1.0", readme)
        self.assertIn(EXPECTED_NATIVE_HOST, readme)
        self.assertIn("adk awconnect native-host --install-manifest", readme)
        self.assertIn(EXPECTED_UNPACKED_EXTENSION_ID, readme)
        self.assertIn("adk harness ensure", readme)
        self.assertNotIn("does not create releases of", readme)

        manifest_meta = json.loads((REPO_ROOT / "docs" / "aither-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest_meta.get("license"), "LicenseRef-MITNC-1.0")
        self.assertGreaterEqual(manifest_meta.get("metrics", {}).get("tests", {}).get("value", 0), 1)


if __name__ == "__main__":
    unittest.main()
