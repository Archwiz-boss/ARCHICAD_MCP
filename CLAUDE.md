# CLAUDE.md

Canonical AI instruction file for Archwiz Bridge (repository `ARCHICAD_MCP`). `AGENTS.md` redirects here. Human onboarding lives in `README.md`. When a user asks an AI agent to install or set up this repository (including cloning, Tapir Add-On installation, and MCP client configuration), follow `docs/install.md`.

## Project overview

An MCP stdio server (`src/archicad_study_mcp/`) plus domain SOPs (`domain/`) and skills (`.claude/skills/`) that let an AI run architectural workflows in Archicad 25–29. All Archicad access goes through `multiconn_archicad` (official JSON API + Tapir Add-On).

This repository is **public-bound**. It is the open workflow layer. It must work with only Archicad + Tapir installed; it must not require, describe or contain any private add-on, private product, client data or internal system.

One approved exception: `site/platform/` introduces the upcoming Archwiz Platform add-on to users. Keep it to user-facing features and screenshots with fictional data; no code, internal command names or architecture, no download, price or release date. Every feature keeps its test-status label.

## Public-safety rules (highest priority)

- Never write client names, project codes, internal hostnames, personal paths, e-mail addresses or private product internals into any tracked file.
- Run `python3 scripts/check_public_safety.py` before every commit. Keep private terms in the untracked `.private-terms.txt`; never commit that file and never echo its contents.
- When delegating to a subagent, restate these rules in the delegation message. Constraints do not propagate on their own.

## Architecture rules

- Tools never import `multiconn_archicad` directly; they go through `connection.ArchicadGateway`. Tests inject a fake gateway.
- Every tool is declared in `tools/registry.py::TOOL_POLICY` with access `read` / `visual` / `write`. The server refuses to start otherwise. Annotations (`readOnlyHint`, `destructiveHint`) are derived from that policy, never hand-set.
- Write tools must offer a preview (dry-run) mode and must not be called without the user's confirmation of that preview.
- Version support lives only in `versions.py`. A version is `offline` until verified on a live Archicad; never upgrade a verification level without live evidence recorded in `docs/version-support.md`. Per-tool live results live in `versions.py::LIVE_TOOLS`; set a tool back to `retest` when its behaviour changes.
- `tests/test_tool_status_guard.py` checks every `passed` tool (and its reachable helpers) against `tests/tool_status_baseline.json`. When a `passed` tool's code changes, either set it back to `retest` or record a `no_behaviour_change` reason via `python scripts/check_tool_status.py --no-behaviour-change --reason "..."`. After a live retest with evidence in `docs/version-support.md`, update the live baseline with `python scripts/check_tool_status.py --record-live <tool>`.
- One MCP server, one entry point. Add capabilities as tool modules, not new servers.

## Tool call data honesty

Every concrete datum in an answer (GUIDs, element names, counts, areas, lengths) must trace to a tool response in the current turn. If Archicad is not connected, say so and give generic guidance only.

## Reply style

The AI assists the drawing work; keep questions and replies as short as the decision allows. Write safety, Domain method and tool rules win over this section.

1. Judgement and recommendation first; the user may answer 「照建議做」. Reuse what the case already settled (project, story, reading, coefficients) until scope changes, data conflicts or the basis is too weak. Ask everything missing in one message. Read-only work with a known scope needs no question: state the reading used.
2. Brief by default, full detail on request (「看明細」). The brief still states what is skipped, unreadable, not checked, partial or pending.
3. Write preview: where, how many, which old data is overwritten (old → new; identical pairs may be grouped, none left out), exceptions, then ask. 「照建議做」 confirms only a preview the user has already seen. Deletions are always listed in full and approved explicitly; expired licences need their own approval.
4. Two writes (e.g. columns and beams) may share one approval after both previews are shown. Each keeps its own preview and token and is applied one at a time; if one token is refused, content changed or the previous apply did not succeed, stop, preview again and ask again.

## Principles

