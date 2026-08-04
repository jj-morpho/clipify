# Morpho UTM Builder

Static single-page app that enforces the shared Morpho UTM taxonomy
(`lowercase-kebab-case`, closed vocabularies for source/medium, and the
`yyyymmdd-source[-account]-slug` join key for `utm_content`) — and appends
every generated link to the
[UTM Link Registry](https://www.notion.so/morpho-labs/4d95eb4ebf164662b65b0bfb33af212b)
database in Notion.

**Live app:** https://jj-morpho.github.io/morpho-utm-builder/

## How the Notion append works

The Notion API doesn't allow calls from a browser (no CORS), so the page
never talks to Notion directly:

```
UTM Builder (GitHub Pages)
   │  POST /repos/jj-morpho/morpho-utm-builder/dispatches   (repository_dispatch: utm-link)
   ▼
GitHub Action  .github/workflows/notion-sync.yml
   │  POST https://api.notion.com/v1/pages                  (secrets.NOTION_TOKEN)
   ▼
Notion → UTM Link Registry (data source 2205a659-a90e-4d33-a0db-b6dcdd84c171)
```

Each row lands with `Status = generated`, the full tagged URL, the clean
destination, the taxonomy fields, and the auto-derived PostHog project.
The workflow skips the write if a row with the same `utm_content` already
exists ("one link, one post").

## Setup

Two one-time steps:

### 1. Repo secret: `NOTION_TOKEN` (once, by an admin)

1. Create an internal integration at https://www.notion.so/my-integrations
   (read + insert content capabilities).
2. In Notion, open the **UTM Link Registry** database → `⋯` → **Connections**
   → add the integration.
3. Add the integration token as a repository secret named `NOTION_TOKEN`
   (repo → Settings → Secrets and variables → Actions).

### 2. Per-user: GitHub token in the app

`repository_dispatch` requires an authenticated call, so each user pastes a
GitHub token into the app once (**Configure sync** in section 3; it's stored
only in that browser's localStorage):

1. https://github.com/settings/personal-access-tokens → **Generate new token**
   (fine-grained).
2. Repository access: **only** `jj-morpho/morpho-utm-builder`.
3. Permissions: **Contents → Read and write**. Nothing else.
4. Paste into the app → **Save token**.

Without a token the app still works — links just stay in the browser
(rows show "local only" with a **send** button that syncs them later).

## Hosting

Deployed to GitHub Pages by `.github/workflows/deploy.yml` on every push to
`main` (`enablement: true` switches Pages on automatically on first run).

## Files

| File | Purpose |
|---|---|
| `index.html` | The whole app — no build step, no dependencies |
| `.github/workflows/deploy.yml` | GitHub Pages deploy |
| `.github/workflows/notion-sync.yml` | Appends dispatched links to the Notion registry |
