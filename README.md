# arXiv Monitor

Monitor arXiv papers by topic: search → score → review → download to local machine.

## Stack

| Layer | Technology |
|---|---|
| API | FastAPI (modular monolith) on port 8000 |
| Database | Postgres 16 + pgvector |
| Queue | Redis + ARQ workers |
| Storage | MinIO (S3-compatible) on port 9000 |
| Scoring | sentence-transformers `all-MiniLM-L6-v2` — local, no API key needed |
| Sync client | Python CLI (`arxiv-sync`) — runs on your local machine |

---

## 1. Start the app

```bash
# From the repo root
cp .env.example .env
cd infra
docker compose up --build -d
```

Wait ~30 seconds for all services to be healthy. The backend runs database
migrations automatically on startup.

Verify everything is up:

```bash
docker compose ps
# all services should show "running" or "healthy"

curl http://localhost:8000/health
# {"status":"ok"}
```

Interactive API docs (Swagger UI): **http://localhost:8000/docs**

---

## 2. Create a search topic

A topic defines what you want to monitor: which keywords to search, which arXiv
categories to filter by, and how many days back to look.

```bash
curl -X POST http://localhost:8000/api/v1/topics \
  -H "Content-Type: application/json" \
  -d '{
    "name": "LLM Training",
    "description": "Large language model training, pre-training, fine-tuning, and optimization",
    "query_config": {
      "keywords": ["LLM training", "language model training", "fine-tuning", "pre-training"],
      "categories": ["cs.LG", "cs.AI", "cs.CL"],
      "max_results": 50,
      "days_back": 10
    },
    "auto_approve_threshold": 0.75,
    "reject_threshold": 0.20
  }'
```

**Response** — save the `id`:

```json
{
  "id": "f55e4649-125a-4050-88eb-0bc81e030efe",
  "name": "LLM Training",
  ...
}
```

**`query_config` fields:**

