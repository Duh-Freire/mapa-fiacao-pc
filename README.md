# mapa-fiacao-pc: PC wiring map for agents and the command line

> Turns the parts of a PC build (typed or photographed) into a to-scale wiring map: where every fan, pump, ARGB strip
> and controller cable plugs in, each value traced to the manufacturer's manual, with a sign-off before power-on.
> Like a seating chart at a wedding: every cable has one right seat, and you check the chart before the doors open.
> Example: MSI B560M PRO-E + Montech SKY TWO case + Rise Mode 240 mm water cooler → 20 numbered cables, the case
> controller placed behind the tray, A3 sheets to scale and warnings such as ARGB polarity.

<p align="center">
  <a href="docs/imagens/folha_1_placa.png"><img src="docs/imagens/folha_1_placa.png" width="49%" alt="Sheet 1/2: MSI B560M PRO-E at 1:1 with color-coded cables on the measured connector positions, numbered balloons, a 2:1 detail of the fan headers and the list of cables"></a>
  <a href="docs/imagens/folha_2_gabinete.png"><img src="docs/imagens/folha_2_gabinete.png" width="49%" alt="Sheet 2/2: Montech SKY TWO case side at 1:2 with the hub, fans, 240 mm AIO, RX 6600, cables in front of and behind the tray, and the full cable table"></a>
</p>

*Two A3 sheets drawn from a real build in the skill's own simulation (`exemplos/sky_two_completo/`): MSI B560M PRO-E + Montech SKY TWO + Rise Mode 240 mm AIO, with the same 20 cable numbers as the map the skill generates. Sheet 1/2 shows the motherboard connections at 1:1; sheet 2/2 shows the case side and every cable at 1:2. Frame, title block and scales follow NBR 10068 and NBR 8196 (ISO 5457 and ISO 5455). Connector positions are measured from the manual; the drawings are our own, since manufacturers' drawings are never distributed. Click a sheet to see it full size.*

