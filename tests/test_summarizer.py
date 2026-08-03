from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pymupdf
from google.genai import errors

from summarizer import (
    ApiRequestError,
    CompilationError,
    InputFileError,
    OutputValidationError,
    Settings,
    Summarizer,
    atomic_write,
    clean_latex_body,
    compile_latex,
    latex_escape,
)


class FakeModels:
    def __init__(self, tokens: int = 120, text: str = r"\chapter{Titolo} Testo") -> None:
        self.tokens = tokens
        self.text = text

    def count_tokens(self, **_kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(total_tokens=self.tokens)

    def generate_content(self, **_kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(text=self.text)


class FailingModels(FakeModels):
    def count_tokens(self, **_kwargs: object) -> SimpleNamespace:
        raise errors.APIError(429, {"message": "quota exhausted"})


class OfflineModels(FakeModels):
    def count_tokens(self, **_kwargs: object) -> SimpleNamespace:
        raise httpx.ConnectError("offline")


class FakeClient:
    def __init__(self, models: FakeModels) -> None:
        self.models = models

    def __enter__(self) -> FakeClient:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def create_pdf(path: Path, text: str = "Titolo\nContenuto di prova") -> None:
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((72, 72), text)
        document.save(path)


class SettingsTests(unittest.TestCase):
    def test_from_env_deduplicates_keys_and_reads_model(self) -> None:
        environment = {"GEMINI_API_KEYS": " first,second, first ", "GEMINI_MODEL": "model-x"}
        with patch.dict(os.environ, environment, clear=True):
            settings = Settings.from_env()
        self.assertEqual(settings.api_keys, ("first", "second"))
        self.assertEqual(settings.model, "model-x")


class LatexTests(unittest.TestCase):
    def test_escape_plain_text(self) -> None:
        self.assertEqual(latex_escape("A&B_1"), r"A\&B\_1")

    def test_clean_fenced_full_document(self) -> None:
        raw = r"""```latex
\documentclass{article}
\begin{document}
\maketitle
\chapter{Uno}
Testo
\end{document}
```"""
        self.assertEqual(clean_latex_body(raw), "\\chapter{Uno}\nTesto")

    def test_rejects_external_file_commands(self) -> None:
        with self.assertRaises(OutputValidationError):
            clean_latex_body(r"\input{/etc/passwd}")

    def test_rejects_unmatched_document_end(self) -> None:
        with self.assertRaises(OutputValidationError):
            clean_latex_body(r"Testo\end{document}")

    def test_atomic_write_replaces_content(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.tex"
            path.write_text("old", encoding="utf-8")
            atomic_write(path, "new")
            self.assertEqual(path.read_text(encoding="utf-8"), "new")
            self.assertEqual(list(path.parent.glob(".result.tex.*")), [])


class SummarizerTests(unittest.TestCase):
    def test_process_extracts_real_pdf_and_writes_only_tex(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "lezione.pdf"
            output = root / "output"
            create_pdf(source)

            with patch("summarizer.genai.Client", return_value=FakeClient(FakeModels())):
                result = Summarizer(Settings(api_keys=("key",))).process(source, output)

            self.assertEqual(result.pages, 1)
            self.assertEqual(result.input_tokens, 120)
            self.assertEqual(result.api_calls, 2)
            self.assertEqual([path.name for path in output.iterdir()], ["lezione_riassunto.tex"])
            latex = result.tex_path.read_text(encoding="utf-8")
            self.assertIn(r"\documentclass", latex)
            self.assertIn(r"\chapter{Titolo}", latex)

    def test_process_with_agy_uses_isolated_source_file(self) -> None:
        def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            work_dir = Path(str(kwargs["cwd"]))
            self.assertIn("Contenuto di prova", (work_dir / "source.md").read_text())
            self.assertIn("--sandbox", command)
            self.assertIn("--new-project", command)
            return subprocess.CompletedProcess(command, 0, r"\chapter{Titolo} Testo", "")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "lezione.pdf"
            create_pdf(source)
            settings = Settings(model="gemini-3.6-flash-high", backend="agy")
            with (
                patch("summarizer.find_agy", return_value="/usr/local/bin/agy"),
                patch("summarizer.subprocess.run", side_effect=fake_run),
            ):
                result = Summarizer(settings).process(source, root / "out")

        self.assertEqual(result.input_tokens, 0)
        self.assertEqual(result.api_calls, 1)

    def test_rotates_after_rate_limit(self) -> None:
        clients = [FakeClient(FailingModels()), FakeClient(FakeModels())]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "lezione.pdf"
            create_pdf(source)
            with patch("summarizer.genai.Client", side_effect=clients):
                result = Summarizer(Settings(api_keys=("first", "second"))).process(
                    source, root / "out"
                )
        self.assertEqual(result.api_calls, 3)

    def test_rejects_document_over_token_limit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "lezione.pdf"
            create_pdf(source)
            settings = Settings(api_keys=("key",), max_input_tokens=10)
            with (
                patch("summarizer.genai.Client", return_value=FakeClient(FakeModels(tokens=11))),
                self.assertRaises(InputFileError),
            ):
                Summarizer(settings).process(source, root / "out")

    def test_requires_api_key(self) -> None:
        with self.assertRaises(ApiRequestError):
            Summarizer(Settings())._generate("document", "title")

    def test_translates_network_failure(self) -> None:
        with (
            patch("summarizer.genai.Client", return_value=FakeClient(OfflineModels())),
            self.assertRaises(ApiRequestError),
        ):
            Summarizer(Settings(api_keys=("key",)))._generate("document", "title")

    def test_compile_reports_missing_compiler(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tex_path = Path(directory) / "result.tex"
            tex_path.write_text(r"\documentclass{article}\begin{document}x\end{document}")
            with (
                patch("summarizer.shutil.which", return_value=None),
                self.assertRaises(CompilationError),
            ):
                compile_latex(tex_path)


if __name__ == "__main__":
    unittest.main()
