# legal/: terms, privacy policy and per-institution agreements

Status: **version 2 of 28.12.2026 (terms, privacy, data user agreement; the volunteer agreement is still
version 1), mechanism built (`app/agreements/`), deployed 14.12.2026.**
The folder is still called `drafts/`; these are the texts imported on the site.

## What is here

`drafts/<slug>/uk.md` are docs-module bundles (see `app/docs/AGENTS.md`). Ukrainian is the
base language and prevails; `en.md` is the translation. They are kept in
the repository (not in a scratch folder, as AGENTS.md suggests for ordinary guides) because the
legal texts need a reviewable history. On the site they become **locked** pages in topic `general`.

| Slug | Who accepts | Per institution |
|---|---|---|
| `terms-of-use` | every user (registration; existing users at next login) | no |
| `privacy-policy` | every user, together with the terms | no |
| `volunteer-verifier-agreement` | `ct_verifier`, `pam_verifier` | yes |
| `data-user-agreement` | `analyst`, `manager` (superset of the volunteer one) | yes |

## Sources and decisions

- Earlier discussion: Claude session "НЕ ВИДАЛЯТИ - Ліцензійна угода для Біомон" (Oct 2026):
  operator is Iurii Strus personally; data belong to the institution; biomon is not an archive
  (originals deleted after verification), uploads at own risk.
- Notion task "Правовий режим даних biomon: ліцензія на дані парків + авторські права".
- Base for the agreements: FZS Ukraine *Data Sharing Agreement* v0.2 (Dec 2026, under review,
  `DataSharingAgreement_Review_202610.docx`). Adapted, not copied: it is an FZS ↔ protected-area
  contract; ours is an individual's undertaking towards the data owner. Taken over: definitions
  of sensitive data / derived model / commercial purpose, purpose limitation (6.5), no transfer or
  publication without written consent (7.1, 9), no commercial use (7.2), sensitive-data
  generalisation options (7.4), authorship and acknowledgement (8), security of copies (5.1),
  obligations surviving the end of access (10.4).
- Owner's decisions (14.12.2026):
  1. FZS is not mentioned. The data owner, from biomon's point of view, is the institution that
     uploaded the data or on whose behalf it was uploaded.
  2. Verifiers sign per institution that owns the locations they see, public locations included
     (most public locations belong to Roztochya Nature Reserve).
  3. Rights granted after launch wait for a signature automatically. Existing rights keep working
     until the admin presses "request signature"; then they wait too.
  4. A new text version does not invalidate signatures; the admin asks for re-signing.
  5. Terms of use and privacy policy are done now, together with the agreements.
  6. Ukrainian text prevails.

## Version 2 (28.12.2026): what happens to images

Since 28.12.2026 the nightly cleanup deletes only empty and human-only series; thumbnails of the rest stay
(`species.keep_photos`, WORKLOG 2026-12-28). Changed: terms 5.1, privacy policy section on people in images, data
user agreement 9.2, guide `data-access-and-security`. Nobody was asked to sign again; the owner will send the new
version for signature later. If the admin ever ticks "keep photos" for people, the privacy policy must change first.

## Mechanism as built (app/agreements/, 14.12.2026)

- Tables (main DB, migration `a1c4e7f20b13`): `agreement_signatures` (user, kind
  terms/volunteer/data, institution ids and names as signed, document slugs + DocRevision ids,
  typed name, time, IP, user agent), `agreement_grandfathered` (rights that existed before launch,
  per user and institution, at the level they need), `agreement_invites` (admin presses).
- Rule (`app/agreements/core.py`, `evaluate`): a person with the `analyst` role (managers
  included) needs the **data** agreement for every institution where they hold any
  `can_view/export/manage_*` flag; everyone else with flags needs the **volunteer** agreement
  there. Verifiers (directly or through the hierarchy) also need the volunteer agreement for the
  owners of public locations (`visibility_level = 0`) in their module. A data signature covers a
  volunteer need. Admins need nothing.
- Gate: the host `User` helpers (`allowed_institution_ids`, `module_institutions`,
  `export_institution_ids`, `export_institutions_for`, `manage_institution_ids`,
  `export_institutions`) drop institutions not covered by a signature or a grandfathered row, so
  shared-ct and shared-pam follow without changes. `has_role('ct_verifier'/'pam_verifier')` is
  false while an owner of public locations in that module is uncovered. The raw flags are left
  alone, so the admin forms still show what was granted.
- **Fail-closed for new rights, fail-open for outages:** a new grant waits at once (no hooks in
  the admin code needed). Nothing is withheld when `AGREEMENTS_ENFORCED=false`, when the text of
  the needed agreement is not on the site, or when ct_db / pam_db cannot be read (public owners).
- Admin `/admin/users`, column «Дії» (admin only): ✍ chip with counts and a tooltip listing the
  institutions; «Запросити підпис» when some rights are grandfathered (pressing deletes those
  rows, so the rights wait too, logs an invite and emails the person), «Нагадати про підпис»
  when rights already wait. ✍ ✓ when everything is signed.
- Person: banner on every page while something waits; login redirects to `/agreements/sign`
  once; the sign page shows one block per kind with the institutions, a scroll box per text, a
  checkbox enabled after scrolling to the end, and a typed name. A hidden snapshot of the pending
  list makes a stale page fail instead of signing for a different list. Signed copies in the
  profile («Угоди») render the exact DocRevision that was signed.
- Terms of use + privacy: registration checkbox now links both texts and records a `terms`
  signature. Existing users are asked at the next request only when
  `TERMS_ACCEPTANCE_REQUIRED=true` in `.env` (default off; owner decides when).
- Known limitation: the CT `role_required` decorator admits higher roles, so an analyst whose
  ct_verifier is withheld still opens /identify. Their institution rights are withheld anyway and
  the banner asks them to sign.
- Viewers with institution links but no flags need nothing.
- Harness without any production DB: `scripts/agreements_ui_harness.py` (port 5087).
  Tests: `tests/test_agreements.py`.
- Deploy: `git pull` → `flask db upgrade` → `flask docs import` of the four bundles →
  `python -m scripts.init_agreements --apply` (grandfathers every existing right, locks the text
  pages) → `kill -HUP`. The grandfathering must come before the HUP: the new code withholds every
  right that is neither signed nor grandfathered.

## Settled after the first draft (14.12.2026)

- Hosting: Hetzner Online GmbH, Germany (named in the privacy policy).
- Retention: signatures 3 years after access ends, contact-form messages 2 years. Accepted by the
  owner as a working default, not checked against any legal requirement.
- Volunteers may show a single photo or recording to a specialist privately to get an
  identification (volunteer agreement 3.3): personal message only, no location, institution or
  date, the specialist is asked not to keep or forward it, only the frames needed.
  The same exception is in the data user agreement (section 5, after the list), so analysts and
  managers are not stricter than volunteers.
