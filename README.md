# PII Protection Mini Prototype

A small local demo showing the recommended PII protection pipeline from the report in action:
detect → redact → send to LLM → rehydrate. The left panel is a normal chat; the right panel shows
each step of the pipeline as it happens, in real time.

Everything runs locally. No data leaves your machine at any point: PII detection runs in-process
(Presidio + spaCy), and the LLM is a local Ollama model reachable only at `localhost:11434`.

## What it uses

- **Detection**: Presidio, backed by `en_core_web_trf`, with custom recognizers for phone numbers
  and Portuguese tax IDs (NIF). This is the configuration the report recommends as the strongest
  tested option.
- **LLM**: `llama3.2:3b`, running locally via Ollama.
- **Backend**: FastAPI, one endpoint (`/chat`) that runs the full pipeline and returns every step.
- **Frontend**: a single static HTML page, no build step, no framework.

## Requirements

- Python 3.10+
- [Ollama](https://ollama.com/download) installed
- ~2GB free disk space for the `en_core_web_trf` model

## Setup

**1. Install Ollama and pull the model** (skip if already done):

```bash
ollama pull llama3.2:3b
```

**2. Create a folder and add the two project files** (`app.py` and `index.html`, provided
alongside this README):

```bash
mkdir -p pii-prototype
cd pii-prototype
# place app.py and index.html here
```

**3. Install Python dependencies:**

```bash
pip install fastapi uvicorn presidio-analyzer presidio-anonymizer spacy ollama
```

**4. Download the spaCy model** (this is a larger download, transformer-based, give it a few
minutes):

```bash
python -m spacy download en_core_web_trf
```

## Running it

**Start Ollama's server** (leave this running in its own terminal tab):

```bash
ollama serve
```

**Start the backend** (in a second terminal tab, from inside the `pii-prototype` folder):

```bash
uvicorn app:app --reload --port 8000
```

Confirm it's up by visiting `http://localhost:8000/` in a browser — you should see:
```json
{"status": "PII prototype backend running locally"}
```

**Open the frontend:**

```bash
open index.html
```

(On Windows: just double-click `index.html`, or open it via your browser's File > Open.)

## Using it

Type a message containing some fake personal information, for example:

> Hi, my name is Tomas Silva, my email is tomas@example.com, call me at 912 345 678

Watch the right-hand panel populate as the pipeline runs:

1. **Detection** — which entities were found, their type, and confidence score
2. **Redacted** — the placeholder-substituted text that's actually sent to the LLM
3. **LLM response** — what the model replies with, having never seen the real values
4. **Rehydrated** — the final response with placeholders swapped back for real values
5. **Mapping table** — the local-only lookup between placeholders and real values, never sent
   anywhere

## Troubleshooting

- **"Error: could not reach backend"** — make sure `uvicorn` is still running on port 8000.
- **Ollama connection errors** — make sure `ollama serve` is running in a separate terminal.
- **spaCy model not found** — re-run `python -m spacy download en_core_web_trf` and confirm it
  completes without errors.
- **Port 8000 already in use** — run `uvicorn app:app --reload --port 8001` instead, and update
  `API_URL` at the top of the `<script>` block in `index.html` to match.