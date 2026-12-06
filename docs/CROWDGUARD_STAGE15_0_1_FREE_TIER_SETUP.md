# Stage 15.0.1 — Zero-Cost Gemini API Setup & PaperOrchestra Environment Report

**Date:** 2026-12-06  
**Approved API Budget:** **₹0 ONLY (Google Gemini API Free Tier)**  
**API Calls Executed in Stage 15.0.1:** **`0`** (Stopped prior to any remote call pending user key configuration, free-tier confirmation, and explicit test authorization)

---

## 1. Environment & PaperOrchestra Installation Status

| Component | Status | Verified Detail |
|---|---|---|
| Python 3.11 (via `uv 0.13.12`) | **Installed (Isolated)** | `CPython 3.11.18` provisioned into `tools/paper-orchestra/.venv` |
| Main CrowdGuard `.venv` | **Untouched** | Remains `Python 3.14.0` |
| PaperOrchestra Repository | **Cloned** | `https://github.com/google-research/paper-orchestra` -> `tools/paper-orchestra/` |
| PaperOrchestra Dependencies | **Installed (Isolated)** | `83` packages installed via `uv pip install`, including `google-genai==3.7.0` |
| CLI Entrypoint | **Verified** | `tools/paper-orchestra/paper_writing_cli.py --help` runs cleanly; supports `--raw_materials_dir`, `--latex_template_dir`, `--output_dir`, `--writer_model_name`, `--reflection_model_name`, `--use_plotting` |

---

## 2. Selected Free-Tier Models & Verification

| Role | Model ID | Official Pricing Eligibility (`ai.google.dev`) | Notes |
|---|---|---|---|
| Preferred Writer & Reflection | `gemini-3-flash-preview` | **Free-Tier Eligible** (`$0` on AI Studio Free Tier) | Must be passed explicitly to `--writer_model_name` & `--reflection_model_name` (`paper_writing_cli.py` defaults to paid `gemini-3.1-pro-preview`, which is **prohibited**) |
| Free-Tier Fallback | `gemini-3.1-flash-lite` | **Free-Tier Eligible** (`$0` on AI Studio Free Tier) | Available if `gemini-3-flash-preview` quota/access is unavailable |

- **Project Access Status:** **Pending user verification** in Google AI Studio (project must be Free Tier with **no linked paid billing** and **no prepaid credits**).
- **Privacy Notice:** Per Google's Free-Tier pricing documentation, data submitted on the Free Tier may be used to improve Google products. Only approved non-sensitive research materials may be transmitted later; never send credentials, private camera media, or PII.

---

## 3. API Key Security & Git Ignore Verification

- **`.gitignore` Verification (`git check-ignore -v`):**
  - `.env` -> ignored by `.gitignore:9:.env`
  - `tools/paper-orchestra/.env` -> ignored by `tools/paper-orchestra/.gitignore:3:.env`
- **Template Created:** [tools/paper-orchestra/.env.example](file:///C:/Users/manoj/Desktop/HACKATHON/tools/paper-orchestra/.env.example) (`GEMINI_API_KEY=`)
- **API Key Configuration Status:**
  - `GEMINI_API_KEY` environment variable: **`NOT CONFIGURED`** (`False`)
  - `tools/paper-orchestra/.env`: **`NOT CONFIGURED`** (`False`)

---

## 4. Minimal API Test Script Readiness (Not Executed)

- **Script:** [test_free_tier_gemini.py](file:///C:/Users/manoj/Desktop/HACKATHON/tools/paper-orchestra/test_free_tier_gemini.py)
- **Behavior:** Reads `GEMINI_API_KEY` from `tools/paper-orchestra/.env` or environment, sends **1** minimal text prompt (`"Reply with OK."`, `max_output_tokens=8`) to `gemini-3-flash-preview` with **no** search grounding, **no** tools, **no** retries, **no** research documents, and prints only `STATUS` + `MODEL` (never the API key).

---

## 5. Blockers Before Running the 1-Request Test

1. User must configure `GEMINI_API_KEY` privately in `tools/paper-orchestra/.env` (copied from `.env.example`).
2. User must confirm the Google AI Studio project is **Free Tier** (no linked paid billing, no prepaid credits, free quota available for `gemini-3-flash-preview`).
3. User must explicitly authorize executing `test_free_tier_gemini.py`.
