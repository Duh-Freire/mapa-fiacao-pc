# Publishing log

## v1.0.0 — 2026-12-03

- Repository: https://github.com/Duh-Freire/mapa-fiacao-pc (public, MIT; catalog data CC BY 4.0)
- Release: https://github.com/Duh-Freire/mapa-fiacao-pc/releases/tag/v1.0.0 (`mapa-fiacao-pc.skill`)
- skills.sh: https://skills.sh/Duh-Freire/mapa-fiacao-pc/mapa-fiacao-pc (first install on 2026-12-03; the page and search can take hours to show it)
- Published from a scrubbed copy: no manufacturer manuals, photos or art (`dados_locais/`, `catalog/arte/`), no local paths or e-mails. Commits use the GitHub noreply address.
- Checks before publishing: full test suite (679 tests, 29 skipped because they need the local manuals), `tools/checar_traducao.py`, `tools/preparar_doacao.py --conferir`, sensitive-data scan.

## Releasing the next version

1. Copy the changed files from the working folder into this repository (never `.git`, `dados_locais/`, `catalog/arte/`, `*.skill`).
2. Run `python tools/testar.py`, `python tools/preparar_doacao.py --conferir` and a sensitive-data scan.
3. Bump `metadata.version` in `SKILL.md`, commit with a message that says what changed, push.
4. Build the `.skill` package from the tracked files (without README and `.gitignore`) and run `gh release create v<version> mapa-fiacao-pc.skill`.
5. If `SKILL.md` changed, run `npx -y skills add Duh-Freire/mapa-fiacao-pc --skill mapa-fiacao-pc` in an empty folder so skills.sh refreshes its copy, then check the page a few hours later.
6. Add the release to this file.
