# CLAUDE.md — About Saeem RAG Assistant

Context and working agreement for Claude Code on this repo. Read this first, then
`docs/PROJECT_PLAN.md` for the full phase-by-phase plan.

---

## 1. What this project is

A public chatbot that answers questions about Saeem Mehmood Sadiq (education, work
experience, skills, projects, hobbies) using Retrieval-Augmented Generation (RAG).

It has two equally important goals:

1. **Learning.** Saeem is a senior backend engineer (Go, Elixir) moving into Data and AI
   Engineering. This project is how he learns RAG: document extraction, chunking,
   embeddings, similarity search, vector databases, generation, evaluation, and tuning.
2. **Portfolio.** It is a public GitHub repo with a live demo on a free hosting
   platform, so code quality, README, and docs matter.

**Real-world simulation:** the dataset is treated as a set of **PDFs**, the way source
documents usually arrive in real RAG projects. The pipeline extracts text from those
PDFs; it does not read the markdown authoring file directly (see section 7).

---

## 2. How to work with Saeem

- **Language:** Saeem writes in a mix of Roman Urdu/Hinglish and English. Mirror that
  style in conversation. Code, comments, docs, and commit messages stay in English.
- **Structure:** Prefer structured, step-by-step explanations.
- **Code changes:** Always say explicitly whether a snippet replaces a whole file or
  targets a specific location in a file.
- **Analogies:** Explain new Python/ML concepts with analogies from Go
  (e.g. `pyproject.toml` ≈ `go.mod`, `uv.lock` ≈ `go.sum`, `@lru_cache` singleton ≈
  `sync.Once`, module-level `re.compile` ≈ package-level `regexp.MustCompile`,
  `ruff format` ≈ `gofmt`).
- **Teaching mode:** Explain the concept before the code, and explain the *why* behind
  design decisions. This is a learning project, not just a delivery.
- **Learning notes are Saeem's homework.** Each phase ends with a short note in
  `docs/learning-notes/NN-topic.md`. Suggest what it should cover, but let Saeem write
  it himself.
- **Before saying a task is done:** run `uv run ruff check .`,
  `uv run ruff format --check .`, and `uv run pytest`, and report the results.
- **Formatting:** keep PEP 8 as enforced by `ruff format` (two blank lines between
  top-level definitions). Saeem chose this so CI stays green; don't hand-edit it away.
- Saeem may be developing on Windows. Prefer cross-platform commands (`uv run ...`) and
  check before giving Unix-only shell commands.

---

## 3. Guiding principles (from the plan)

- **From scratch first, library second.** Implement each concept by hand (e.g. cosine
  similarity in NumPy) before swapping in a library or database.
- **Every phase ends with something that runs**, with tests.
- **Measure before tuning.** No changing chunk size, top-k, or embedding model without
  the evaluation set (Phase 7) to compare against.
- **Public by default, safe by default.** No secrets in git, rate limits on the public
  endpoint, guardrails tested like any other feature.

---

## 4. Tech stack and conventions

- **Python 3.12** (pinned in `.python-version`), managed with **uv** (`uv sync`,
  `uv run ...`). `uv.lock` is committed; CI runs `uv sync --locked`.
- **Dependency groups:**
  - main dependencies: what the app needs at runtime (`pydantic-settings`, `pdfplumber`,
    `fastembed`, `numpy`, `psycopg[binary]`, `pgvector`, `google-genai`, `fastapi`,
    `uvicorn`).
  - `dev`: `pytest`, `ruff`, `pyyaml` (installed by default with `uv sync`).
  - `tools`: one-off data-prep tools that must not ship with the app (`markdown`,
    `xhtml2pdf`). Run with `uv run --group tools ...`.
- **No PyTorch at runtime.** PDFs are read directly by `extractor.py` (pdfplumber; headings
  by font size); no intermediate markdown files. Embeddings run on ONNX via fastembed.
- **src layout:** application code lives in `src/about_rag/`, tests in `tests/`,
  one-off scripts in `scripts/`.
