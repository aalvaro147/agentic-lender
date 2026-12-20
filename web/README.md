# AL-Web – Broker & Underwriter Portal

React web portal for **AL (Agentic Lender)**: mortgage brokers and bank underwriting officers
manage loan pipelines, inspect AI agent reasoning and approve loans on-chain.

## Stack

React · Vite · React Router · Tailwind CSS · Firebase (Auth, Firestore) · Vitest · Oxlint · Prettier

## Requirements

- Node.js 24 LTS (`node -v`)
- npm 11+

## Setup

```bash
cd web
npm install
cp .env.example .env     # VITE_USE_MOCKS=true works without Firebase keys
npm run dev              # http://localhost:5173
```

## Scripts

| Command            | What it does                                   |
| ------------------ | ---------------------------------------------- |
| `npm run dev`      | Start the dev server                           |
| `npm run build`    | Production build to `dist/`                    |
| `npm run lint`     | Oxlint                                         |
| `npm run format`   | Prettier: format all files                     |
| `npm test`         | Vitest in watch mode                           |
| `npm run test:run` | Vitest once (used by CI)                       |
| `npm run deploy`   | Build and publish to Firebase Hosting (WEB-07) |

## Environment variables

| Variable          | Purpose                                                          |
| ----------------- | ---------------------------------------------------------------- |
| `VITE_USE_MOCKS`  | `true` = mock data from `src/mocks/`, `false` = live Firebase    |
| `VITE_FIREBASE_*` | Firebase web config from the group project (never commit `.env`) |

## Live Firebase (WEB-10, WEB-56)

Put the group project's web config (`agentic-lender-becaf`) in `.env` and set
`VITE_USE_MOCKS=false`, then `npm run dev`. The accounts are the ones AL-Core creates in
that project; the mock accounts below do not exist there.

- **Role:** read from the Firebase `role` custom claim (set by AL-Core), not from
  `users/{uid}`. Only `broker` and `underwriter` get in; a borrower is told to use
  AL-Mobile, and an account without a role is refused.
- **Brokers** only read applications where `brokerId` is their uid (Core's rules).
- **Password reset (WEB-17):** "Forgot password?" on Sign in sends Firebase's reset email.

## Deploy (WEB-07)

```bash
npm install -g firebase-tools
firebase login                 # an account with Hosting access to agentic-lender-becaf
npm run deploy                 # builds with .env, publishes dist/ to Firebase Hosting
```

The build uses the values in `.env`, so set `VITE_USE_MOCKS=false` for a live build or
`true` for a demo build with mock data. Deep links such as `/pipeline` work after a refresh
(single-page app rewrite in `firebase.json`). URL: `https://agentic-lender-becaf.web.app`.

## Mock accounts (VITE_USE_MOCKS=true)

| Email                          | Password    | Role                                            |
| ------------------------------ | ----------- | ----------------------------------------------- |
| orla.hennessy@bank.example     | password123 | Underwriter                                     |
| ciaran.oneill@broker.example   | password123 | Broker                                          |
| emma.byrne@broker.example      | password123 | Broker                                          |
| borrower-0148@borrower.example | password123 | Borrower (refused: AL-Web is not for borrowers) |

## Project structure

```
src/
├── auth/       Auth context, role rules, protected routes
├── services/   All data access (mock or Firebase)
├── mocks/      Mock JSON matching docs/data-contract.md
└── test/       Test setup
```

Data contract: [`docs/data-contract.md`](../docs/data-contract.md)
