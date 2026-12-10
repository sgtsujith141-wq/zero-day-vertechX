# VerteX AEGIS Frontend — Owner: Member 4

**Examination Integrity. From Source to Session.**

Only Member 4 edits this directory. Built with React 19 + TypeScript (strict) + Vite + Tailwind CSS v4.

## Contract Alignment (v1.0.0)

- **Generated JSON Schema Types**: `src/types/generated/schemas/*.ts` and `src/types/generated/backendSchemas.ts` generated directly from `../backend/schemas/json/*.v1.json` via `npm run generate:contracts`.
- **Contract Mappers**: `src/types/mappers/contractMappers.ts` maps between official v1.0.0 backend contracts (`EX-DEMO2026`, `T01`–`T10`, `S01`–`S40`, `Q0001`–`Q3000`, `P0001`–`P1500`, `C001`–`C500`, trustees `1`–`5`, `[-1.0, 0.0, 1.0]`, `R01`–`R28`) and frontend presentation models.
- **Proposed Contracts**: `src/types/generated/frontendProposals.ts` isolates frontend-proposed Auth, GhostID, GhostKill, GhostSignal, and GhostOptics interfaces pending Member 1 review.
- **Live / Mock Switch**: Defaults to `VITE_DATA_MODE=mock` using synthetic fixtures. HTTP adapter (`src/services/http/httpServices.ts`) maps to planned endpoints in `../docs/API_CONTRACTS.md` (CORS origin `http://localhost:5173`).
- **Central-Only Isolation**: `centre_admin` projections omit `assignedPaperIds` and `selectedPaperId` (`../docs/THREAT_MODEL.md` §2).

## Setup & Verification

```bash
cd frontend
cp .env.example .env.local   # optional; defaults to mock mode
npm install
npm run generate:contracts   # regenerate TS types from ../backend/schemas/json/*.v1.json
npm run dev                  # http://localhost:5173
```

Verification suite:

```bash
npm run lint
npm run typecheck
npm test
npm run build
```

## Security Limitations (Development Browser Mode)

1. Client-side authorization and route guards are demonstrative; production enforcement belongs in Member 1's backend.
2. `GhostOptics` CSS/SVG patterns and DOM event listeners (`BrowserCaptureProtectionProvider`) are capture-deterrence layers only and **do not** block OS screenshots or external camera photography.
3. Face match, fingerprint checks, OTP codes, and `DEMO-AADHAAR-*` verification are synthetic simulations. No camera frames, biometric templates, real identity numbers, or answers are stored in `localStorage`.
4. Single-instance mock state does not synchronize across separate browser tabs.