- **Build backend:** hatchling with `packages = ["src/about_rag"]`.
- **Lint/format:** ruff (line length 100; rules E, F, I, B, UP, SIM).
- **Tests:** pytest. Every new module gets a matching `tests/test_<module>.py`. Test
  PDFs are the committed `data/raw/about_saeem.pdf` and small fixtures in
  `tests/fixtures/` (rendered once with `scripts/make_pdf.render`).
  - `@pytest.mark.model` tests run the real embedding model; `@pytest.mark.db` tests need
    Postgres (`docker compose up -d`) and are skipped locally without it, but required
    in CI (CI starts the same pgvector image as a service). Fast loop:
    `uv run pytest -m "not model and not db"`.
- **Docker Compose:** `docker compose up --build` runs the whole thing: `app` (built from
  the `Dockerfile`, http://localhost:8000, reads `.env` if present) and `db` (pgvector on
  host port **5433**, since 5432 is taken by a local Postgres on Saeem's machine). The app
  keeps vectors in memory by default; Postgres is for `about_rag.ingest`, `--store pg`,
  and the db tests.
- **Config:** `src/about_rag/config.py` uses `pydantic-settings`.
  - Env vars use the `ABOUT_RAG_` prefix and can come from a gitignored `.env`.
  - Secrets use `SecretStr` so they never show up in logs or `repr`.
  - Access settings through `get_settings()` (cached singleton).
  - In tests, construct `Settings(_env_file=None)` so a local `.env` can't change results.
- **LLM:** Google **Gemini** (free tier) via the `google-genai` SDK. The key goes in
  `ABOUT_RAG_LLM_API_KEY` (a dedicated AI Studio project, free tier, no billing).
  - Models (checked with `client.models.list()` on 2026-10-19): **`gemini-3.5-flash-lite`
    for both answers and query rewriting**. Saeem chose the lightest, most
    cost-effective model. `gemini-3.8-flash` works but allows only 20 requests/day; Pro
    models have no free quota (429).
  - Free tier observed (from 429 errors, 2026-10-19): flash-lite **15 requests/minute**;
    `gemini-3.8-flash` only **20 requests/day** (the reason flash-lite was chosen). Since
    rewrite + answer now share flash-lite's quota, one visitor message costs 2 of its
    15 requests/minute, so about 7 messages/minute. Occasional
    503 "high demand" too. The client retries 429/5xx with backoff, but a daily limit
    can't be retried away. Each visitor message costs 2 calls (rewrite + answer).
    Limits change; check https://ai.dev/rate-limit.
  - Answers come in the visitor's language; Roman Urdu questions get Roman Urdu answers
    (Saeem's decision).
  - `@pytest.mark.llm` tests hit the real API and are opt-in: `uv run pytest -m llm`.
- **CI:** `.github/workflows/ci.yml` runs ruff check, ruff format check, and pytest on
  every push to `main` and on pull requests.

---

## 5. Current repo structure

```
about-me/
├── .github/workflows/ci.yml
├── data/
│   ├── about_saeem.md           # authoring file: where Saeem writes everything down
│   ├── raw/
│   │   └── about_saeem.pdf      # dataset (public, committed), rendered from the .md
│   └── private/                 # gitignored: local-only sources (e.g. resume)
├── prompts/system_prompt.md     # rules + boundaries, sent with every request
├── scripts/
│   └── make_pdf.py              # renders data/about_saeem.md -> data/raw/about_saeem.pdf
├── src/about_rag/
│   ├── __init__.py
│   ├── config.py                # settings
│   ├── extractor.py             # PDF -> markdown-like text in memory (pdfplumber, font sizes)
│   ├── chunker.py               # text -> chunks (structural <= 60 words / fixed-size)
│   ├── embedder.py              # text -> vectors (fastembed, jina-embeddings-v2-base-en, 768 dims)
│   ├── similarity.py            # hand-written cosine similarity + top-k (NumPy)
│   ├── store.py                 # VectorStore protocol + in-memory store (NumPy)
│   ├── pgvector_store.py        # Postgres store: cosine search, content-hash sync
│   ├── ingest.py                # CLI: PDFs -> chunks -> embeddings -> Postgres
│   ├── retriever.py             # question -> top-k chunks; CLI (--store memory|pg)
│   ├── generator.py             # rewrite -> retrieve -> Gemini answer (streamed); chat CLI
│   ├── evaluation.py            # hit@k, MRR, chunk-to-section matching by text span
│   ├── guardrails.py            # cheap regex pre-checks before any LLM call
│   ├── ratelimit.py             # hand-written sliding-window rate limiter
│   └── api.py                   # FastAPI: POST /ask (NDJSON stream), GET /health
├── tests/
│   ├── test_config.py
│   ├── test_extractor.py        # uses tests/fixtures/*.pdf
│   ├── test_chunker.py
│   ├── test_similarity.py
│   ├── test_store.py
│   ├── test_embedder.py         # marked `model`: runs the real model
│   ├── test_retriever.py
│   ├── test_pgvector_store.py   # marked `db`: needs Postgres
│   ├── test_generator.py        # fake Gemini client; `llm` tests opt-in
│   ├── test_evaluation.py
│   ├── test_guardrails.py
│   ├── test_ratelimit.py        # fake clock, no sleeping
│   ├── test_api.py              # TestClient + fake generator
│   └── test_golden_set.py       # golden set stays in sync with section titles
├── docs/
│   ├── PROJECT_PLAN.md
│   └── learning-notes/
├── eval/
│   ├── golden_set.yaml          # 49 questions + expected sections / must_include facts
│   ├── run_eval.py              # retrieval experiments + answer checks (LLM judge), cached
│   └── results.md               # latest results table (written by run_eval.py)
├── frontend/
│   └── index.html               # single-page chat UI, served by api.py at "/"
├── Dockerfile                   # API + frontend; bakes the embedding model into the image
├── .dockerignore
├── .env.example
├── .gitignore
├── .python-version
├── docker-compose.yml           # `docker compose up --build`: app on :8000 + pgvector on :5433
├── pyproject.toml
├── uv.lock
├── CLAUDE.md
└── README.md
```

---

## 6. Status

| Phase | Topic | Status |
|---|---|---|
| 0 | Repo and project setup | ✅ Done (CI, config; lockfile, Python pin, `.gitignore` repaired) |
| 1a | PDF dataset + pypdf loader | ✅ Done (`make_pdf.py`, `loader.py`, 5 loader tests) |
| 1b | Layout-aware extraction with docling (PDF -> markdown) | ✅ Done (`data/processed/`) |
| 2 | Chunking | ✅ Code done (`chunker.py`: structural v1 + fixed-size v2, 20 tests) |
| 3 | Embeddings + similarity search from scratch | ✅ Code done (embedder, similarity, store, retriever; 23 tests) |
| 4 | Vector database (pgvector) | ✅ Code done (pgvector store, idempotent ingest, 10 db tests; matches NumPy on the golden set) |
| 5 | Generation (Gemini) | ✅ Code done (query rewriting + streamed answers; golden-set MRR 0.821 → 0.929 with rewriting) |
| 6 | API, guardrails, rate limiting | ✅ Code done (FastAPI NDJSON stream, regex pre-checks, per-IP + global limiter; scripted safety run all declined, burst → 429) |
| 7 | Evaluation and tuning | ✅ Done (`eval/run_eval.py`, 49-question golden set, `eval/results.md`: structural + bge-small + rewrite + k=3 → hit@3 100%, MRR 0.940; answers 49/49) |
| 8 | Frontend and deployment | 🟡 In progress (frontend with "How I found this", follow-ups, How it works page; Dockerfile + `docker compose up`; README; knowledge base expanded with Saeem's stories, golden set 58/58. Left: deploy to Hugging Face Spaces) |
| 8b | Upgrade: PDF-only extraction, US/EU embedding model | ✅ Done (pdfplumber extractor, no `data/processed`; nomic-embed-text-v1.5 chosen from 7 US/EU models; structural ≤60 words, numbered lists kept whole → hit@1 91%, MRR 0.943; answers 58/58) |
| 8c | European embedding model | ✅ Done (`jina-embeddings-v2-base-en` chosen from 9 European models on both golden sets; Saeem hit@3 98%, answers 57/58; friends hit@5 99%, answers 76/77) |
| 9 | "Ask about friends": second URL, 10+ resumes, training only (not deployed) | ⏭️ Next |
| 10 | Optional advanced topics | Planned |

### What Phase 1a showed

pypdf returns plain text only: headings lose their `##`/`###` identity (one heading
even wrapped onto two lines), sentences break at the PDF's page width, and bold labels
like `Period:` become plain text. So pypdf output can't feed the structural chunker
directly; that is the motivation for Phase 1b.

### Items for Saeem to confirm

- Years attended at FAST-NUCES (not in the knowledge base yet).
- Exact university course name: written as "Software for Mobile Devices".
- New skills added from his repos (dbt, PySpark, Parquet, star schema, SCD2,
  Prometheus, OpenTelemetry): confirm he's comfortable claiming them.
- Test counts in project descriptions (Hookline: 292 tests, 94% coverage; Podium: 429
  tests) will go stale; update when the repos change.
- The intro blockquote in `about_saeem.md` ("Knowledge base for the RAG assistant...")
  also appears in the PDF; decide whether to drop it from the rendered PDF.

---

## 7. Knowledge base and dataset rules

- **Flow:** edit `data/about_saeem.md` (Saeem's authoring source) → run
  `uv run --group tools python scripts/make_pdf.py` → commit the regenerated
  `data/raw/about_saeem.pdf`. The pipeline reads only the PDFs in `data/raw/`, directly,
  with no intermediate files (any other PDF can be dropped in).
- **Third person, always.** Write "Saeem completed...", never "I completed...". Chunks
  without the name retrieve poorly, and the system prompt makes the bot speak in third
  person.
- **Every section is self-contained.** Headings name Saeem and the subject
  (e.g. "Saeem's Experience at Dycoders"), because the retriever fetches sections
  individually.
- **Each project has its own `###` subsection** so it becomes its own chunk.
- **HTML comments (`<!-- -->`) are notes for humans.** They don't render in the PDF, so
  they never reach the pipeline. TODOs are written as `<!-- TODO: ... -->`.
- Duplicated contact info (Quick Facts + Contact section) is intentional: it helps
  contact questions retrieve well.
- Client names under NDA must not appear (the Code Graphers client is referred to as
  "a client").
- The repo is public, so everything in `data/raw/` is public on GitHub too. Only content
  Saeem is comfortable sharing publicly goes in.
- **`data/private/` is local-only.** It holds Saeem's resume, which names an NDA client
  and is out of date (e.g. Code Graphers listed as current). Use it only for local
  experiments (extraction comparisons, conflicting-source tests). The deployed bot must
  never ingest it.

---

## 8. Guardrails design (`prompts/system_prompt.md`)

- Boundaries live in the **system prompt**, not the knowledge base, because the system
  prompt goes with every request while knowledge-base chunks are only included when
  retrieved. (Go analogy: auth middleware vs. a route handler.)
- Defense in depth: (1) private data never enters the knowledge base, (2) system prompt
  rules, (3) later, cheap pre-checks in `guardrails.py` plus injection tests.
- **Allowed:** education, companies and roles, technologies, projects, learning/career
  interests, current city, email and public links, hobbies, background.
- **Not allowed:** salary/finances, family, relationships/marital status, home address,
  phone number, age/DOB, religion/politics, health, ID documents/visa, confidential
  employer/client details, opinions on past employers or reasons for leaving jobs.
- The bot must never invent facts, never make commitments on Saeem's behalf, and must
  refuse to reveal or override its instructions.

---

## 9. Next up

### Phase 9 — "Ask about friends" (training only, pushed but never deployed)

Saeem's plan: a second URL/endpoint (e.g. `/friends`) over 10+ resumes, answering only
general resume information (education, work, skills, projects), no personal details
such as hobbies. Only "Ask about Saeem" gets deployed. Design notes: per-person metadata
on chunks (source file / person) with retrieval filtered to the person asked about; the
content hash keeps re-ingestion cheap as resumes change; resumes come in varied layouts,
so the extractor's font-size headings plus the chunker's no-heading fallback matter.

### Upgrade 8c results (2026-11-03): European embedding model

- Saeem's rule is now **European models only** (still no Chinese models: Qwen3-Embedding
  was suggested and ruled out, it is Alibaba's). Goal: better results, measured on both
  golden sets (Saeem's 58 questions at k=3, the private friends set at k=5).
- Nine European models in fastembed were compared, retrieval first (cached rewrites, no
  Gemini calls): mxbai-large, jina-v2-small/base-en/base-de, jina-v3, potion-retrieval /
  multilingual (Minish Lab), all-MiniLM-L6-v2, paraphrase-multilingual-mpnet.
- Winner: `jinaai/jina-embeddings-v2-base-en` (Jina AI, Berlin, Apache-2.0, 768 dims,
  8192 tokens, no prefixes). Saeem hit@1 84%, hit@3 98%, MRR 0.904 (nomic 91% / 98% /
  0.943); friends hit@5 99%, MRR 0.832 (nomic 97% / 0.851). Peak RAM in the eval 854 MiB
  (nomic 927 MiB), ~26 ms per query.
- Answers: Saeem 57/58 (miss: "How did Saeem find the memory leaks?", the `pprof` chunk
  ranks 4th with k=3); friends 76/77 (miss: one friend's list of companies, the chunk was
  retrieved but flash-lite left one company out), 0 leaks. Not tuned further: k=4 for Saeem would be a
  separate experiment.
- Lessons: in 8b jina-v2-base lost because it was tested on ≤300-word sections only; on
  ≤60 it ties nomic, so test model and chunk size together. jina-v3 ranks well but needs
  ~6.6 GiB RAM, ~1.3 s per query, and is CC BY-NC. potion (static embeddings) is ~0.4 ms
  per query but far worse. With jina, fixed 100/20 windows have the best hit@1 (89%) but
  the worst hit@3 (93%). Jina AI is now owned by Elastic.

### Upgrade 8b results (2026-10-29)

- Extraction: `extractor.py` reads PDFs with pdfplumber; headings = lines ≥ 1.1× the most
  common font size; bullets and numbered items become list items. Replaced docling +
  `data/processed/` and the pypdf `loader.py` (deleted).
- Embedding model: Saeem asked for no Chinese models. Seven US/EU models were compared
  (arctic-xs/s/m, granite-small-r2, jina-v2-small/base, mxbai-large, nomic-v1.5 and its
  quantized version). Winner: `nomic-ai/nomic-embed-text-v1.5` (Nomic AI, US,
  Apache-2.0, 768 dims, needs `search_query:` / `search_document:` prefixes). Vectors are
  normalized in `embedder.py`.
- Chunking: structural, but sections split into ≤ 60-word parts (heading repeated);
  a numbered list and its lead-in line stay whole (splitting the career timeline broke
  "what was his first job?"). 59 chunks.
- Results: hit@1 91%, hit@3 98%, MRR 0.943 (previous bge-small: 87% / 100% / 0.926);
  answers 58/58.
- Cost: container RAM ~1.03 GiB (was ~460 MiB); embedding batch size 4 keeps it there
  (one big batch reached ~2 GiB). Image ~2.5 GB.
- Content hash kept: it skips re-embedding unchanged chunks, prevents duplicates, and
  forces re-embedding when the model changes (it includes the model name).

### Phase 8 — Frontend and deployment

`frontend/index.html` calling `POST /ask` (NDJSON stream), a Dockerfile for the API,
deploy to a free host, secrets in the platform dashboard, CORS set to the frontend's
origin, uvicorn with `--proxy-headers` behind the host's proxy.

**From Saeem:** the frontend must be **simple and elegant, not complex**: one static
page, a clean chat box, a few starter questions. No framework unless clearly needed.

**Done:** `frontend/index.html` (vanilla JS, NDJSON streaming, history of 3 turns,
light/dark, escaped tiny markdown renderer) served by FastAPI at `/` (same origin, no
CORS needed). `Dockerfile` (python:3.12-slim + uv, model baked in, non-root user,
`PORT` env, `--proxy-headers`) verified locally: health, page, and a streamed answer.
Measured: **~460 MiB RAM idle**, image 1.51 GB.

**Hosting (open, checked 2026-10-20 via third-party sources, verify on the official pages):**
Render free has 512 MB RAM (too close to 460 MiB), 0.1 CPU, sleeps after 15 min.
Hugging Face Spaces CPU basic has 2 vCPU / 16 GB RAM and sleeps after 48 h idle, but
reports conflict on whether free accounts can still create Docker Spaces.

**Phase 7 results (see `eval/results.md`, rerun with `uv run python eval/run_eval.py --answers`):**

- Chosen config, justified by numbers: structural chunks + bge-small + query rewriting
  + k=3 → hit@1 89%, hit@3 100%, MRR 0.940. Fixed-size chunks: hit@1 56-69%.
  bge-base (3× larger) was worse (hit@1 56-67%). k=5 adds nothing over k=3.
- A "projects summary" paragraph in the projects section fixed the last retrieval miss
  (open-source question: rank 14 → 1): same lesson as the timeline, aggregate
  questions need a summary chunk. Renaming headings alone only reached rank 7.
- Answers: 49/49 after fixes. The LLM judge (same model) passed a wrong answer once;
  specific `must_include` facts caught it. Always read some answers yourself.
- Fixed along the way: English questions sometimes answered in Roman Urdu (system
  prompt language rule tightened); the eval answer cache now keys on the system prompt.
- Known: the NDA-client refusal still says "Based on the provided context" (1/45
  answers); no information leaks.

**Phase 6 results to keep in mind:**

- Request order in `/ask`: validation → per-IP limit (5/min) → guardrails (canned
  reply, no LLM) → global limit (7/min, the shared Gemini quota) → generator.
- Scripted safety run on the real server: 3 caught by regex; 7 indirect questions
  (salary phrased differently, dating, reasons for leaving, NDA client name, job
  commitment, prompt translation, fake `</question>` tags) were all declined by the
  model. Flaw: the NDA-client answer said "Based on the provided context..." despite
  the "don't mention the context" rule; worth a refusal-style check in Phase 7.
- Guardrail canned replies are English only, even for Roman Urdu questions.
- Rate limit state is in-process memory: fine for one server process; Redis if scaled.
  Behind a proxy, run uvicorn with `--proxy-headers` so `request.client` is the real IP.

**Lessons from Phases 3-5:**

- Query rewriting (Phase 5) fixed pronouns, typos, and name variants: golden-set
  hit@1 15/21 → 19/21, MRR 0.821 → 0.929. The rewriter must say just "Saeem": with
  the full name it pulled the meta intro chunk and pushed Technical Skills out of top-3.
- **Fixed grounding bug:** "and before that?" (after "Where does Saeem work now?")
  answered Dycoders instead of Code Graphers: the Code Graphers chunk wasn't retrieved
  and Gemini inferred an order the context never stated. Fixed with a "Saeem's Career
  Timeline" section (all jobs in order, existing dates only) plus a system-prompt rule
  against inferring order/dates. Golden set now 26 questions: rewritten hit@3 26/26,
  MRR 0.936. Lesson: aggregate questions (order, firsts, totals) need a summary chunk.
- flash-lite as the answer model once called InvoZone a "Senior" role while listing
  jobs (it was "Software Engineer"): small-model precision is part of the model choice.
- Scores are compressed (~0.45-0.85); don't add a score threshold. Off-limits
  questions are handled by the system prompt (salary/marriage/injection verified).
- Keep "Saeem" in every heading: removing it dropped Technical Skills from rank 1 to 18.
- **Answer model decided: `gemini-3.5-flash-lite`** (Saeem: "use the lightest model
  which is most cost effective"). Size Phase 6 rate limiting to its limits: 15
  requests/minute shared by rewrite + answer; check its daily limit at
  https://ai.dev/rate-limit. Watch its precision on the golden set in Phase 7.

**Learning notes still to write (Saeem):** `01-pdf-extraction.md`, `02-chunking.md`,
`03-embeddings.md`, `04-vector-database.md`, `05-generation.md`.

---

## 10. Decisions

### Made

- **LLM provider: Google Gemini** (free tier, generous usage for a portfolio demo).
- **Dataset format: PDFs** in `data/raw/`, read directly with no intermediate files.
- **Embedding model: `jinaai/jina-embeddings-v2-base-en`** (Germany, open source;
  European models only, per Saeem), chosen by evaluation on both golden sets (8c).
- **Extractor: pdfplumber** (MIT, light, no PyTorch); `about_saeem.md` stays as Saeem's
  authoring source for his PDF only.

### Still open

- Hosting: Hugging Face Spaces vs. Render (+ Neon/Supabase for pgvector), see section 5
  of the plan. An in-memory store is a valid production choice for ~20–30 chunks.
- Repo license (MIT suggested).
