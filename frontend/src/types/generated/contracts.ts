/**
 * Unified TypeScript contracts entrypoint.
 *
 * Official v1.0.0 shared backend contracts are auto-generated from
 * `backend/schemas/json/*.v1.json` into `./backendSchemas`.
 * Frontend-proposed workflows (Auth, GhostID, GhostKill, GhostSignal,
 * GhostOptics, presentation models) are isolated in `./frontendProposals`.
 */

export * from './backendSchemas'
export * from './frontendProposals'
