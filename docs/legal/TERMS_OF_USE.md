# Terms of Use – mapa-fiacao-pc

Version 1.1, effective 3 December 2026. English translation; the Portuguese text (`TERMOS_DE_USO.md`) prevails.
Drafted without review by a lawyer (see `README.md`).

## 1. What it is

1.1. **mapa-fiacao-pc** (the "program") is free, open-source software that builds a PC wiring map from part data and
shows where each piece of data came from.

1.2. The **catalog** is the public set of part records (ports, values, measurements and sources), kept in a separate
repository and updated by user contributions that are validated automatically.

1.3. The **maintainer** is whoever publishes the program and the catalog. Contact: through GitHub
only (see section 1.4).

1.4. **Contact channel:** the repository's *Issues* tab. Confidential matters (personal data, takedown requests,
security flaws) go through GitHub's private reporting (*Security* tab → *Report a vulnerability*), which only the
maintainer reads. Never write personal data in an issue: issues are public.

## 2. Acceptance

2.1. By installing, running or using the program or the catalog you agree to these Terms, the Safety and Liability
Notice and the Privacy Policy. If you do not agree, do not use them.

2.2. Anyone who sends data to the catalog also accepts the Contribution Terms.

## 3. Licenses

3.1. **Code:** MIT license (`LICENSE` file). You may use, copy, modify and distribute it, keeping the copyright
notice and the license.

3.2. **Catalog data:** Creative Commons Attribution 4.0 International (CC BY 4.0). Reusers credit "mapa-fiacao-pc
catalog and contributors" and the catalog address.

3.3. **Not licensed**, because they do not belong to the project: manufacturers' manuals, photos and drawings, and the
trademarks mentioned (see the Trademark and Copyright Notice). The program keeps that material only on your machine
(`dados_locais/`, `catalog/arte/`) and never publishes it.

## 4. Permitted and forbidden use

4.1. You may use the program for personal, educational or professional purposes, including commercial ones (for
example, delivering the map with a PC you built), as long as you respect the licenses and section 5.

4.2. You may not:
- a) send the catalog data you know to be false, or try to trick the automatic validation;
- b) send the catalog personal data, or manuals, photos or drawings protected by third-party copyright;
- c) present the map as a technical report, certification or manufacturer warranty;
- d) use the project's or the maintainer's name to suggest an endorsement that does not exist;
- e) deliberately overload the catalog repository (mass submissions, abusive automation).

4.3. The maintainer may refuse, remove or correct contributions that breach these Terms, and block accounts on the
repository in those cases.

## 5. Safety and liability (summary)

5.1. The map helps you check; it **does not replace the parts' manuals** or a physical check. Before turning the PC
on, review the map, especially the items marked "not verified", "pending" and "divergent".

5.2. The program and the catalog are provided free of charge, **as is**, with no warranty that they are error-free.
Details and liability limits are in the Safety and Liability Notice, which is part of these Terms.

5.3. Nothing in these Terms removes rights that the law does not allow to be waived, including consumer rights where
they apply.

## 6. Automatic validation

6.1. Contributions to the catalog are accepted, refused and promoted in confidence level by automatic analysis
(connector standards, physical limits and comparison with the catalog itself). No person approves them one by one.

6.2. The automatic analysis catches the impossible and the out-of-pattern. It **does not guarantee** that a plausible
value is right. That is why the map shows each part's confidence level.

6.3. If you disagree with a refusal or with a catalog value, open an issue on the catalog repository explaining why
and citing the source. The maintainer will review it.

## 7. Availability and changes

7.1. The project is maintained on a volunteer basis. The catalog and the repository may go offline, change or end
without notice. The program keeps working with the last downloaded copy.

7.2. These Terms may change. The new version is published in the repository with a date and version number; relevant
changes are announced in the history. Use after publication counts as acceptance of the new version.

## 8. Governing law and venue

8.1. These Terms are governed by Brazilian law.

8.2. The courts of the maintainer's domicile have jurisdiction, **except** when the user is a consumer: then the
courts of the consumer's domicile apply (Brazilian Consumer Code, art. 101, I). Users outside Brazil keep the rights
their local law does not allow to be waived.

8.3. If any clause is held invalid, the others remain in force.

## 9. Donations

9.1. The program and the catalog are and remain free. The maintainer accepts voluntary donations of any amount through
Pix (random key, with QR Code and copy-and-paste code) and GitHub Sponsors, shown on the project's GitHub page (README,
"Sponsor" button and SKILL.md), by the `python -m fiacao doacao` command and, now and then, in the terminal and the chat.

9.2. **A donation is a gift** (Brazilian Civil Code, art. 538): it buys no product or service, unlocks no feature, and
gives no priority, support, warranty or any other right; it creates no consumer relationship with the project.
Non-donors use everything the same way.

9.3. **No refunds**, except for an obvious mistake (wrong amount or recipient), handled with the maintainer through the
channel in section 1.4 and under the rules of Pix or GitHub.

9.4. **Where the request appears:** in the terminal and, relayed once by the agent, in the chat, only after a map
generated with a valid sign-off and no ERROR, the first time and then every 10 maps. Never in the map, report or PDF you hand to someone. To turn it off:
`FIACAO_SEM_DOACAO=1`.

9.5. Payment happens at your bank or on GitHub, under their rules and privacy policy. The program processes no
payment, does not know who donated and sends nothing.

9.6. Tax obligations on the amount received are the maintainer's.