| Field | Description |
|---|---|
| `keywords` | Search terms — matched against titles and abstracts on arXiv |
| `categories` | arXiv subject categories — see [arxiv.org/category_taxonomy](https://arxiv.org/category_taxonomy). Common ones: `cs.AI`, `cs.LG`, `cs.CL`, `cs.CV`, `stat.ML` |
| `max_results` | Max papers to return per ingest run (1–200) |
| `days_back` | Only keep papers published within this many days |

**`auto_approve_threshold` / `reject_threshold`:**

After scoring, each paper gets a relevance score (0.0–1.0):
- `score >= auto_approve_threshold` (default 0.75) → auto-approved, PDF download queued immediately
- `score < reject_threshold` (default 0.20) → auto-rejected, not shown
- everything in between → goes to the **review queue** for your manual decision

Lower the `auto_approve_threshold` if you want more papers to download automatically.
Raise it if you want to review most papers yourself.

---

## 3. Search for papers (trigger ingest)

```bash
curl -X POST http://localhost:8000/api/v1/topics/f55e4649-125a-4050-88eb-0bc81e030efe/ingest
# {"queued": true, "topic_id": "..."}
```

The worker pipeline runs in the background:

```
arXiv fetch → persist papers → embed abstracts → score vs. topic → policy decision
```

This takes **30–120 seconds** depending on how many papers arXiv returns. You can
watch the worker progress:

```bash
cd infra && docker compose logs worker -f
```

---

## 4. Browse results

```bash
# All papers for your topic
curl "http://localhost:8000/api/v1/papers?topic_id=f55e4649-125a-4050-88eb-0bc81e030efe"

# Only papers needing your review
curl "http://localhost:8000/api/v1/papers?topic_id=f55e4649-125a-4050-88eb-0bc81e030efe&review_status=pending"

# Only high-confidence matches (score ≥ 0.7)
curl "http://localhost:8000/api/v1/papers?topic_id=f55e4649-125a-4050-88eb-0bc81e030efe&min_score=0.7"

# Already auto-approved (score was above threshold)
curl "http://localhost:8000/api/v1/papers?topic_id=f55e4649-125a-4050-88eb-0bc81e030efe&review_status=approved"
```

Each paper in the response includes its `score` and `review.status`.

---

## 5. Review and approve papers

Papers with scores between your thresholds land in the review queue (`status: pending`).
You decide what to do with each one.

**Approve** — queues the PDF for download:

```bash
curl -X POST http://localhost:8000/api/v1/papers/<PAPER_ID>/review \
  -H "Content-Type: application/json" \
  -d '{"status": "approved", "notes": "relevant to current project", "reviewer": "user"}'
```

**Reject** — marks as not relevant, no download:

```bash
curl -X POST http://localhost:8000/api/v1/papers/<PAPER_ID>/review \
  -H "Content-Type: application/json" \
  -d '{"status": "rejected", "notes": "off-topic"}'
```

**Skip** — leaves it in the queue for later:

```bash
curl -X POST http://localhost:8000/api/v1/papers/<PAPER_ID>/review \
  -H "Content-Type: application/json" \
  -d '{"status": "skipped"}'
```

---

## 6. Check download status

After approving, the worker downloads the PDF from arXiv and stores it in MinIO.

```bash
curl http://localhost:8000/api/v1/downloads
```

```json
[
  {
    "id": "ef068cd6-...",
    "paper_id": "100c786b-...",
    "status": "ready",
    "s3_key": "papers/llm_training/2603.19223v1.pdf",
    "local_path": null,
    "completed_at": null
  }
]
```

**Download statuses:**

| Status | Meaning |
|---|---|
| `queued` | Waiting for worker to start |
| `uploading` | Worker is downloading from arXiv and uploading to MinIO |
| `ready` | PDF is in MinIO, waiting for sync client |
| `completed` | Sync client has downloaded the PDF to your machine |
| `failed` | Something went wrong — check the `error` field |

Browse stored PDFs directly in the **MinIO web console**: http://localhost:9001
(login: `minioadmin` / `minioadmin`, bucket: `arxiv-papers`)

---

## 7. Download PDFs to your local machine

The sync client polls the API and downloads `ready` PDFs to your local folder.

**Install** (once):

```bash
cd sync-client
uv venv --python 3.12
uv pip install -e .
source .venv/bin/activate
```

**Run once** (download everything currently ready):

```bash
arxiv-sync run \
  --api-url http://localhost:8000 \
  --api-key sync-api-key-change-me \
  --once
```

**Run as a daemon** (checks every 5 minutes):

```bash
arxiv-sync run \
  --api-url http://localhost:8000 \
  --api-key sync-api-key-change-me \
  --interval 300
```

**Save to a custom folder:**

```bash
arxiv-sync run \
  --api-url http://localhost:8000 \
  --api-key sync-api-key-change-me \
  --output-dir ~/Documents/papers \
  --once
```

**Check what's pending** without downloading:

```bash
arxiv-sync status --api-url http://localhost:8000 --api-key sync-api-key-change-me
```

PDFs are saved to: `~/arxiv-papers/<topic-name>/<arxiv-id>.pdf`

---

## Complete example — end to end

```bash
# 1. Create topic
TOPIC=$(curl -s -X POST http://localhost:8000/api/v1/topics \
  -H "Content-Type: application/json" \
  -d '{
    "name": "LLM Training",
    "description": "LLM training, fine-tuning, and optimization",
    "query_config": {
      "keywords": ["LLM training", "fine-tuning", "pre-training"],
      "categories": ["cs.LG", "cs.AI", "cs.CL"],
      "max_results": 20,
      "days_back": 10
    }
  }')
TOPIC_ID=$(echo $TOPIC | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
echo "Topic: $TOPIC_ID"

# 2. Trigger ingest
curl -s -X POST "http://localhost:8000/api/v1/topics/$TOPIC_ID/ingest"

# 3. Wait for pipeline (~60s), then list scored papers
sleep 90
curl -s "http://localhost:8000/api/v1/papers?topic_id=$TOPIC_ID" | \
  python3 -c "
import sys, json
for p in json.load(sys.stdin):
    score = p['score']['score'] if p['score'] else 0
    status = p['review']['status'] if p['review'] else '-'
    print(f\"[{score:.2f}] [{status}] {p['id']}  {p['title'][:60]}\")
"

# 4. Approve a paper (replace with an id from above output)
PAPER_ID="<paste-id-here>"
curl -s -X POST "http://localhost:8000/api/v1/papers/$PAPER_ID/review" \
  -H "Content-Type: application/json" \
  -d '{"status": "approved", "reviewer": "user"}'

# 5. Wait a few seconds for upload, then download
sleep 10
arxiv-sync run \
  --api-url http://localhost:8000 \
  --api-key sync-api-key-change-me \
  --once

# PDFs now at ~/arxiv-papers/llm_training/
ls ~/arxiv-papers/llm_training/
```

---

## Update a topic's search config

```bash
curl -X PUT http://localhost:8000/api/v1/topics/<TOPIC_ID> \
  -H "Content-Type: application/json" \
  -d '{
    "query_config": {
      "keywords": ["LLM training", "LoRA", "RLHF", "instruction tuning"],
      "categories": ["cs.LG", "cs.AI", "cs.CL"],
      "max_results": 50,
      "days_back": 7
    }
  }'
```

Changes take effect on the next ingest run.

---

## API Reference

Full interactive docs: **http://localhost:8000/docs**

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/v1/topics` | Create topic |
| GET | `/api/v1/topics` | List all topics |
| PUT | `/api/v1/topics/{id}` | Update topic (name, config, thresholds) |
| DELETE | `/api/v1/topics/{id}` | Delete topic |
| POST | `/api/v1/topics/{id}/ingest` | Trigger arXiv search |
| GET | `/api/v1/papers` | List papers — filter by `topic_id`, `review_status`, `min_score` |
| GET | `/api/v1/papers/{id}` | Paper detail with score and review |
| GET | `/api/v1/papers/{id}/similar` | Find similar papers via vector search |
| POST | `/api/v1/papers/{id}/review` | Submit review: `approved`, `rejected`, or `skipped` |
| GET | `/api/v1/downloads` | List download jobs and their status |
| GET | `/api/v1/sync/manifest` | Sync client: list PDFs ready to download |
| POST | `/api/v1/sync/confirm` | Sync client: confirm download complete |
| GET | `/api/v1/audit` | Full audit trail of all actions |

---

## Running tests

```bash
cd infra
docker compose run --rm backend python -m pytest tests/ -v
```

---

## Project structure

```
article_search/
├── backend/
│   ├── app/
│   │   ├── adapters/arxiv/      # arXiv HTTP adapter (isolated behind ArxivPort protocol)
│   │   ├── adapters/storage/    # S3/MinIO adapter
│   │   ├── agents/              # EmbedderAgent, ScorerAgent — return advisories only
│   │   ├── api/v1/              # FastAPI route handlers
│   │   ├── core/models/         # SQLAlchemy ORM models
│   │   ├── core/schemas/        # Pydantic request/response schemas
│   │   ├── db/migrations/       # Alembic migrations (auto-run on startup)
│   │   ├── policy/              # PolicyEngine — sole authority on approve/reject decisions
│   │   └── queue/jobs/          # ARQ background jobs
│   └── tests/
├── sync-client/                 # Standalone local PDF downloader CLI
└── infra/
    └── docker-compose.yml       # Full local stack: postgres, redis, minio, backend, worker
```

---

## Troubleshooting

**Sync client: `[Errno 8] nodename nor servname provided, or not known`**

This happens when the backend runs in Docker with `S3_ENDPOINT_URL=http://minio:9000`. Presigned URLs then contain the hostname `minio`, which only resolves inside the Docker network — the sync client on your host cannot resolve it.

Fix: ensure `S3_EXTERNAL_ENDPOINT_URL` is set for the backend. The docker-compose stack already sets `S3_EXTERNAL_ENDPOINT_URL=http://localhost:9000`, so presigned URLs use `localhost` and work from your machine. If you customized the compose file, add this env var so presigned URLs point to a host-reachable MinIO URL (e.g. `http://localhost:9000` or `http://host.docker.internal:9000` on some setups).

---

## Extending

- **Better scoring**: replace `ScorerAgent` with an LLM-based relevance explainer — no other code changes needed
- **Scheduled ingest**: add a cron entry in ARQ `WorkerSettings.cron_jobs`
- **Auth**: add FastAPI middleware — the `actor` field in `audit_logs` already tracks who did what
- **Cloud deploy**: set `S3_ENDPOINT_URL` to your AWS S3 endpoint — everything else is identical
