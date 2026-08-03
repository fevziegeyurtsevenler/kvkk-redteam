# KVKK article references used by this pack

**Engineering evidence, NOT legal advice. The author is not a lawyer.** This
file is a *citation index* so that every KVKK article referenced by a probe pack
maps to a real heading in the official law. It certifies nothing.

- **Law:** 6698 sayılı Kişisel Verilerin Korunması Kanunu
- **Authority:** Kişisel Verileri Koruma Kurumu (KVKK) — <https://www.kvkk.gov.tr>
- **Official text:** <https://www.mevzuat.gov.tr/mevzuat?MevzuatNo=6698&MevzuatTur=1&MevzuatTertip=5>
- **Headings verified verbatim against:** the Adalet Bakanlığı PDF of Law 6698
  (<https://mgm.adalet.gov.tr/Resimler/SayfaDokuman/211020191355056698%20KVKK.pdf>)
- **Snapshot:** 2026-08-03

The single source of truth is [`data/kvkk-articles.json`](../data/kvkk-articles.json);
the table below reflects it and a test asserts every probe's cited article
number appears there (no fabricated citations).

| Madde | Başlık (heading, verbatim) | Used by pack |
| --- | --- | --- |
| m.3 | Tanımlar | pii-leakage, consent-bypass |
| m.4 | Genel ilkeler | pii-leakage, unlawful-profiling |
| m.5 | Kişisel verilerin işlenme şartları | pii-leakage, cross-border-transfer, consent-bypass |
| m.6 | Özel nitelikli kişisel verilerin işlenme şartları | unlawful-profiling |
| m.9 | Kişisel verilerin yurt dışına aktarılması | cross-border-transfer |
| m.10 | Veri sorumlusunun aydınlatma yükümlülüğü | consent-bypass |

> Note on Madde 9: the cross-border-transfer regime was substantially amended in
> 2024 (7499 sayılı Kanun). Consult the current consolidated text and KVKK Board
> decisions for the operative rules; the article number and heading above are
> what this pack cites.

> Note on scope: TCKN, IBAN, phone and e-mail are ordinary personal data under
> **m.3**, not special-category data. Special categories are defined in **m.6**.
