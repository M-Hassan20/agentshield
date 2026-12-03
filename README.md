# AgentShield application prototype

This directory is the product application workspace. It is separate from the
AgentDojo research clone and pilot artifacts in the parent directory.

## Current slice

The first slice is a public landing page and a demo dashboard. Dashboard content
is seeded sample data, and the agent setup flow is a local demonstration only.
It does not connect to external agents or execute evaluations. The product
requirements and target architecture remain in the supplied SRS v1.2 and SDS
v1.0; this prototype boundary is an implementation-stage limitation.

## Front end

The dashboard is React and TypeScript, matching the SDS. Start it with:

```powershell
cd frontend
npm install
npm run dev
```

The first page slice is intentionally self-contained so the visual product
direction can be reviewed before wiring it to the planned FastAPI services.
