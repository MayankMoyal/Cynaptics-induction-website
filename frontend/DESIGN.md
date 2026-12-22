# Cynaptics induction frontend · design notes

Built on the Cynaptics Design System v0.1 (Figma: Foundations, Components, Templates).

## Tokens
- Colours: `console/tokens/tokens.json` and `tokens.css` (Tailwind theme). The portal mirrors them as CSS variables at the top of `style.css`.
  - Sky 100 `#ddf3fe` · 300 `#9adfff` · 500 `#3dbdf7` · 700 `#1e9bd7`
  - Navy 300 `#8a97b5` · 500 `#5a6785` · 700 `#2b3a63` · 800 `#1e2a4a` · 900 `#111a2e`
  - White `#ffffff` · Paper `#f3f7fb`
  - Signal red `#ff5f57` · yellow `#febc2e` · green `#28c840`, for status and terminal chrome only
- Type: Pixelify Sans for hooks and large headings, Outfit for facts and body, Outfit Caps for tags, JetBrains Mono for terminal content
- Spacing 4 · 8 · 16 · 24 · 32 · 48 · 64 · 96. Radii 8 · 12 · 16 · 24

## Rules used
- Student portal: sky canvas for the header, hero and page headers, paper for content, navy terminal windows for the moments
- Console: paper and white surfaces, a navy sidebar, sky only for the active item and the one figure that matters
- Every page opens with a `❯ command` prompt line (the "speak in the terminal" principle)
- Headline pixel type is white with a navy extrude on sky (`.lit`), navy on paper
- The original logo JPG always sits on a sky surface, because its background is the sky canvas colour

## Shared pieces, use these before writing new styles
- **Status words and colours**: `console/lib/labels.ts` (`statusLabel`, `statusTone`). The portal shows them as `.tag`, the console as `StatusBadge`, and `sdk/cynaptics/ui.py` keeps the same words for the CLI. Change all of them together.
- **Dates and time left**: `fmtDateTime` and `fmtUntil` in `console/lib/format.ts`. Do not call `toLocaleString` on a date.
- **Console**: `AdminTitle` with the same title as the sidebar and one line of explanation; `panel` and `panel-title` for cards; `Stat` for figures; `field` for every input; `Button` for main actions, `btn-sm` in rows and lists; `Terminal` and `Prompt` for navy windows; `useConfirm` for every confirmation (`quick` when no reason is needed), never `window.confirm`.
- **Console tables**: `DataTable` names columns with `columnLabel` and formats values with `cell`. Add a label in `console/admin/lib.ts` instead of showing a database name.
- **Portal**: `btn`, `btn ghost`, `card`, `Prompt` and `Window`. Prompt lines on student pages are real CLI commands or real files.
- Text a person must compare or copy exactly, such as a login code, uses JetBrains Mono, never the pixel face.

`Hero.jsx` draws a neural network on canvas. Hovering highlights a neuron and clicking sends a pulse through the following layers. Reduced motion keeps the network still.

Layout and craft pass based on unslop by Damir Sokolovsky (@heydamir), CC BY 4.0.
