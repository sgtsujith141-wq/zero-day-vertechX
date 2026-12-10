# GhostOptics Manual & Reproducible Test Procedure

> **Honesty Rule**: Browser CSS/SVG patterns (`Standard`, `Watermarked`, `Spatial`, `Privacy`) are visual capture-deterrence and forensic-traceability layers only. Do **not** fabricate camera-resistance percentages or OCR failure rates. Record only empirically observed measurements.

## 1. Environment Setup

1. Launch the frontend locally (`cd frontend && npm run dev`) and sign in as Exam Authority (`m.kulkarni`, credential `aegis-demo`).
2. Navigate to **GhostOptics Lab** (`/ghostoptics`).
3. Confirm the **Browser Capability Discovery** table reports:
   - `Native OS Capture Exclusion`: `Unavailable` (in browser mode)
   - `Hardware OS Attestation`: `Unavailable`

## 2. Mode Comparison & Readability Test

1. Set ambient room lighting (~300–500 lux) and display brightness to 70% at `1440×900` or `1920×1080`.
2. Switch across all 4 rendering modes in order: `Standard` → `Watermarked` → `Spatial Guilloché` → `Privacy Pattern`.
3. For each mode, have two human evaluators rate specimen legibility (1–5 scale) and record the exact figure and test conditions in the **Empirical Measurement & Camera Test Log**.

## 3. Screenshot vs. Mobile Photography Capture Test

1. Display the `Active Specimen Preview` in `Spatial Guilloché` mode (`EX-DEMO2026`, `C001`, `P0002`, `SES-LAB-001`).
2. Capture:
   - **Capture A (OS Screenshot)**: Take a native OS screenshot.
   - **Capture B (Mobile Camera)**: Photograph the screen from 35–45 cm at 0° and ~30° off-axis using a smartphone camera (record device model and focal mode).
3. Upload Capture B into **Upload Camera Photo for Visual Comparison** in the lab to inspect moiré/pattern visibility alongside the rendered specimen.

## 4. OCR Extraction & Watermark Recovery Test

1. Run an offline OCR tool (e.g., `tesseract` or local device OCR) on Capture A and Capture B.
2. Record the observed character/word accuracy verbatim in **Observed OCR Measurement** (never extrapolate or estimate).
3. Inspect the cropped image of Capture B to check whether at least one distributed `GhostMark` token (`C001 · P0002 · SES-LAB-001 · WM-DEMO-...`) remains human-legible, then validate the token format in **GhostMark Watermark** (`/ghostmark`).
4. Note in **Watermark Recovery Result** whether the token survived cropping and explicitly mark `signatureStatus: unsigned_demo` until backend HMAC/Ed25519 verification is wired.
