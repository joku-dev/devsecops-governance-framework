#!/usr/bin/env python3
"""Exercise the PDF path filter with real Pandoc; no rendered fixture is normative."""

import json
from pathlib import Path
import subprocess
import unittest


FILTER = Path(__file__).resolve().parents[1] / "filters/pdf-inline-paths.lua"


def convert(text, target="latex", attributes=None, filtered=True):
    document = json.loads(subprocess.run(
        ["pandoc", "--from=markdown", "--to=json"], input="", text=True,
        capture_output=True, check=True,
    ).stdout)
    document["blocks"] = [{"t": "Para", "c": [{"t": "Code", "c": [
        attributes or ["", [], []], text,
    ]}]}]
    command = ["pandoc", "--from=json", f"--to={target}"]
    if filtered:
        command.append(f"--lua-filter={FILTER}")
    return subprocess.run(command, input=json.dumps(document), text=True,
                          capture_output=True, check=True).stdout.strip()


class PDFInlinePathTests(unittest.TestCase):
    def test_long_catalog_path_breaks_without_visible_added_characters(self):
        self.assertEqual(convert("model/requirements/governance-requirement-catalog.yaml"),
                         r"\texttt{model/\allowbreak{}requirements/\allowbreak{}governance-\allowbreak{}requirement-\allowbreak{}catalog.\allowbreak{}yaml}")

    def test_special_characters_cannot_become_latex_commands(self):
        self.assertEqual(convert(r"/\input{secret}%&$#_^~"),
                         r"\texttt{/\allowbreak{}\textbackslash{}\allowbreak{}input\{secret\}\%\&\$\#\_\allowbreak{}\textasciicircum{}\textasciitilde{}}")
        self.assertEqual(convert("mödel/Änderungen.yaml"),
                         r"\texttt{mödel/\allowbreak{}Änderungen.\allowbreak{}yaml}")
        self.assertEqual(convert(r"C:\model\test_file.yaml"),
                         r"\texttt{C:\textbackslash{}\allowbreak{}model\textbackslash{}\allowbreak{}test\_\allowbreak{}file.\allowbreak{}yaml}")

    def test_non_paths_whitespace_and_attributed_code_keep_writer_behavior(self):
        for text, attributes in [
            ("ordinary-code.yaml", None), ("/path with space", None),
            ("model/file.yaml", ["anchor", [], []]),
            ("model/file.yaml", ["", ["language"], []]),
            ("model/file.yaml", ["", [], [["key", "value"]]]),
        ]:
            with self.subTest(text=text, attributes=attributes):
                self.assertEqual(convert(text, attributes=attributes),
                                 convert(text, attributes=attributes, filtered=False))

    def test_other_writers_keep_their_unchanged_output(self):
        for target in ("html5", "json"):
            with self.subTest(target=target):
                self.assertEqual(convert("model/a_file.yaml", target=target),
                                 convert("model/a_file.yaml", target=target, filtered=False))


if __name__ == "__main__":
    unittest.main()
