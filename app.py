"""
PII Protection Mini Prototype -- backend.

Reuses the exact PresidioDetectorTRF class validated in Problem 1
(Presidio + en_core_web_trf + custom NIF/phone recognizers, our
recommended winning configuration), and the same numbered-placeholder
mask/rehydrate pattern used throughout Problem 1's regex and NER demos.

Runs entirely locally: Presidio/spaCy run in-process, Ollama is called
over localhost only.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import ollama

from presidio_analyzer import AnalyzerEngine, PatternRecognizer, Pattern
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class PresidioDetectorTRF:
    """
    Same as PresidioDetector, but backed by en_core_web_trf
    (transformer-based spaCy model) instead of en_core_web_lg.
    """

    def __init__(self, language: str = "en"):
        provider = NlpEngineProvider(nlp_configuration={
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": "en_core_web_trf"}],
        })
        nlp_engine = provider.create_engine()
        self.analyzer = AnalyzerEngine(nlp_engine=nlp_engine)
        self.anonymizer = AnonymizerEngine()
        self.language = language
        self._add_custom_recognizers()

    def _add_custom_recognizers(self):
        nif_pattern = Pattern(name="nif_pattern", regex=r"\b[1-3]\d{8}\b", score=0.75)
        nif_recognizer = PatternRecognizer(
            supported_entity="NIF",
            patterns=[nif_pattern],
            context=["nif", "tax id", "contribuinte"],
        )
        self.analyzer.registry.add_recognizer(nif_recognizer)

        phone_pattern = Pattern(
            name="pt_phone_pattern",
            regex=r"\b(?:\+351\s?)?9\d{2}[\s.-]?\d{3}[\s.-]?\d{3}\b",
            score=0.85,
        )
        phone_recognizer = PatternRecognizer(
            supported_entity="PHONE_NUMBER",
            patterns=[phone_pattern],
            context=["phone", "call", "mobile", "telemóvel", "contacto"],
        )
        self.analyzer.registry.add_recognizer(phone_recognizer)

    def detect(self, text: str, score_threshold: float = 0.5):
        results = self.analyzer.analyze(text=text, language=self.language)
        return [r for r in results if r.score >= score_threshold]

    def anonymize(self, text: str, results, mode: str = "placeholder") -> str:
        if mode == "placeholder":
            operators = {"DEFAULT": OperatorConfig("replace", {"new_value": None})}
        else:
            operators = {}
        return self.anonymizer.anonymize(text=text, analyzer_results=results, operators=operators).text


def mask_pii(text: str, results, mode: str = "placeholder"):
    mapping = {}
    counters = {}
    result_parts = []
    last_idx = 0
    sorted_results = sorted(results, key=lambda r: r.start)

    for r in sorted_results:
        result_parts.append(text[last_idx:r.start])
        entity_type = r.entity_type
        counters[entity_type] = counters.get(entity_type, 0) + 1
        if mode == "placeholder":
            token = f"[{entity_type}_{counters[entity_type]}]"
            mapping[token] = text[r.start:r.end]
            result_parts.append(token)
        last_idx = r.end

    result_parts.append(text[last_idx:])
    return "".join(result_parts), mapping


def rehydrate(text: str, mapping: dict) -> str:
    for token, original in mapping.items():
        text = text.replace(token, original)
    return text


detector = PresidioDetectorTRF()


class ChatRequest(BaseModel):
    message: str


@app.post("/chat")
def chat(req: ChatRequest):
    steps = []

    # Step 1: detect
    results = detector.detect(req.message)
    steps.append({
        "step": "detect",
        "label": "PII Detection (Presidio + en_core_web_trf)",
        "detail": [
            {"type": r.entity_type, "text": req.message[r.start:r.end], "score": round(r.score, 2)}
            for r in results
        ],
    })

    # Step 2: redact
    redacted, mapping = mask_pii(req.message, results)
    steps.append({
        "step": "redact",
        "label": "Redacted (this is what gets sent to the LLM)",
        "detail": redacted,
    })

    # Step 3: send to LLM (localhost only)
    CHATBOT_SYSTEM_PROMPT = (
        "You are a helpful assistant. Some messages may contain tokens like "
        "[PERSON_1], [PHONE_NUMBER_1], or [ORGANIZATION_1]. These are placeholders "
        "for real information the user provided (a name, phone number, company, etc.) "
        "that has been redacted before reaching you for privacy reasons. Treat each "
        "placeholder as if you know the user actually gave you that piece of information, "
        "and respond naturally. If asked to repeat, confirm, or refer to that "
        "information, refer to it using the exact placeholder token (e.g. say "
        "'[PERSON_1]'), do not claim you don't have the information."
    )
    response = ollama.chat(
        model="llama3.2:3b",
        messages=[
            {"role": "system", "content": CHATBOT_SYSTEM_PROMPT},
            {"role": "user", "content": redacted},
        ],
    )
    llm_output = response["message"]["content"]
    steps.append({
        "step": "llm",
        "label": "LLM sees only redacted text, responds",
        "detail": llm_output,
    })

    # Step 4: rehydrate
    final_response = rehydrate(llm_output, mapping)
    steps.append({
        "step": "rehydrate",
        "label": "Rehydrated (placeholders swapped back for the user)",
        "detail": final_response,
    })

    steps.append({
        "step": "mapping",
        "label": "Mapping table (kept local, never sent anywhere)",
        "detail": mapping,
    })

    return {"steps": steps, "final_response": final_response}


@app.get("/")
def root():
    return {"status": "PII prototype backend running locally"}