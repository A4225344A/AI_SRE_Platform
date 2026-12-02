# EngOps Control Plane UI

[English](README.md) | [繁體中文](README.zh-TW.md)

> Architecture experiment requiring manual configuration. Read the [project overview](../README.md) and [setup constraints](../docs/EXPERIMENT-SETUP.md) first. Cloud operations and image publishing are disabled by default.

React + TypeScript + Vite frontend for the EngOps control plane lab.

## Local Development

Use Node 24.15.x (see `.node-version`) and run `npm ci`. Start the backend locally or forward its service:

```bash
kubectl port-forward svc/engops-api 8000:8000
```

Then start the UI:

```bash
npm run dev
```

The Vite dev server proxies `/api/*` to `http://127.0.0.1:8000`, so application code always uses same-origin API paths.

## Routes

- `/`
- `/incidents/:id`
- `/settings/log-sink`

Unknown UI paths return to the overview page. Production hosting still needs SPA deep-link fallback in CloudFront or the same-container static server.

## Localization

The UI uses `i18next` and `react-i18next`.

- Translations live in `src/i18n.ts`.
- Components read strings with `useTranslation()`.
- The language switcher supports `EN`, `中`, and `Both`.
- `Both` mode renders English and Traditional Chinese together by reading both i18next resources.

## Write Mode

The UI is read-only by default. To test the private lab-only log sink proposal form:

```bash
VITE_ENABLE_WRITES=true npm run dev
```

Do not put `ENGOPS_API_TOKEN` or other machine tokens in the SPA bundle or browser storage.

## Deployment

The `Deploy EngOps UI` workflow builds the Vite app and deploys `dist/` to the
S3 + CloudFront hosting stack.

Required repository variables (Settings → Secrets and variables → Actions →
Variables) — the workflow has no built-in defaults, so it fails fast if any
are missing:

- `AWS_REGION`
- `GHA_APP_DEPLOY_ROLE_ARN`
- `UI_BUCKET`
- `CLOUDFRONT_DISTRIBUTION_ID`

All workflows are manual-only. A run performs component tests, lint, and a production build. Deployment additionally requires `main` and `EXPERIMENTAL_DEPLOYMENT_ENABLED=true`.

The deployment also uploads a no-cache `version.json` and verifies it through
CloudFront after invalidation. To confirm which commit is live:

```bash
curl -fsS "https://<cloudfront-domain>/version.json"
```

The `commit` field should match the latest deployed `platform-ui` commit. If
`version.json` is old, check the `Deploy EngOps UI` workflow run. If
`version.json` is current but the browser still shows an old UI, force refresh
the browser cache or test in an incognito window.

## Source and tests

`App.tsx` holds the application shell and routing. Pages live in `src/pages/`, reusable controls in `src/components/`, and data hooks in `src/hooks/`. API helpers and sample data are in `src/api/`; shared types are in `src/types.ts`.

```bash
npm test
npm run lint
npm run build
```

Vitest covers command copying without mutation and incident Q&A failure/retry. These component checks do not replace a browser or end-to-end deployment test.
