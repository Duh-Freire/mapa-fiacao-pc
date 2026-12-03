# Publishing log

## v1.0.0 — 2026-12-03

- Repository: https://github.com/Duh-Freire/mapa-fiacao-pc (public, MIT; catalog data CC BY 4.0)
- Release: https://github.com/Duh-Freire/mapa-fiacao-pc/releases/tag/v1.0.0 (`mapa-fiacao-pc.skill`)
- skills.sh: https://skills.sh/Duh-Freire/mapa-fiacao-pc/mapa-fiacao-pc (first install on 2026-12-03; the page and search can take hours to show it)
- Published from a scrubbed copy: no manufacturer manuals, photos or art (`dados_locais/`, `catalog/arte/`), no local paths or e-mails. Commits use the GitHub noreply address.
- Checks before publishing: full test suite (679 tests, 29 skipped because they need the local manuals), `tools/checar_traducao.py`, `tools/preparar_doacao.py --conferir`, sensitive-data scan.

## v1.1.0 — 2026-12-03

- Release: https://github.com/Duh-Freire/mapa-fiacao-pc/releases/tag/v1.1.0 (`mapa-fiacao-pc.skill`)
- What changed: case controller position behind the tray (`controladora_posicao`, rule I13, HUB_APROX warning), side fan L2 fix, controller text at least 2.5 mm on A3, English strings, 5 new tests, new example `exemplos/sky_two_completo/` (20 cables). README, README.pt-BR and SKILL.md revised around two A3 sample sheets (`docs/imagens/folha_1_placa.png`, `docs/imagens/folha_2_gabinete.png`), which replace `mapa_exemplo.png`.
- Checks before publishing: full test suite (684 tests, 29 skipped without the local manuals), `tools/checar_traducao.py`, `tools/preparar_doacao.py --conferir`, sensitive-data scan (only the three known, harmless hits).
- skills.sh: reinstalled with `npx -y skills add Duh-Freire/mapa-fiacao-pc --skill mapa-fiacao-pc` on 2026-12-03 (the CLI fetched v1.1.0). The page and search still returned 404 / no results right after; listing comes from install telemetry and can take hours.

## Releasing the next version

1. Copy the changed files from the working folder into this repository (never `.git`, `dados_locais/`, `catalog/arte/`, `*.skill`).
2. Run `python tools/testar.py`, `python tools/preparar_doacao.py --conferir` and a sensitive-data scan.
3. Bump `metadata.version` in `SKILL.md`, commit with a message that says what changed, push.
4. Build the `.skill` package from the tracked files (without README and `.gitignore`) and run `gh release create v<version> mapa-fiacao-pc.skill`.
5. If `SKILL.md` changed, run `npx -y skills add Duh-Freire/mapa-fiacao-pc --skill mapa-fiacao-pc` in an empty folder so skills.sh refreshes its copy, then check the page a few hours later.
6. Add the release to this file.
