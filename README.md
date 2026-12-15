# AI Image Detector

Full-stack application with a **Next.js** frontend for uploading images and viewing results, and a separate **Python (FastAPI)** backend combining **metadata inspection**, **ConvNeXt** (whole-image AI classification), **SegFormer** (AI-edited region segmentation), and the **OpenAI Vision API**.

## Project Structure

```text
AI Image Detector/
├── frontend/                   # Next.js UI (upload image, mask overlay, detection results)
│   ├── src/
│   │   ├── app/                # App Router layout, page, and styles
│   │   ├── components/         # ImageUploader, ResultCard, ForensicModelsPanel, MetadataPanel
│   │   ├── lib/api.ts          # Backend HTTP client
│   │   └── types/analysis.ts   # Shared TypeScript types
│   ├── .env.example
│   ├── .env.local
│   └── package.json
├── analysis/                   # Python FastAPI service
│   ├── models/                 # Local fine-tuned ConvNeXt / SegFormer checkpoints
│   ├── app/
│   │   ├── main.py             # FastAPI app, /health, POST /api/analyze
│   │   ├── config.py           # Environment config
│   │   ├── convnext_detector.py # Whole-image AI-vs-Real classification
│   │   ├── segformer_detector.py # Pixel-level AI-edited region mask overlay
│   │   ├── openai_detector.py  # OpenAI Responses API reasoning
│   │   ├── metadata_checker.py # Pillow validation, EXIF & AI marker inspection
│   │   ├── prompts.py          # Forensic prompt & error types
│   │   └── schemas.py          # Pydantic models
│   ├── tests/test_analyze.py
│   ├── .env.example
│   └── requirements.txt
└── .gitignore
```

## Setup & Run

### 1. Start the Python Analysis Backend

```powershell
cd "d:\AI Image Detector\analysis"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Set your **OpenAI** API key (and optional local model settings) in `analysis/.env`:

```env
OPENAI_API_KEY=sk-your-openai-key
OPENAI_MODEL=gpt-4o
ENABLE_CONVNEXT=true
CONVNEXT_MODEL=mmanikanta/ConvNeXT_AI_image_detector
ENABLE_SEGFORMER=true
SEGFORMER_MODEL=
```

Run the FastAPI server:

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 2. Start the Next.js Frontend

```powershell
cd "d:\AI Image Detector\frontend"
npm install
npm run dev
```

Open `http://localhost:3000` in your browser, upload an image, and click **Analyze Image**.

## Run Backend Tests

```powershell
cd "d:\AI Image Detector\analysis"
.\.venv\Scripts\python.exe -m pytest -v
```
