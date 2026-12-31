"""Kontrak prompt: agen menulis berkas hasil, bukan memanggil GitHub sendiri.

Runner di `cipansor/cipansor` memilih mode hasil dari penanda di baris pertama
prompt. Tanpa penanda itu, runner memberi agen token dan agen menulis sendiri;
dengan penanda, token dicabut dan runner yang mengirim. Uji ini menjaga agar
prompt tidak kembali memerintahkan penulisan langsung.
"""

from __future__ import annotations

import pathlib
import re
import unittest

PROMPTS = pathlib.Path(__file__).resolve().parents[1] / "prompts"
FILES = sorted(PROMPTS.glob("*.md"))


class PromptContractTest(unittest.TestCase):
    def test_both_prompts_are_present(self):
        self.assertEqual([p.name for p in FILES], ["gerbang.md", "triase.md"])

    def test_marker_is_the_first_line(self):
        for path in FILES:
            with self.subTest(prompt=path.name):
                self.assertEqual(
                    path.read_text().splitlines()[0].strip(),
                    "<!-- sdlc:hasil-json -->",
                )

    def test_no_prompt_hands_the_agent_a_token(self):
        for path in FILES:
            text = path.read_text()
            with self.subTest(prompt=path.name):
                self.assertNotIn("GITHUB_BOT_TOKEN", text)
                self.assertNotIn("OPENHANDS_API_KEY", text)

    def test_no_prompt_asks_for_a_direct_write(self):
        for path in FILES:
            text = path.read_text()
            with self.subTest(prompt=path.name):
                self.assertIsNone(
                    re.search(r"POST /repos|PATCH /repos|PUT /repos", text),
                    "prompt must describe the result file, not an API write",
                )

    def test_prompts_describe_the_result_keys(self):
        triase = (PROMPTS / "triase.md").read_text()
        gerbang = (PROMPTS / "gerbang.md").read_text()
        for key in ("- hasil:", "komentar", "label", "body"):
            self.assertIn(key, triase)
        for key in ("- hasil:", "tinjauan", "body", "APPROVE", "REQUEST_CHANGES"):
            self.assertIn(key, gerbang)
        self.assertIn("<!-- sdlc:triase -->", triase)
        self.assertIn("<!-- sdlc:gerbang:", gerbang)


if __name__ == "__main__":
    unittest.main()
