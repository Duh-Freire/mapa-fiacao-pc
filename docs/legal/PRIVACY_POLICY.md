# Privacy Policy – mapa-fiacao-pc

Version 1.1, effective 3 December 2026. English translation; the Portuguese text (`POLITICA_DE_PRIVACIDADE.md`)
prevails. Drafted without review by a lawyer (see `README.md`). Legal basis: Brazilian Law 13,709/2018 (LGPD) and,
for people in the European Union, Regulation (EU) 2016/679 (GDPR).

## 1. Summary

- The program runs **on your machine**. It has no account, no server of its own, collects no usage statistics and
  sends nothing on its own.
- The name you type in the sign-off **stays only in the map file**, on your machine.
- Data leaves only when **you** decide: when downloading the catalog (connection to GitHub) and when sending a
  contribution (pull request on GitHub). The contribution carries no personal data.

## 2. Controller

The project maintainer is the controller of the data received in
the catalog repository (section 4.2). Contact is through GitHub only:
- **personal-data requests:** the catalog repository's private reporting (*Security* tab → *Report a
  vulnerability*), which only the maintainer reads. Do not use an issue for this: issues are public;
- **anything else:** the *Issues* tab.

That channel acts as the data protection contact (LGPD art. 41; ANPD
Resolution CD/ANPD No. 2/2022 exempts small processing agents from appointing a DPO, provided they keep a channel for
data subjects).

## 3. Data processed only on your machine

| Data | Where it stays | Note |
|---|---|---|
| Name and role of the person signing off | in the build/map file (`aceite`) | you choose what to type (a nickname works) |
| Photos, manuals and drawings you store | `dados_locais/`, `catalog/arte/` | never sent or published |
| Number of maps generated (for the donation notice every 10) | `dados_locais/doacao.json` | just a number; never leaves the machine |
| Parts you catalogued yourself | `catalog/`, `dados_locais/acervo/locais.json` | leave only if you build a contribution package |

Use of the program by an individual for purely personal, non-economic purposes is outside the LGPD (art. 4, I) and the
GDPR (art. 2(2)(c)). Anyone who uses the program professionally (for example, building PCs for customers) and records
the customer's name in the sign-off becomes the controller of that data and is responsible for it.

## 4. Data that leaves your machine

### 4.1. Downloading the catalog (`acervo atualizar --confirmar`)

The program downloads files from the catalog address (GitHub). As with any internet access, GitHub receives your IP
address and technical connection data, processed by GitHub under its own privacy statement. The project does not
receive that data.

### 4.2. Contributing (`contribuir` + pull request)

- **The package carries:** ports, verified values, measurements, coordinates, sources (address of the manual or page)
  and the SHA-256 of the sign-off. It does not carry the signer's name, photos, file paths or the build.
- **The sign-off SHA-256** is a code computed from the map data; it is used to count each build once and cannot be
  used to recover the signer's name.
- **GitHub publicly shows** your username, the time, and the name and e-mail recorded in the commit. Use GitHub's
  "noreply" e-mail if you do not want to expose yours. This data stays in the repository's public history.
- **Legal basis:** consent (LGPD art. 7, I; GDPR art. 6(1)(a)), given by opening the pull request, and the project's
  legitimate interest in keeping a record of who contributed (LGPD art. 7, IX; GDPR art. 6(1)(f)).
- **Purpose:** only to validate, incorporate and credit the contribution.

## 5. International transfer

GitHub stores data on servers outside Brazil (mainly in the USA). By opening the pull request you consent to this
transfer, specifically and prominently in this section (LGPD art. 33, VIII). For people in the EU, GitHub states that
it uses standard contractual clauses and the EU-US Data Privacy Framework.

## 6. Automated decisions

Acceptance, refusal and the confidence level of a contribution are decided by automatic analysis. The analysis looks
only at the part's technical data, not at the person. Even so, you may ask for review by a person (LGPD art. 20; GDPR
art. 22) by opening an issue or through the contact in section 2.

## 7. Your rights

You may request: confirmation of and access to the data, correction, anonymisation or erasure, information about
sharing, withdrawal of consent and objection (LGPD art. 18; GDPR arts. 15 to 21). Ask through the contact in section 2.
The answer comes within 15 days (LGPD art. 19, II).

**Technical limit:** the history of a Git repository is public and copied by third parties (forks, mirrors). The
maintainer can remove the file and rewrite the history of their own repository, but cannot erase copies made by
others. The technical part data, once incorporated, identifies no one and stays in the catalog under CC BY 4.0.

You may also lodge a complaint with Brazil's National Data Protection Authority (ANPD) or, in the EU, with the
supervisory authority of your country (GDPR art. 77).

## 8. Retention

- Data on your machine: until you delete it.
- Contribution packages and repository history: for as long as the catalog exists, unless requested under section 7.

## 9. Security

The program validates everything it downloads (HTTPS required, SHA-256 per file, restricted file names) and never
executes anything that comes from the catalog. The catalog repository accepts only data files
(`contribuicoes/*.json`).

## 10. Children and teenagers

The program does not ask for age or collect children's data. Anyone under 18 should contribute with a parent or
guardian (LGPD art. 14).

## 11. Changes to this policy

New versions are published in the repository with a date and version number. If a change starts processing new
personal data, it will be highlighted and, where the basis is consent, consent will be asked for again.

## 12. Donations

Pix donors deal with their own bank; the maintainer sees what Pix shows the recipient (payer name and amount), uses it
only for their own bookkeeping and keeps it for the period required by tax law (basis: legal obligation, LGPD art. 7,
II). GitHub Sponsors donors deal with GitHub, under its policy; the maintainer sees what GitHub shows (username,
amount, and whether the sponsor chose to be public). The project does not publish a donor list without each donor's
consent.
