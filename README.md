# highlighter

Press Option+A on any highlighted text and it lands in a dated Markdown file under `~/highlighter/`. With nothing highlighted, it saves the image on your clipboard instead.

## Run it

`uv sync && uv run highlighter` starts it in the terminal, and `uv run highlighter install` keeps it running at login. It asks for Accessibility permission on first run.

## Where clips go

Each app gets its own folder, with one file per week, for example `~/highlighter/X/2026/12-December/W50.md`. Change the location in `config.toml`.

## Refining a clip

Press Option+A again within 6 seconds with a longer or shifted selection, and it replaces the clip you just saved instead of adding a second one.

## X posts

Clips from x.com keep only the `@handle` and the post, without the display name or timestamp.
