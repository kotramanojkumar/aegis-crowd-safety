# Stage 15.0.2 — Gemini Model Availability Diagnostic

**Date:** 2026-12-06  
**Environment:** Isolated `tools/paper-orchestra/.venv` (`Python 3.11.18`, `google-genai==3.7.0`)  
**API Expenditure:** **₹0** (`ListModels` metadata only; `0` `generateContent` calls)

---

## 1. API Connectivity & Version Findings

| API Version | Status | Gemini Models Returned | Key Observation |
|---|---|---:|---|
| **Default (`v1`)** | `OK` | `21` | `models/gemini-3-flash-preview` is **absent** from `v1` (explaining Stage 15.0.1's `404 NOT_FOUND`); `models/gemini-3.1-flash-lite` **is present** in `v1` |
| **`v1beta`** (`HttpOptions(api_version='v1beta')`) | `OK` | `53` | `google-genai==3.7.0` supports `v1beta`; **both** `models/gemini-3-flash-preview` and `models/gemini-3.1-flash-lite` are present |

---

## 2. Relevant Text-Generation Compatible Models (`generateContent`)

| Model Identifier | Available in `v1`? | Available in `v1beta`? | Supported Actions | Free-Tier Eligibility Status |
|---|---|---|---|---|
| `models/gemini-3-flash-preview` | **No** (`404`) | **Yes** | `generateContent`, `countTokens`, `createCachedContent`, `batchGenerateContent` | **Unconfirmed via API** (listed as Free-Tier eligible on `ai.google.dev`; project billing status must be confirmed in Google AI Studio) |
| `models/gemini-3.1-flash-lite` | **Yes** | **Yes** | `generateContent`, `countTokens`, `createCachedContent`, `batchGenerateContent` | **Unconfirmed via API** (listed as Free-Tier eligible on `ai.google.dev`; project billing status must be confirmed in Google AI Studio) |
| `models/gemini-2.5-flash` / `models/gemini-2.5-flash-lite` | **Yes** | **Yes** | `generateContent`, `countTokens`, `createCachedContent`, `batchGenerateContent` | **Unconfirmed via API** |
| `models/gemini-3.5-flash` / `3.6-flash` / `3.7-flash` / `3.8-flash` | **Yes** | **Yes** | `generateContent`, `countTokens`, `createCachedContent`, `batchGenerateContent` | **Unconfirmed via API** (do not assume free-tier eligibility without checking AI Studio pricing) |
| `models/gemini-3.1-pro-preview` *(Prohibited)* | No | Yes | `generateContent`, `countTokens`, `createCachedContent`, `batchGenerateContent` | **Prohibited** (outside ₹0 free-tier-only approval) |

> **Note:** `ListModels` confirms only endpoint/model-ID visibility on the API key; it does **not** prove free-tier billing status.

---

## 3. Errors & Root Cause

- **Previous `404 NOT_FOUND` Cause:** `google-genai==3.7.0` defaults to API version `v1`, whereas `gemini-3-flash-preview` is exposed only on `v1beta`.
- **No errors occurred** during the `ListModels` diagnostic on either `v1` or `v1beta`.

---

## 4. Safest Next Step (Requires User Authorization)

1. Confirm in Google AI Studio that your project is **Free Tier** with no linked paid billing or prepaid credits.
2. Authorize **one** minimal 8-token test (`₹0`) using either:
   - **Option A (Recommended for PaperOrchestra compatibility):** `gemini-3.1-flash-lite` on default `v1` (works with default `genai.Client()` without requiring `v1beta` overrides), **or**
   - **Option B:** `gemini-3-flash-preview` with `HttpOptions(api_version='v1beta')` in `test_free_tier_gemini.py`.
