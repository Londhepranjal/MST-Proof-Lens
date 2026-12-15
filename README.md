# MST ProofLens

**MST ProofLens** is a full-stack AI-generated and AI-modified image detection application combining a **Next.js** upload/visualization frontend with a **FastAPI** forensic analysis backend.

The backend inspects image metadata and fuses AI probability scores across three complementary detectors:
- **OpenAI Vision (`gpt-4o`)** — semantic, lighting, anatomy, text, and physical realism reasoning
- **ConvNeXt** (`models/convnext-custom` or HF hub model) — multi-crop whole-image AI-vs-Real classification
- **SegFormer** (`models/segformer-tampering` or built-in ELA fallback) — pixel-level tamper mask overlay and edit localization

Scores are combined cleanly via [score_combiner.py](analysis/app/score_combiner.py) (`35%` OpenAI Vision, `35%` ConvNeXt, `30%` SegFormer when all three are active).

---

## Project Structure

```text
AI Image Detector/
├── frontend/                     # Next.js 15 UI (Vercel-ready)
│   ├── src/
│   │   ├── app/                  # App Router layout, page, global styles
│   │   ├── components/           # ImageUploader, ResultCard, ForensicModelsPanel, MetadataPanel
│   │   ├── lib/api.ts            # FastAPI client (uses NEXT_PUBLIC_API_URL)
│   │   └── types/analysis.ts     # Shared TypeScript interfaces
│   ├── .env.example
│   └── package.json
├── analysis/                     # Python FastAPI service (Railway-ready)
│   ├── app/
│   │   ├── main.py               # FastAPI app, GET /health, POST /api/analyze
│   │   ├── config.py             # Environment config
│   │   ├── convnext_detector.py  # Multi-crop ConvNeXt inference
│   │   ├── segformer_detector.py # SegFormer segmentation + ELA fallback
│   │   ├── openai_detector.py    # OpenAI Responses API reasoning
│   │   ├── score_combiner.py     # 3-model ensemble combiner
│   │   ├── metadata_checker.py   # Pillow validation, EXIF & AI marker inspection
│   │   ├── prompts.py            # Forensic system prompt & errors
│   │   └── schemas.py            # Pydantic response schemas
│   ├── models/                   # Local checkpoints (gitignored; host on HF Hub or Railway volume)
│   ├── dataset/                  # Training images (dataset/real and dataset/ai, gitignored)
│   ├── tests/test_analyze.py     # Pytest unit & FastAPI endpoint tests
│   ├── train_convnext.py         # Fine-tune ConvNeXt classifier
│   ├── train_segformer.py        # Fine-tune SegFormer tamper localizer
│   ├── Dockerfile                # CPU PyTorch container for Railway
│   ├── Procfile                  # Process start fallback
│   ├── railway.toml              # Railway build & /health deploy settings
│   ├── .env.example
│   └── requirements.txt
├── LICENSE
├── CONTRIBUTING.md
├── SECURITY.md
└── .gitignore
```

---

## Tech Stack

- **Frontend:** Next.js 15, React 19, TypeScript
- **Backend:** Python 3.10+, FastAPI, Uvicorn, Pydantic
- **AI / ML:** OpenAI Responses API (`openai`), PyTorch, TorchVision, Hugging Face Transformers (`ConvNeXt`, `SegFormer`), Pillow, NumPy

---

## Local Setup & Run

### 1. Start the Python Analysis Backend

```powershell
cd "analysis"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```

Edit `analysis/.env` and set your keys and models:

```env
OPENAI_API_KEY=sk-your-openai-api-key-here
OPENAI_MODEL=gpt-4o
MAX_FILE_SIZE_MB=10
ALLOWED_ORIGINS=http://localhost:3000

ENABLE_CONVNEXT=true
CONVNEXT_MODEL=models/convnext-custom

ENABLE_SEGFORMER=true
SEGFORMER_MODEL=models/segformer-tampering
SEGFORMER_THRESHOLD=0.58
```

*(If you haven't trained local weights yet, set `CONVNEXT_MODEL=mmanikanta/ConvNeXT_AI_image_detector` and leave `SEGFORMER_MODEL=` empty to use the built-in ELA fallback.)*

Start FastAPI:

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 2. Start the Next.js Frontend

```powershell
cd "frontend"
npm install
copy .env.example .env.local
npm run dev
```

Open `http://localhost:3000`, upload an image, and click **Analyze Image**.

---

## Training Custom Local Models

Place labeled samples in `analysis/dataset/real/` and `analysis/dataset/ai/` (paired filenames like `real_sample_01.jpg` and `ai_sample_01.jpg` automatically keep pairs in the same train/val split and compute pixel-difference masks for SegFormer):

```powershell
cd "analysis"
.\.venv\Scripts\python.exe train_convnext.py
.\.venv\Scripts\python.exe train_segformer.py
```

Checkpoints save to `analysis/models/convnext-custom` and `analysis/models/segformer-tampering`.

---

## Deployment (Railway Backend + Vercel Frontend)

### Model Weights Note
`analysis/models/` is excluded in `.gitignore` because `convnext-custom/model.safetensors` is `~106 MB` (above GitHub's 100 MB standard file limit). Before deploying on Railway, choose one option:
1. **Hugging Face Hub (Recommended):** Upload `analysis/models/convnext-custom` and `analysis/models/segformer-tampering` to Hugging Face Hub repos, then set `CONVNEXT_MODEL=<user>/convnext-custom` and `SEGFORMER_MODEL=<user>/segformer-tampering` in Railway environment variables.
2. **Railway Persistent Volume / Git LFS:** Attach a Railway volume at `/app/models` (or track `.safetensors` via Git LFS) and keep `CONVNEXT_MODEL=models/convnext-custom` and `SEGFORMER_MODEL=models/segformer-tampering`.

### 1. Deploy Backend on Railway
1. Create a Railway service connected to this GitHub repository.
2. Set **Root Directory** to `analysis` (Railway will automatically pick up `analysis/railway.toml` and `analysis/Dockerfile`, using CPU PyTorch and `/health` healthcheck).
3. Add these Railway environment variables:
   - `OPENAI_API_KEY` — your OpenAI API key
   - `OPENAI_MODEL` — e.g. `gpt-4o`
   - `ALLOWED_ORIGINS` — your Vercel production URL (e.g. `https://mst-prooflens.vercel.app`)
   - `ALLOWED_ORIGIN_REGEX` — optional (e.g. `https://.*\.vercel\.app` for preview deployments)
   - `ENABLE_CONVNEXT=true`, `CONVNEXT_MODEL=...`
   - `ENABLE_SEGFORMER=true`, `SEGFORMER_MODEL=...`, `SEGFORMER_THRESHOLD=0.58`
   - `MAX_FILE_SIZE_MB=10`
4. Verify deployment by visiting `https://<your-railway-domain>/health`.

### 2. Deploy Frontend on Vercel
1. Import the repository in Vercel and set **Root Directory** to `frontend`.
2. Add environment variable:
   - `NEXT_PUBLIC_API_URL=https://<your-railway-domain>`
3. Deploy and verify the live UI connects cleanly to `/health` and `/api/analyze`.

---

## Testing

Backend unit and API tests:

```powershell
cd "analysis"
.\.venv\Scripts\python.exe -m pytest -v
```

Frontend TypeScript check:

```powershell
cd "frontend"
npm exec tsc -- --noEmit
```
