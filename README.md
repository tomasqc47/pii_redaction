# PII Redaction Module

A small (made in less than a day), reusable Python module for detecting and redacting personally identifiable information
(PII) from text before it reaches an LLM, then rehydrating an LLM's response back to natural
language afterward. Built once, reused wherever text needs to cross an AI boundary safely — a
chat prototype and a live presentation-grading tool in this portfolio both use it unchanged.

## Context

This started as a take-home technical exercise comparing PII detection approaches (regex-only,
smaller NER models, and this configuration) against real test cases. This module packages the
winning configuration as a reusable component rather than something rebuilt per project.

## What it does

1. **Detect** — runs Presidio (backed by `en_core_web_trf`, the transformer spaCy model) over a
   block of text, plus two custom recognizers for entity types Presidio doesn't cover out of the
   box: phone numbers and Portuguese tax IDs (NIF).
2. **Redact** — replaces each detected entity with a numbered placeholder (`[PERSON_1]`,
   `[PHONE_NUMBER_1]`, `[NIF_1]`), and keeps a local mapping from placeholder back to the
   original value. Only the redacted text is safe to send onward.
3. **Rehydrate** — given any text containing those placeholder tokens (e.g. an LLM's response),
   swaps them back for the real values. The mapping never leaves the local process.

## API

```python
from pii_redactor import redact_transcript, rehydrate, get_detector

# Detect + redact a full transcript (list of {"text": ..., ...} chunks)
result = redact_transcript(chunks)
# result = {
#   "original_transcript": "...",
#   "redacted_transcript": "...",   # safe to send to an LLM
#   "entities_found": [{"type": "PERSON", "text": "...", "score": 0.85}, ...],
#   "mapping": {"[PERSON_1]": "..."},  # local only, never send this
# }

# Later, rehydrate an LLM's response using that mapping
final_text = rehydrate(llm_output, result["mapping"])
```

`redact_transcript` operates on the **full joined text**, not chunk-by-chunk — an entity split
across a chunk boundary (e.g. a name spoken across two transcription segments) is still caught
correctly this way. The underlying detector (`get_detector()`) is a lazy singleton, since loading
`en_core_web_trf` is slow — it's loaded once and reused across calls.

## Requirements

- Python 3.10+
- ~2GB free disk space for the `en_core_web_trf` model

```bash
pip install presidio-analyzer presidio-anonymizer spacy
python -m spacy download en_core_web_trf
```

## Why `en_core_web_trf` over the default

Presidio's default NER backend (`en_core_web_lg`) is faster and lighter, but less accurate on
entity boundaries and less reliable on non-standard phrasing. The transformer model
(`en_core_web_trf`) trades startup time and memory for materially better detection — worth it
here since this runs once per session, not per token.

## Custom recognizers

Presidio doesn't ship phone number or Portuguese NIF detection by default:

```python
nif_pattern = Pattern(name="nif_pattern", regex=r"\b[1-3]\d{8}\b", score=0.75)
phone_pattern = Pattern(name="pt_phone_pattern",
                         regex=r"\b(?:\+351\s?)?9\d{2}[\s.-]?\d{3}[\s.-]?\d{3}\b", score=0.85)
```

Both are registered as `PatternRecognizer`s with context keywords (`"nif"`, `"tax id"`, `"phone"`,
`"telemóvel"`, etc.) to improve match confidence when those words appear nearby.