Read `principles/archicad-mcp-principles.md` before designing a tool or skill, `principles/tool-capability-boundary.md` before trusting an unusual Archicad result, and `principles/session-context-guard.md` before any write. Record confirmed rules in `principles/lessons.md` and misleading results in `principles/anti-lessons.md` (both append-only).

## Names

Package and command are `archwiz-bridge`. Keep the old command `archicad-study-mcp`, the Python module `archicad_study_mcp` and the `archicad-study` key in `.mcp.json`: existing client settings and tool allowlists depend on them. Do not use the key `archwiz`.

The listing files are `server.json` and `mcpb/manifest.json`; build the bundle with `scripts/build_mcpb.py`, outside the repository. Release and submission steps are in `docs/publishing.md`; the repository keeps its name `ARCHICAD_MCP`, and releases, domain keys and submission are done by the owner only.

## Domain vs skill

| Layer | Location | Language |
|---|---|---|
| Domain | `domain/*.md` | Traditional Chinese first, bilingual terms allowed; frontmatter per `domain/README.md` |
| Principles | `principles/*.md` | Traditional Chinese; governance shared by humans and AI |
| Skill | `.claude/skills/*/SKILL.md` | English preferred, keep local terms |
| AI constitution | `CLAUDE.md` | English |
| Human docs | `README.md`, `README.en.md`, `docs/` | Traditional Chinese primary; keep `README.en.md` in sync with `README.md` |

If a skill and a domain file disagree on method, the domain file wins.

- When reporting a number or review result, cite the Domain file and the step used.
- If tool output lacks a field required by the Domain method, stop and obtain the missing data or say that the data is insufficient. Do not fill the gap with general knowledge.

`domain/`, `.claude/skills/` and `principles/` are OKF v0.3 bundles (see `domain/README.md`). Every concept carries OKF keys (`type`, `status`, `generated`, `sources`, and `title` for domain entries) plus the BIM_MCP_study keys (`name`, `description`, `metadata`). Adding, removing or renaming a concept means updating that bundle's `index.md` and `log.md`; content edits are not logged. Never write `verified` without live or human evidence; AI-written content gets `generated`, not `verified`.

## Upstream relationships

- `multiconn_archicad` (MIT): dependency. `tapir-archicad-mcp` (MIT): not a dependency, a separate MCP server the documents mention. Fix upstream bugs by PR to them, not by vendoring.
- `BIM_MCP_study`: domain files written here can be contributed back; see `docs/contributing-upstream.md`. Keep domain files free of repo-specific paths so they port cleanly.

## Checks before finishing a change

```bash
uv run --with pytest --with pyyaml --with markdown==3.7 pytest -q
uv run --with pyyaml python scripts/validate_okf.py
uv run --with pyyaml --with markdown==3.7 python scripts/gen_site.py --check   # renders the site, writes nothing
python scripts/build_plugin.py --check   # regenerate with: python scripts/build_plugin.py
python3 scripts/check_public_safety.py
```

The knowledge site is generated by `scripts/gen_site.py` and its pages are not committed: `docs/*.html`, `docs/d/`, `docs/s/`, `docs/p/`, `docs/en/`, `docs/site.css` and `docs/.nojekyll` are in `.gitignore`, and the `pages` workflow builds them when `main` is deployed. Never hand-edit or `git add` them. To preview the site locally, run `uv run --with pyyaml --with markdown==3.7 python scripts/gen_site.py` and open `docs/index.html`. `--check` renders the site without writing and fails on a missing page, a broken internal link, image or section link, or a stale README image.

Still committed under `docs/`: the hand-written `docs/*.md`, `docs/img/platform/`, `docs/img/icon/` and `docs/img/readme/`. The README buttons and badges in `docs/img/readme/*.svg` are generated too, but the README on GitHub shows them, so regenerate and commit them when the version, the tool count or a live result changes.

The Archwiz Platform page is built from `site/platform/`, with screenshots in `docs/img/platform/`.

Append meaningful changes to `CHANGELOG.md`.