[![skills.sh](https://skills.sh/b/Duh-Freire/mapa-fiacao-pc)](https://skills.sh/Duh-Freire/mapa-fiacao-pc)
[![License: MIT](https://img.shields.io/badge/code-MIT-blue)](LICENSE)
[![Data: CC BY 4.0](https://img.shields.io/badge/catalog_data-CC_BY_4.0-lightgrey)](https://creativecommons.org/licenses/by/4.0/)
[![Python 3.13](https://img.shields.io/badge/python-3.13_stdlib_only-3776AB)](https://www.python.org/)

*Português: [README.pt-BR.md](README.pt-BR.md).*

<!-- doacao-topo:inicio -->
[![Pix](https://img.shields.io/badge/Pix_(Brazil)-support-32BCAD)](#support-the-project)

> **Free and open source.** If the map saved you time or a burnt part, [support the project](#support-the-project): any amount helps keep the parts catalog and new versions coming.
<!-- doacao-topo:fim -->

> **Safety first.** Check the map against the manuals before powering on. This tool does not replace the
> motherboard, PSU or device manuals. A wrong value can damage hardware. Values that no source supports are shown
> as *not verified* and the related checks say *undetermined*, never *OK*.

## Why

- **One file you can open on a phone at the bench:** a single offline HTML with a to-scale side view of the case,
  cables routed without crossings, the motherboard with one numbered callout per connector, a point-to-point table,
  step-by-step instructions and a first-boot checklist.
- **Sheets to print:** A3 or Tabloid sheets with a frame, a title block and standard scales (NBR 10068 and NBR 8196,
  the Brazilian versions of ISO 5457 and ISO 5455), plus a PDF. A layout checker rejects text under 2.5 mm, overlaps
  and clipping before the sheets are handed over.
- **No invented numbers:** every voltage, current and measurement cites its source (manual page, manufacturer page or
  connector standard). Store pages and photos never support an electrical value. What has no source is shown as
  *not verified*.
- **Electrical safety rules:** ARGB 5 V vs RGB 12 V, header current limits, splitter and controller loads, pump on the
  right header, polarity, BIOS settings to check.
- **Hidden parts drawn honestly:** a case controller that sits behind the motherboard tray is drawn dashed at the
  position you describe, with every fan, ARGB and PWM cable routed to it; parts without official dimensions are dashed
  too.
- **The agent asks, you confirm:** the skill researches the parts on the manufacturer's site, asks you to confirm each
  value, and records a sign-off with a SHA-256 fingerprint. Change any value later and the map says so.
- **77 parts in the catalog** (motherboards, cases, coolers, power supplies, graphics cards), plus a connector
  extractor that reads positions from the manufacturer's PDF manual (136 of 136 connectors right on 10 manuals).
- **Community catalog that grows with use:** contributions are checked automatically against connector standards,
  physics and the catalog itself; parts move from pending to confirmed to curated.
- **Regions:** Brazilian Portuguese (A4/A3, ABNT), US English (Letter/Tabloid) and international English (A4/A3).
- **Python 3.13, standard library only.** No packages to install, nothing sent anywhere on its own.

## Installation

**With the skills CLI** (Claude Code and other agents):

```bash
npx skills add Duh-Freire/mapa-fiacao-pc
```

**Manual, with git** (Claude Code):

```bash
git clone https://github.com/Duh-Freire/mapa-fiacao-pc ~/.claude/skills/mapa-fiacao-pc
```

```powershell
git clone https://github.com/Duh-Freire/mapa-fiacao-pc "$env:USERPROFILE\.claude\skills\mapa-fiacao-pc"
```

**Claude.ai:** download `mapa-fiacao-pc.skill` from the
[latest release](https://github.com/Duh-Freire/mapa-fiacao-pc/releases/latest) and upload it under
*Settings → Capabilities → Skills*. The skill runs Python, so code execution must be on.

**Other agents** (Codex, Cursor, GitHub Copilot, OpenCode): copy the folder to wherever your agent loads skills that
use a `SKILL.md`. It needs Python 3.13 on the machine.

## Usage

Talk to your agent in your own language:

- *"Make the wiring map for my PC: MSI B560M PRO-E board, Montech SKY TWO case, Rise Mode RM-WCB-04-ARGB 240 mm
  water cooler on top, Gamemax GP-750."* The agent looks up each part, asks you to confirm the values, and delivers the
  map. For this build (`exemplos/sky_two_completo/`, the one in the sheets above): 20 cables, 0 errors, 9 warnings and
  15 values marked *undetermined* because no manufacturer publishes them. The first version of the same build, with
  the controller only, is in `exemplos/sky_two/` (15 cables).
- *"Where do I plug the ARGB of the Rise Mode Magneto Pro fans on a Gigabyte B550M AORUS ELITE?"* The same flow, for a
  new build with the water cooler on top and two side fans (`exemplos/pc_real/`).
- *"Monte o mapa de fiação do meu PC"*: the Brazilian Portuguese profile, with A4/A3 sheets.

Or use the command line from the skill folder:

```bash
python -m fiacao montar exemplos/teste_e2e/entrada.txt -o build.json   # text -> build JSON (parts from catalog/)
python -m fiacao validar build.json                                     # schema, integrity and electrical rules
python -m fiacao aceite build.json --responsavel NAME --papel montador --concordo -o signed.json   # sign-off (SHA-256)
python -m fiacao --regiao US html signed.json -o map.html               # single-file HTML map
python -m fiacao pdf signed.json -o map.pdf                             # PDF via headless Edge/Chrome
python -m fiacao verificar-layout map.html                              # layout checker (overlaps, clipping...)
```

Exit codes: `0` no error · `1` error alert or layout defect (the file is still written) · `2` invalid input or no
browser for `pdf` · `3` sign-off text shown without `--concordo`, nothing written.

The input text syntax (`componente`, `ligar`...) is in Portuguese in every region; see `fixtures/sky_two.txt`.

## How it works

1. **Collect:** parts from text or photos; the agent researches each one on the manufacturer's site.
2. **Confirm:** you confirm every value; nothing without a source is used as *OK*.
3. **Validate and sign off:** schema, integrity and electrical rules; the sign-off stores who checked and a SHA-256 of
   the data.
4. **Deliver:** the to-scale layout engine draws the case and board views; a layout checker measures the page in a
   headless browser (overlaps, clipping) before it is handed over.
5. **Catalog:** checked parts can be saved locally (`catalogar`) or shared as a data-only package (`contribuir`).

Board drawings come from the manufacturer's manual and are **not** distributed. Each install builds its own drawing
from the manual the user downloads (`tools/pdf_vetor_svg.py`); without it the board is drawn as a schematic with the
same coordinates.

## Repository layout

| Path | What it holds |
| --- | --- |
| `SKILL.md` | agent instructions (5-step flow) |
| `fiacao/` | the Python package: text pipeline, rules, sign-off, layout engine, catalog tools, i18n |
| `catalog/` | one JSON file per part model, every value with its source |
| `schema/` | JSON Schema of the build |
| `fixtures/`, `exemplos/` | test inputs and worked examples |
| `tools/` | test runner, manual extractor, catalog repository builder, translation and donation helpers |
| `tests/` | about 680 tests (`python tools/testar.py --rapido` runs them in parallel in about a minute) |
| `docs/` | design notes (Portuguese) and `docs/legal/` (Portuguese and English) |

## Contributing

- **Parts data:** sign off a build, run `python -m fiacao contribuir`, check the verdict with
  `python -m fiacao acervo analisar`, and open a pull request on the catalog repository. See
  `docs/CONTRIBUIR_ACERVO.md` and the contribution terms in `docs/legal/CONTRIBUTION_TERMS.md`.
- **Code:** issues and pull requests are welcome. Run `python tools/testar.py` before sending; the suite must stay
  green and standard-library only.
- **Security or personal-data matters:** use GitHub's private vulnerability reporting, not a public issue.

## Legal

`docs/legal/` holds, in Portuguese (prevailing) and English: terms of use, safety and liability notice, privacy policy
(LGPD/GDPR), contribution terms (CC BY 4.0), trademark and copyright notice, and the legal nature of the sign-off.
They were drafted from the law but not reviewed by a lawyer. Brand and model names identify parts only; the project
is not affiliated with any manufacturer.

## License

Code: [MIT](LICENSE). Catalog data (`catalog/`): [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), credit
"mapa-fiacao-pc catalog and contributors". Manufacturers' manuals, photos and drawings are not part of this repository.

<!-- doacao:inicio -->
## Support the project

The program is free and stays free. If it helped you, you can support development (voluntary, any amount; it unlocks nothing and gives no right to support).

- **Pix** (Brazilian instant payment): scan the QR Code with your bank app, or use *Pix copia e cola*.

  <img src="docs/doacao/pix_qr.svg" width="200" alt="Pix QR Code">

  ```
  00020126580014br.gov.bcb.pix0136f71668dc-17bb-43cd-b728-947b10d94a255204000053039865802BR5914MAPA FIACAO PC6006BRASIL62070503***6304FFEF
  ```

  Random key: `f71668dc-17bb-43cd-b728-947b10d94a25`

Details: `docs/legal/TERMS_OF_USE.md`, section 9.
<!-- doacao:fim -->
