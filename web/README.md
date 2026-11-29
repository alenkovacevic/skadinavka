# Skandinavka web player

The React + TypeScript front end of [Skandinavka](../README.md), built with Vite.

```bash
npm install
npm run dev     # http://localhost:5173, proxies /api to the API on :8000
npm run build   # type-check and build into dist/
```

Run the API next to it with `make dev-api` from the repository root. See the [main README](../README.md) for the project overview.

| File | What it does |
| --- | --- |
| `src/Home.tsx` | Topic, size and difficulty picker |
| `src/About.tsx` | The *O projektu* (about) page at `/o-projektu`: what the project is, GitHub link, sources and licences |
| `src/PuzzlePage.tsx` | Loads a puzzle by its code (`/p/<code>`) |
| `src/player/Player.tsx` | Solving: input, check and reveal, timer, progress, print |
| `src/player/Grid.tsx` | The SVG grid |
| `src/player/Keyboard.tsx` | On-screen keyboard with LJ, NJ and DŽ keys |
| `src/api.ts` | API client |
