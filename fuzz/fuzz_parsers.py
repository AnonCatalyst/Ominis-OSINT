"""Atheris fuzz target for pure URL, filename and page-validation parsers.

The target never opens network connections or writes files; it fuzzes the
input-handling helpers that turn untrusted search results and page text into
report names, canonical URLs and soft-404 decisions.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running as ``python fuzz/fuzz_parsers.py`` from the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import atheris

with atheris.instrument_imports():
    from ominis_src import report, url_normalizer, validation


def TestOneInput(data: bytes) -> None:
    fdp = atheris.FuzzedDataProvider(data)
    text = fdp.ConsumeUnicodeNoSurrogates(fdp.ConsumeIntInRange(0, 4096))
    suffix = fdp.ConsumeString(fdp.ConsumeIntInRange(0, 24))
    status = fdp.ConsumeIntInRange(0, 600)
    embedded = fdp.ConsumeBool()
    username = fdp.ConsumeUnicodeNoSurrogates(fdp.ConsumeIntInRange(0, 64))

    url_normalizer.normalize_url(text)
    url_normalizer.canonical_key(text)
    report.slug(text)
    report.results_path("Results", text, suffix)
    validation.soft_404_reason(
        status,
        text[:512],
        text,
        embedded_missing=embedded,
        raw_head=text[:1024],
        username=username,
    )
    validation.is_blocked(status, text.lower(), text[:512].lower())


if __name__ == "__main__":
    atheris.Setup(sys.argv, TestOneInput)
    atheris.Fuzz()
