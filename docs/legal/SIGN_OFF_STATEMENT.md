# Review Statement (map sign-off) – legal nature

Version 1.0, effective 3 December 2026. English translation; the Portuguese text (`TERMO_DE_CONFERENCIA.md`)
prevails. Drafted without review by a lawyer (see `README.md`).

The text the person accepts lives in `fiacao/aceite.py` (`TEXTO_TERMO`, translated in `fiacao/i18n/en/regras.json`)
and is stored word for word inside the signed-off build. This document explains what that sign-off is worth.

## 1. What it is

- A **unilateral declaration** by whoever checked the map: it states what the person checked, with which sources,
  and that they understand the map's limits. Under Brazilian law, statements in a signed document are presumed true
  as to the signer (Civil Code, art. 219).
- The record holds: name (or nickname) and role of the signer, date and time, the statement text, the sources used,
  the items not verified and corrected, and a SHA-256 code of the map data.
- As an electronic signature it is a **simple electronic signature** (Brazilian Law 14,063/2020, art. 4, I; "simple
  electronic signature" under eIDAS in the EU): it identifies who declared, but uses no digital certificate. It holds
  between parties who accept it (Provisional Measure 2,200-2/2001, art. 10, § 2).
- The SHA-256 proves **integrity**: if any data changes after the sign-off, the code no longer matches and the map
  shows "data changed after the sign-off". It does not prove identity.

## 2. What it is not

- It is not a technical report, a certification or a manufacturer warranty.
- It does not shift the manufacturer's liability for the parts, or the builder's liability for their service (if
  they are different people), onto the signer.
- It is not a contract with the project: the project is not a party to the sign-off.

## 3. Use between builder and customer

Anyone who builds PCs for others may use the sign-off as a delivery record. Recommendations:
- the customer signs with the `usuario_final` role after receiving the map;
- the builder keeps the signed-off build; the customer's name is personal data and is the builder's responsibility
  (Privacy Policy, section 3);
- where there is a consumer relationship, the sign-off does not remove the customer's consumer rights.

## 4. Statement text (version 2, 3 December 2026)

The exact text is in `fiacao/aceite.py`. It contains seven declarations: check against parts and manuals; items not
verified; corrected data; review before turning the PC on; integrity through SHA-256; nature as an aid (not a report
or warranty); and where the name given is kept.

Builds signed off with version 1 of the text remain valid: the map shows the text stored in the sign-off, not the
current one.
