# Frontend

React and Vite. Two entry points share one build:

- `index.html` and `main.jsx`: the student portal (home, guide, submit, leaderboard, my info with mentor, CLI approval in `Sdk.jsx`).
- `admin.html` and `console/`: the TypeScript admin console, opened at `admin.html#/admin` (overview, students, mentors, submissions, cases, announcements, shortlists, settings, audit).

`account.js` handles Firebase sign-in and the API address, `console/api.ts` makes the API calls for both entry points, `connected.jsx` keeps portal pages in sync with the API, and `style.css` with `console/tokens/` holds the design tokens described in [DESIGN.md](DESIGN.md).

## Build

```bash
npm ci
npm run dev      # development server
npm run build    # production build in dist/
```

Copy `.env.example` to `.env` for a standalone build. `VITE_API_BASE_URL` must be the full API address ending in `/api/v1`. The release build runs in the Pages workflow, which also adds the starter kit and the CLI wheel to `public/`. For the local demo the root README builds this folder and the API serves it.

`browser-check.mjs`, `connected-check.mjs` and `firebase-auth.test.mjs` are browser scripts started by the checks in [dev](../dev/README.md).
