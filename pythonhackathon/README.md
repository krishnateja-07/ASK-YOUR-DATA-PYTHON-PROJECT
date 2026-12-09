# Ask Your Data — Python CSV Intelligence Studio

Upload any `.csv` file and chat with your data in plain English — powered by a pure-Python analytics backend ready for one-command deployment on **Vercel**.

## Features

- **Pure-Python Analytics Engine (`core/`)**: Fast CSV validation, encoding/delimiter detection, quartile/IQR outlier detection, aggregation, filtering, correlation, and executive summaries — with **zero `exec()`/`eval()`** and zero heavy C-extension dependencies.
- **Stateless-Safe Vercel API (`api/index.py`)**: Compatible with `@vercel/python` serverless functions and automatic client-fallback transport so uploaded CSVs never get lost across cold-started instances.
- **Modern Responsive UI (`public/`)**:
  - **Chat & Insights**: Plain-English Q&A, follow-up context, interactive **Chart.js** charts (bar, line, doughnut, histogram, scatter) with PNG download, sortable result tables, and "Show Python Logic" transparency.
  - **Data Explorer**: Full-text search, column filtering, click-to-sort headers, and pagination.
  - **Schema & Column Health**: Completeness bars, numeric quartiles, IQR outlier counts, top categories, and 1-click column queries.
  - **Dark & Light Themes**, responsive mobile drawer, keyboard navigation, and multi-format export (Markdown, Plain Text, Raw CSV, Cleaned CSV).
- **Zero API Key Required (Optional LLM Support)**: Works 100% out of the box via the Python Rule Engine, with optional Google Gemini, Anthropic Claude, or OpenAI integration via environment variables or the in-app Engine settings modal.

## Project Structure

```text
├── api/
│   └── index.py          # Vercel Python serverless API handler
├── core/
│   ├── validator.py      # CSV validation, encoding & delimiter detection
│   ├── dataset.py        # Pure-Python typed tabular model & explorer
│   ├── profiler.py       # Column stats, IQR outliers & suggested prompts
│   ├── fallback_parser.py# Rule-based + entity-aware NL query parser
│   ├── planner.py        # Optional LLM query planner + strict sanitizer
│   ├── executor.py       # Safe allow-listed query executor
│   ├── charts.py         # Chart specs & pure-Python SVG renderer
│   └── summarizer.py     # Multi-section executive summary generator
├── public/
│   ├── index.html        # Studio UI markup
│   ├── style.css         # Obsidian dark & daylight light design system
│   └── app.js            # Interactive frontend logic & Chart.js rendering
├── sample_data/          # 4 ready-to-use CSV datasets
├── tests/                # Unit & live HTTP integration tests
├── app.py                # Local Python development server
├── requirements.txt      # Zero external runtime deps for instant Vercel builds
└── vercel.json           # Vercel Python deployment configuration
```

## Run Locally

```bash
python app.py
```

Then open **http://127.0.0.1:8000** in your browser.

## Run Tests

```bash
python -m unittest discover -s tests -v
```

## Deploy to Vercel

```bash
npx vercel --prod
```

Optional environment variables in your Vercel project settings:
- `GEMINI_API_KEY`
- `ANTHROPIC_API_KEY`
- `OPENAI_API_KEY`
