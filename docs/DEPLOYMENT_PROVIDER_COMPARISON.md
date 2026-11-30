# Cloud Hosting Provider Comparison (Stage 2)

**Date Checked**: `2026-11-30`  
**Source Basis**: Official provider pricing and platform documentation (no fabricated prices or capabilities).  
**Billing Policy**: Free-tier selection only unless explicit user approval is granted for paid tiers.

---

## 1. Provider Comparison Matrix

| Provider | Component | Free Tier Available? | Current Free-Tier Limitations | Database / PostGIS Compatibility | WebSocket Support | HTTPS Support | Persistent Storage | Cost After Free Limits |
| :--- | :--- | :---: | :--- | :--- | :---: | :---: | :---: | :--- |
| **Render** | FastAPI Backend + WebSockets | **Yes** | 750 instance hrs/mo, 0.1 CPU, 512 MB RAM; spins down after **15 min** inactivity (~1 min cold wake); stays awake while receiving WS messages | External DB required (free Postgres expires/limited) | **Yes** (no max duration limit; drops on 15m idle) | **Yes** (managed TLS) | Ephemeral filesystem on web service | Starter: **$7/mo** (always-on, 0.5 CPU / 512 MB RAM) |
| **Neon** | PostgreSQL + PostGIS | **Yes** (no CC) | **1 GB** storage/project (20 GB account), **100 CU-hours/mo**, scales to zero after **5 min** inactivity (cold-start wake), 5 GB egress, 6-hr history | **Full PostGIS** (`CREATE EXTENSION postgis;`), `pgrouting`, `h3` | N/A | **Yes** (TLS required) | **Yes** (1 GB managed Postgres) | Usage-based / Launch paid plans |
| **Supabase** | PostgreSQL + PostGIS | **Yes** | **500 MB** DB, shared CPU / 500 MB RAM, 5 GB egress, **pauses after 7 days inactivity**, no free backups | **Full PostGIS** (install in `extensions` schema per official docs) | N/A | **Yes** | **Yes** (500 MB DB + 1 GB files) | Pro: **$25/mo** |
| **Cloudflare Pages** | React Dashboard + Responder PWA | **Yes** | **500 builds/mo**, 1 concurrent build, 20k files/site, 25 MiB max file, **unlimited static bandwidth** | N/A (Static SPA/PWA) | N/A (Client connects to backend WSS) | **Yes** (automatic TLS, 100 custom domains) | Static assets only | Workers Paid ($5/mo) if Functions exceed 100k req/day |
| **Vercel** | React Dashboard + Responder PWA | **Yes** (Hobby) | **Non-commercial personal use only**, 100 GB transfer/mo, 1M CDN reqs/mo, 3 retained deployments | N/A | N/A | **Yes** | Static assets only | Pro: **$20/mo** (required for commercial use) |
| **Upstash** | Valkey/Redis-compatible rate limit & ephemeral state | **Yes** (no CC) | **250 MB** storage, **500k commands/mo**, 10 GB bandwidth/mo, 1 DB | Redis-protocol compatible (TLS) | N/A | **Yes** (TLS) | **Yes** (250 MB) | PAYG: $0.20 / 100k commands; Fixed from **$10/mo** |

---

## 2. Selected Stack & Rationale (Free-Tier Capstone Pilot)

| Layer | Selected Provider | Rationale |
| :--- | :--- | :--- |
| **Backend (FastAPI + WS)** | **Render** (Free Web Service) | Native Python ASGI + WebSocket support without credit card; keeps active WS connections alive during demos. *(Caveat: 15-min idle spin-down; upgrade to $7/mo Starter only with user approval if 24/7 always-on is required.)* |
| **Cloud Database (PostgreSQL + PostGIS)** | **Neon** (Free Tier) | **1 GB** storage (2× Supabase's 500 MB), native `CREATE EXTENSION postgis;`, zero credit card, 100 CU-hrs/mo. *(Caveat: 5-min scale-to-zero cold start.)* |
| **Operator Dashboard & Responder PWA** | **Cloudflare Pages** (Free Tier) | **Unlimited static bandwidth**, automatic HTTPS (required for PWA Service Worker & `getUserMedia`), automatic SPA routing fallback, and no non-commercial Hobby restriction like Vercel. |
| **Optional Distributed Rate Limit Store** | **Upstash** (Free Tier) or Local Docker **Valkey 8** | 500k commands/mo free TLS Redis-compatible endpoint for multi-worker/cloud rate limiting; local mode uses Docker Valkey 8 (`BSD-3-Clause`) or in-memory fallback. |

---

## 3. Approval & Account Gate

- **No paid services or billing will be activated** without explicit user approval.
- Live deployment to Render, Neon, Cloudflare Pages, and Upstash requires connected user accounts / CLI tokens (checked in Stages 5–6).
