"""The frontend must hand its API URL to fsdk-ts with initEnv().

fsdk-ts reads no environment and no window global. Without the call every request goes to a relative URL on the Next
server, the pages still build and type-check, and nothing can reach the backend.
"""
import re
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"


class FrontendEnv(unittest.TestCase):
    def test_providers_passes_the_api_url(self):
        providers = SRC / "app" / "providers.tsx"
        self.assertTrue(providers.is_file(), "frontend/src/app/providers.tsx is missing")
        call = re.search(r"^initEnv\(\{(.*?)^\}\)", providers.read_text(), re.S | re.M)
        self.assertIsNotNone(call, "providers.tsx must call initEnv({...}) at module level")
        for key in ("foundationUrl", "apiUrl"):
            self.assertRegex(call.group(1), rf"(?m)^\s*{key}: process\.env\.NEXT_PUBLIC_FOUNDATION_URL\b")

    def test_root_layout_mounts_providers(self):
        layout = (SRC / "app" / "layout.tsx").read_text()
        self.assertRegex(layout, r"(?m)^import Providers from './providers'")
        self.assertIn("<Providers>{children}</Providers>", layout)

    def test_no_dead_window_globals(self):
        dead = re.compile(r"window\.__(FOUNDATION_URL|GOOGLE_CLIENT_ID)__\s*=")
        hits = [str(p.relative_to(SRC)) for p in SRC.rglob("*.ts*") if dead.search(p.read_text())]
        self.assertEqual(hits, [], "fsdk-ts does not read these globals; use initEnv in app/providers.tsx")


if __name__ == "__main__":
    unittest.main()
