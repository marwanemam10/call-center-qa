# RAQEEB (رقيب) — Call Quality Monitoring Dashboard (Frontend Demo)

An interactive enterprise SaaS frontend demo for an AI-powered Call Quality Monitoring and Analysis Platform, built with **React 18+**, **Vite**, **TypeScript**, **Tailwind CSS**, **Recharts**, **Lucide React**, **date-fns**, and **jsPDF**.

> **Note:** This is a **frontend demonstration** using a centralized mock data layer and simulated AI agent progression. Login and Calls Management use the real backend; the other pages are still mock data.

---

## Backend Connection

Login and Calls Management are connected to the FastAPI backend. Sign in with an active user whose role is `supervisor`; every other page still uses mock data. Recordings play from Supabase Storage through signed URLs.

The API is expected at `http://localhost:8000`. To change that, copy `.env.example` to `.env.local` and set `VITE_API_BASE_URL`.

---

## Pages & Features

1. **Login (`/login`)**: Split-screen enterprise login with email/password validation, show/hide password toggle, remember-me persistence, and invalid credential feedback.
2. **Overview (`/dashboard`)**:
   - 6 KPI cards (Total Calls, Analyzed Calls, Pending Calls, Currently Processing, Average Quality Score, Low Score Calls).
   - Call Analysis Overview area chart with 7d / 30d / 90d period switcher.
   - Quality Distribution horizontal bar chart.
   - Employee Performance Ranking table with search, score sorting, and Top 5 / View All toggle.
   - Recent Activity feed with status badges.
3. **AI Agents Monitoring (`/agents-monitoring`)**:
   - Processing overview metrics consistent with the central dataset.
   - **14-stage AI Workflow Visualization** matching the architecture:
     `Application Database` → `Daily Sampling (3/emp)` → `Selected Sample` → `Category-based SOP Retrieval` + `Banking Knowledge Base` → `Analysis Context` → 3 parallel AI agents (`Compliance Agent`, `Sentiment Agent`, `Ticket Validation Agent`) → `Deterministic Score Engine` → `Evaluation Results Store` → `Scheduled Aggregation` → `Supervisor / Reporting Agent` → `Final Outputs`.
   - Live Call Tracking panel with Pause/Resume/Reset simulation controls.
   - Pending Queue table (12 pending calls) and chronological Agent Activity Logs.
4. **Calls Management (`/calls-management`)**:
   - Dedicated call search and recording playback console (Call ID, Employee Name/ID, Date Range, Category, Analysis Status, Score Range).
   - Interactive Audio Player modal with play/pause, timeline seek, volume/mute, and playback speed (`1x`, `1.25x`, `1.5x`, `2x`) powered by an in-memory simulated demo audio asset.
5. **Reports & Analytics (`/reports`)**:
   - **Monthly Admin Report** & **Weekly Employee Reports** with period and employee filters.
   - Working **Export PDF** button generating a formatted PDF of the currently selected report using `jsPDF` and `jspdf-autotable`.
6. **Low Score Calls (`/low-score-calls`)**:
   - Quality control queue strictly displaying calls with a score **below 50%** (calls scoring 50% or higher are excluded).
   - Inspectable Call + Ticket modal with audio playback, SOP reference, and interactive Review Status updates (`Pending Review`, `Under Review`, `Reviewed`).

---

## Running Locally

```bash
npm install
npm run dev
```

Build for production:

```bash
npm run build
```
