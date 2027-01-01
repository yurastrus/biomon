# WORKLOG — biomon

> Note: entries from 2026-08-14 on are written in English per the global
> documentation-language rule; earlier entries stay in Ukrainian as written.

## 2027-01-01: full restore test of the nightly dumps; local copy of all databases for development

- Why: after the incident of 2026-12-31 the owner wanted proof that the backups rebuild everything (data, triggers, functions, keys, rights).
- Restored the dumps of 02:30 UTC (9 databases + roles) into a new cluster in WSL (same PostgreSQL 16.16 and PostGIS 3.4.2 packages as the server):
  0 errors. Method, numbers and commands: `scripts/restore_test/README.md`.
- Proof: a new dump of each restored database equals the backup (4 byte for byte, 4 after sorting rows, geodata differs in how one CHECK prints a number).
  Against live (read only): no object missing; table hashes equal except ct_db rows changed after the dump. Triggers and foreign tables work,
  16 main pages of biomon answer 200 on the copy. Google Drive holds the same 20 files.
- Gaps found: the dumps lack database owners and per-database settings (`pg_dump` without `--create`); no step in `backup-run` for `postgresql.conf`,
  `.env`, nginx, photos, audio; only two nights are kept, on Drive too. Nothing was changed on the server.
- `scripts/local_db.py` runs the site (port 5002), a script or a migration on the copy and refuses any other cluster. Tests: `tests/test_local_db_launcher.py`.
- Rejected: pgserver (no PostGIS) and port 5440 (the foreign tables point to 127.0.0.1:5432, so the copy uses 5432 like the server).
- Same day, owner's choice: the nightly dump now runs `pg_dump --create` (server-ops repo, pulled on the server; first night 2027-01-02).
  Tested in a temporary cluster: owners and settings come back, a repeated restore stops at `CREATE DATABASE`, the scratch recipe leaves ct_db alone.
  Such a dump switches to its own database by name, so the runbook commands were rewritten. Retention unchanged (owner's choice).
- Still open: more nights, hourly dump, a read-only user for the tunnel (Notion card of 2026-12-31).

## 2026-12-31: report maps, red circles with a white halo (CT and PAM)

- The owner could not make out the grey circles among the grey ponds and the black boundary. Of four trials (current, black, grey with outline,
  red, each with a halo) they chose red: `MARKER` #D62839, opaque, thin black outline, 1.3 pt white halo; it prints as a dark grey (level about 96
  against 217 of the ponds). Charts stay grey. Map PNGs now carry a palette (greys and tints of the red), built without Pillow's `quantize`, which
  turned the white of the page into 252.
- Tests: 182 passed (figures, CT and PAM reports). Reports rendered from saved data and looked at page by page.
- Deployed 2026-12-31 21:05 UTC with the owner's approval, HUP only, databases untouched: biomon 0c189fe (shared-ct 51de865, shared-pam 12b6b18),
  myproject 6fd3097. Rollback: biomon ff8c784, myproject 58334af. Full RSNR reports built on both sites afterwards, read-only.
- Open: Roztochya recorders run on Kyiv winter time (UTC+2) while file-name time is read as UTC, so hours in the PAM report are 2 h late there;
  the clocks of the other institutions are unknown. Waits for the owner's go-ahead.

## 2026-12-31: agreement signing windows extended by 14 days (data change, no code)

- On the owner's request `agreement_deadlines.deadline` was moved by 14 days for the 53 people whose window closed on 01.01.2027: 471 rows to
  15.01, their 25 later rows from 07.01 to 21.01. The 6 people with only a 07.01 row (VYNLIS) were moved to 21.01 later the same
  evening, also on request (copy before it: `before_six.sql`). No letters were sent, as the owner asked.
- One transaction with checks (53 people, 502 rows before and after, nothing but `deadline` changed), rehearsed with a rollback first.
  Copies on the server: `~/backups/manual/agreement_deadlines_20261231` (`before.sql` = the table, `full_db_before.sql.gz` = the whole main database).

## 2026-12-31: INCIDENT: a test run dropped the live main database; restored from the nightly dump

- **What:** about 18:54-19:00 UTC an agent session exported the real `.env` into the shell and started pytest. `DATABASE_URL` is a tunnel to
  production, `tests/conftest.py` used `setdefault`, so the fixtures ran `create_all`/`drop_all` on `biomon_project_db`. 20 of 21 tables were gone
  (only `alembic_version` stayed), the site answered 500. ct_db, pam_db, geodata and sdm_db were not touched (no row stamped in that window).
- **Restored** 19:37 UTC with the owner's approval from `biomon_project_db_backup_20261231_023001.sql.gz` in one transaction. Row counts of all 21 tables
  equal the dump, 32 foreign keys, sequences and grants are back; pages answer 200, no errors in the log afterwards.
- **Possibly lost:** changes in this database between 02:38 and 18:54 UTC (accounts, roles, signatures, instructions). None seen in the application log,
  but it does not record everything, and the nginx log needs sudo. No WAL archive exists.
- myproject reads five tables of this database through `biomon_server` (postgres_fdw), pam_db reads `institutions`: all answer with the restored row counts.
- Copies kept in `/home/yura/backups/manual/biomon_main_incident_20261231` on the server.
- **Guard:** `tests/conftest.py` now assigns the in-memory address and stops the run when any `create_all`/`drop_all` would reach another database
  (`tests/test_conftest_guard.py`). Branches and checkouts without this commit are not protected yet.

## 2026-12-31: one publication-level look for the CT and PAM reports; CT report open to analysts and managers

- `report_figures.py` draws every map and chart, an identical copy in shared-ct and shared-pam. Rules: `REPORT_FORMAT.md`, "Figures".
  Black and grey only and maps in the manner of the Roztochya Chronicle generator, both at the owner's request.
- Rejected: colour per group (lost in black-and-white print), several species in one frame, forest compartments on maps (only RSNR has them in geodata).
- New external request at build time: OpenStreetMap vectors from Overpass (only the rounded map frame), cached a year; falls back to tiles, then to white.
- PAM: species texts first, then maps two to a page (36 to 31 pages); long tables repeat their header.
- Access: the CT report now follows the PAM rule (analyst, manager, admin; own institutions; exact coordinates only for admin and managers of the
  institution). Page, preview, start, status, both downloads and hub card are tested for allowed, refused and anonymous users in both modules.
- Checked: 7 reports on real data (RSNR with and without comparison, SHNNP, YNNP), every page looked at; both merge orders in Word, 64 pages,
  numbering and references right; long names, 24 months, no network. Databases were only read for this.
- Tests: whole suite 4146 passed, 5 failed, all known before: two in `test_pam_audio_worker` (species list), three PAM hub tests that need `.env` in a worktree.
- Noticed, not changed: the hour-of-day charts of PAM look 2-3 h late (day birds active about 7-23 h). File-name time is read as UTC; the owner must
  confirm whether the recorders run on UTC or on local time.
- Deployed 2026-12-31 about 21:00 UTC on the owner's request, HUP only, no tables, no packages: biomon ff8c784 (shared-ct 75cffa4, shared-pam a3e7787),
  myproject 58334af (shared-ct only; its shared-pam stays at f5bd0a2, which has no report). Rollback: biomon 96b73bd, myproject fa7198e.
- Checked on the servers with read-only databases: page and card per role, 403 for a foreign institution, full RSNR 2026 reports built on both
  sites (CT 20 s, PAM 34 s), the Overpass background works from the server.
- myproject: hubs and export previews answered 500 for managers and analysts since `can_export` was replaced here on 2026-09-03; fixed and
  deployed the same evening (fa7198e). A column change in `user_institutions` needs myproject's foreign table and model in the same deploy.

## 2026-12-31: PAM report, stage 2: own thresholds, arrival dates, text per species, "Що доробити" file

- New in shared-pam: `report_thresholds.py`, `report_phenology.py`, `report_todo.py`. Rules in `app/pam/README.md`.
- Own thresholds: verification gives 0.10 for five species (corncrake, great reed warbler, three frogs). The votes come from a few places;
  at 0.10 the reed warbler "occurs" at forest recorders, so the floor is 0.50. Yearly numbers stay comparable: these species are stored from 0.10 in every year.
- Arrival: "first detection" was rejected, single false detections precede the real arrival by weeks; the rule needs sustained activity.
  First activity after 31 May is not called an arrival (swift 20.06, pied flycatcher 30.06 on RSNR 2026).
- The to-do file is separate and ordered by three levels, no score. If it fails the report is still delivered.
- RSNR 2026 now has FrogNET 3 detections (another session imported them the same day); the note of stage 1 below is outdated for RSNR.
- Mostly rejected by verifiers at the score in use, marked in the report: Pelobates fuscus 0/619, Pelophylax lessonae 15/460, Bufotes viridis 30/461, Bufo bufo 17/55.
- Noticed, not changed: `pam_analytics_calculator._get_species_confidence_thresholds` also reads superseded evaluations; Ardea cinerea (0.18) and
  Rana arvalis (0.78) keep a threshold that a newer calculation withdrew.
- Checked: RSNR 2026 automatic and verified with comparison, Apr-Jul 2026 in English with shifted points, all with to-do files, rendered by Word. pam_db was only read.
  Run through the page in the harness (port 5084): the to-do link appears next to the report.
- Tests: `tests/test_pam_report_stage2.py` (42). PAM set: 1433 passed, 2 failed (`test_pam_audio_worker` species list, failing before); one more failure (decimal comma in `test_pam_report`) fixed and the report tests rerun.
- Deployed to biomon 2026-12-31 18:32 UTC on the user's request (with stage 1 and the minimum-detections change): shared-pam 658cabf, biomon 96b73bd, HUP only,
  no tables, no packages. Page answered 200 during the whole reload; a control report was built on the server. Rollback: shared-pam c9ab0e9.
  Of 43 analysts 10 have PAM access and 9 can open the page (the institution of the tenth has no PAM locations yet).


## 2026-12-31: CT report deployed to biomon and myproject

- Approved by the owner. shared-ct 8c0e876, biomon 3409dd5, myproject 30ab207; both apps reloaded with HUP at 18:14 UTC. No init script.
- **shared-pam was left at c9ab0e9 on the biomon server on purpose** (`git status` there shows `M app/pam`): the approval covered the CT
  report, while the newer PAM code also opens the PAM report to analysts and managers. To deploy it: `git submodule update app/pam` and HUP.
- myproject also received two earlier shared-ct commits (/identify: AI filter counters), already live on biomon.
- Checked on the server as admin before the reload: page, /identify and its API, a real RSNR 2026 report and the to-do file downloaded in
  both apps (16 s each); a manager and an anonymous visitor are redirected. After the reload both sites answer, no errors in the journal.
- Full biomon suite after the merge: 4059 passed, 5 failed, none in CT. Two (`test_pam_audio_worker.py`, BirdNET species list, 492 against
  493) also fail on master; three PAM hub tests fail only in a worktree without `.env`. myproject: 235 passed.

## 2026-12-31: CT report, second stage: non-native, groups, lost days, species not found, "to do" file

- Approved by the owner after the first stage. Rules: `app/camera_traps/REPORT_FORMAT.md`, section "Second stage".
- New code: `report_extra.py`, `report_todo.py`; the page offers a second link when the job is done.
- RSNR has no deployment with dates in ct_db for 2026, so its report cannot name causes of lost days. SHNNP 2025: 220 of 2965 days lost,
  all "data not handed over".
- Rejected: a network-wide detection probability (it would assume the species lives at every camera); a probability from fewer than
  10 locations (fallow deer would get 68 % per week from a few places with dense herds).
- Exact places of people are still not printed: the owner has not answered.
- Checked: 94 report tests and the other camera-trap tests (1453 passed, 26 skipped); PAM and the rest of the suite not run. Real data
  read only: RSNR, SHNNP, institution 11 (English). DOCX opened in Word, page in the browser with both downloads.
- Merge repeated with the new PAM layout (shared-pam e682414), Word Insert File, both orders: 27 tables, 49 figures, 14 references, all
  right after one field update; each report is one chapter (1.1-1.12 and 2.1-2.7). Clipboard paste still not tried on this side.
- No database change, no new package. Not pushed, not deployed.

## 2026-12-31: CT report: past years, distances between locations, layout that merges with the PAM report

- First stage of the owner's request. Rules and reasons: `app/camera_traps/REPORT_FORMAT.md`, section "Decisions (2026-12-31)".
- New: comparison with past years (switch, on by default; first year selectable), distances per species beside those of the camera network,
  filled/hollow species maps, new and missing species, table by habitat, totals for people, vehicles, dogs, cats and livestock.
- Code: `report_compare.py` (windows, matching, bootstrap), `report_ct.py`, `report_kit.py`, `report_routes.py`
  (`/api/report/compare-years`), `ct_report.html`. `report_kit` now builds large tables in linear time: writing a DOCX took 70 s
  because python-docx looked up every cell from the start, and `repeat_table_header` had never worked (now `w:tblHeader`).
- Season limits (1 November, 1 May) come from the survey dates in ct_db.
- Printing exact places of people is not done: the owner has to decide. Zones and elevation are left out, no layer was at hand.
- Seen in RSNR data (winter 2025/26 against 2024/25): wild boar 4.96 to 0.49 records per 100 camera-days, intervals do not overlap,
  also on the 13 matched points. The other common species are within the error.
- Checked: all camera-trap tests (1534 passed, 26 skipped); PAM and the rest of the suite not run, no code there changed.
  Production data read only for RSNR, SHNNP, institution 11 (winter) and 18 (no past data). DOCX opened in Word, fields updated.
  Page in the browser with a real build.
- Merging with a PAM report tried in Word in both orders: captions continue and all references are right after one F9. It was done through
  Insert File and FormattedText; a clipboard paste could not be automated and was not tried by hand. The PAM report used still had its
  old headings, so its sections became separate chapters until PAM takes the same layout.
- `scripts/preview_ct_report.py` takes `single | multi | <first year>` as the last argument.
- No database change. Branches `report-multiyear` (shared-ct) and `claude/ct-report-multiyear-c271f3` (biomon). Not pushed, not deployed.
- Next: second stage (entry above).
## 2026-12-31: PAM report, stage 1: common layout, distances, share of locations, comparison with earlier years

- User's task (relayed by the monitoring-programme session, PAM only). New `report_metrics.py` (pure rules) and `report_compare.py` (SQL + tables),
  DOCX restructured under one Heading 1, column order agreed with the camera-trap report session. Rules in `app/pam/README.md` and `REPORT_FORMAT.md`.
- User's decisions: a verified-only report lists confirmed species but takes yearly numbers from automatic detections; Red Data Book species
  need a confirmed detection even in the automatic mode; the minimum has to be reached in one year only.
- Found on real data: RSNR 2026 was never run through FrogNET (6,352 / 35,220 / 76,524 amphibian detections in 2023 / 2024 / 2025, none in 2026).
  A plain comparison printed "0, lower" for every frog. Such years now show a dash and the report names the missing classifier.
- A bootstrap of zero detections gives the interval [0, 0], which made any absence "lower"; the upper bound is now 3 / effort.
- Checked: samples RSNR 2026 (verified and automatic, with comparison) and Jun-Sep 2026 in English with shifted points, rendered by Word;
  a run through the page as an analyst; merge of the PAM report into a camera-trap report in Word (range copied without the title page, fields
  updated): tables 6-11, figures 21-29, references follow. pam_db was only read.
- Tests: `tests/test_pam_report_compare.py` (33). PAM set with manager-scope and CT report tests: 1471 passed, 2 failed (`test_pam_audio_worker` species list, failing before this work).
- Not deployed. Next: stage 2 (per-species threshold, arrival and vocal-activity dates, short text per species, separate "Що доробити" file).

## 2026-12-31: PAM report: minimum detections, open to analysts and managers, Red Data Book species first

- `/pam/report` has a slider "Мінімум детекцій виду", 1 to 100, default 5 (user's request). The unit is a detection, not a detection day:
  the user said detections. It applies after the other filters, so with "verified only" it counts confirmed detections.
- Effect on production data for 2026 (read only): verified RSNR 4 species at 1, 2 at 5; POTELYCH 13 at 1, 6 at 2, 1 at 5; CHNNP, ZKNNP and
  azazellj have one confirmed species each and get none at 5. The page says so and asks to lower the minimum. Automatic RSNR at 0.95:
  163 species kept, 43 left out.
- Access: analysts and managers for the institutions they have PAM access to (before: admin only); the hub card follows the same rule
  (`can_open_report`). View access is enough, the export flag is not asked for. The CT report is unchanged, still admin only.
- Someone who does not manage the institution gets coordinates shifted by 100 m, on the preview map and in the DOCX (theft rule).
- Red Data Book species: section before the species list, first among the maps, all of them in the seasonal and diel charts. All filters apply.
- New column "Детекц." in the species table; column widths fixed so that dates in the Red Data Book table do not wrap.
- Checked: `tests/test_pam_report.py`, harness `report-ui` as an analyst (`/__login/analyst`), sample DOCX files opened through Word.
  No database change. Not deployed yet.

## 2026-12-31: PAM import: each species by its own threshold

- `/pam/import` has a switch. Default "За порогом виду": a detection is imported if its confidence is at or above
  `species.audio_min_confidence`, read from pam_db for every batch. Fallback "Один поріг для всіх": the old slider, 0.25 by default.
- Lives in the importer: `PAMImportProcessor(threshold_mode='species' | 'single')`. The class default is `'single'`, so scripts that pass
  only `confidence_threshold` work as before. The API applies `'species'` when the form sends no mode and answers 400 to an unknown one.
- A species new to the table is added by the import first and so has the column default 0.9, as in the audio worker.
- The role floor (0.25, admins 0.1) holds only for the one-threshold mode: it keeps people from bringing back the scores removed on
  2026-12-25, while the species thresholds are set by an admin and some frogs have 0.1 on purpose.
- Perch is refused in the automatic mode (page switches to one threshold, API and class give an error): the thresholds were set for
  BirdNET-type scores. BirdNET and FrogNET both write `confidence` and are covered, also through Raven tables (species by English name).
- Rows without a confidence are kept in both modes, as before. The season of a species is not applied (owner's decision).
- Checked in a browser with real imports into a throwaway PostgreSQL (`scripts/pam_import_ui_harness.py`, port 5095), 1200 and 375 px, uk and en.
- Same day, owner's request: "Версія BirdNET" is preselected as BirdNET 3.0, analyzer 3.0.0, on the page and in the API when the form sends
  no version (`classifier_versions.IMPORT_DEFAULT`). The class default for scripts stays 2.4. Files with `model` and `analyzer_version`
  columns keep their own version (FrogNET CSVs, tested); a file with `model` alone takes the choice of the form, as before. The hint now
  says to choose 2.4 for files made by 2.4: labelled 3.0, their scores would replace the existing ones.
- Full test suite before the merge: only the two failures named below. Three hub tests need a reachable pam_db, and long runs lose the
  in-memory SQLite (4 random failures); all passed when run again. Deploy: `shared-pam`, then the pointer in biomon; no database change.
- Seen, not fixed: two tests in `test_pam_audio_worker.py` expect 493 species in the server list, which has 492 since Pavo cristatus was removed.

## 2026-12-30: /identify: AI filter counts refresh when the list is opened

- The numbers next to the species were rendered with the page and changed only on reload or on a scope change. Now every opening of the
  list asks `/api/identify/ai-species` again: the list opens at once with the old numbers and they are replaced when the answer arrives.
- Cost (speed baseline of 2026-12-10, production): 345 ms for all institutions, 5-255 ms for one. Rejected: refreshing after every
  answer, which would run the same query for each series even when nobody looks at the list.
- The refresh never changes the filter: a selected species that ran out stays with (0). Search text, scroll position and highlighted row
  survive the redraw; if the server cannot compute the counts, the old ones stay.
- The number of the selected filter also goes down with "Залишилось" after every answer (same browser counter, no extra request).
  Both numbers agreed on production for 30 filters, all institutions and institution 18 (read only). Deployed the same day.
- Checked in the `identify-hotkeys-ui` harness (its fake counts now fall with every call). No database change. Deployed 2026-12-30 (pull + HUP; page and list endpoint checked on production).

## 2026-12-30: PAM verification: "greatest benefit" is the default segment order

- `/pam/verification/verify` opens with "Найбільша користь (за пріоритетами)", listed first; `?sort_by=consensus` opens the other order.
  The label of the other order lost "(звичайний режим)", since it is no longer the usual one.
- Page only: the API without `sort_by` still serves the consensus order, because the page always sends `sort_by=benefit` itself.
- Links without `sort_by` (hub, reminder emails, flagged list, comments, map) now get the benefit order; `preferred_segment_id` still comes first.
- No database change. Deployed 2026-12-30 (pull + HUP); page checked on production in both languages as admin.
- Cost: the benefit query takes about 1.5 s on production (admin, no filters) against 0.06 s for the consensus order; the page prefetches the next segment.

## 2026-12-30: PAM sample upload: 9 s clips by default, several species by tick boxes

- `/pam/verification/sample-upload`: clip length 3 or 9 s (5 and 10 removed), default 9 s with start shift -3 s, as the server cutter does.
  Changing the length sets its shift (3 s goes with 0): 3 s with -3 would contain no detection at all. The segment-window page keeps 3/5/10.
- Species are tick boxes. Ticked ones go above a line and survive search, taxonomy filters and location changes; one without detections at
  the chosen locations is greyed out and not requested. Up to 20 species, for the server, the local folder and the gap picker.
- The sample size is now per species (the gap picker keeps it as the total). `_partN` in clip names is shared across the species of a plan:
  names do not hold the species, so two species in the same second with the same score would have been refused as duplicates.
- The queue filter for a fresh sample accepts up to 20 species' worth of segment ids (was one species).
- Harnesses `pam-local-export-ui` and `pam-sample-link-ui` were broken since locations got an ecoregion; fixed. No database change.
- Checked: tests, page in the harness, gap SQL with two species on pam_db (read only). Deployed 2026-12-30 (pull + HUP; page and a two-species plan checked on production).

## 2026-12-28: CT gallery of all series; flag in the gallery; returning a series for identification

- `/camera-traps/gallery` has a switch "favourite photos / all series". "All" = closed series whose photos are still on
  disk (`photos.status = 'completed'`), so it grows from today's rule that only empty/human series are deleted. Filters:
  species (with counts), institution / ecoregion, dates; they stay in the address. Series are loaded 24 at a time.
- Access as elsewhere (`get_institution_filter`). People who manage nothing do not see empty/vehicle/human series, nor a
  series where a person was identified next to an animal. SQL in `app/camera_traps/gallery.py`; the old route computed
  the consensus in Python and ran two queries per photo.
- Flag button in the gallery (ct_verifier and up). The flag endpoint now checks that the user may see the series.
- ↻ on `/admin/flagged`: `observations.min_voters` = voters + leader's voters + 1. Alternatives rejected: dropping the old
  votes (loses people's work and skews verifier records) and raising the weighted lead (statistics rank by head count, so
  the old species could still win). Limitation: at an institution with few verifiers the series waits until enough new
  people vote.
- Deploy: `scripts.init_return_for_identification --apply` BEFORE the code (the model declares the column), then
  shared-ct -> pointers in biomon and myproject. Harness `scripts/ct_gallery_ui_harness.py` (port 5094).
- **Deployed 2026-12-28 on biomon and myproject:** column added, both hosts smoke-tested before the reload, 200 after.
- Later the same day: gallery species list shows counts in their own column (deployed); `/admin/flagged` got tick boxes,
  "select all" and "return selected to the queue" (`POST /admin/flagged/return-selected`; unticked series keep their flag;
  the comments of returned ones stay in the log). No database change. Deployed.
- Then a text filter on the same page (login, place, species, comment, date; every word must match). It only hides cards:
  ticks stay, "select all" works on the shown cards, the bar and the confirm say how many ticked cards are hidden.

## 2026-12-28: Nightly CT cleanup deletes only empty and human series

- Owner's decision: thumbnails of meaningful series stay on the server for good; originals are still deleted.
- `background_tasks._disposable_ids`: a series is archived only if ALL accepted species have
  `species.keep_photos = FALSE` (new ct_db column, now -1 empty and -5 human). A config list was tried first and
  dropped: two hosts would each need a copy, and the owner wanted to change it on the site.
- "Keep photos" is a column (read only) in the table on `/admin/species` and a checkbox in the edit form (owner: one
  click in the table is too easy to do by accident). Saving without the tick first shows how many completed series
  and photos will go. A form without the hidden marker never changes the value. The edit page now also opens for
  negative ids (empty, cow, ...), which `<int:>` rejected with 404.
- `scripts/init_species_keep_photos.py --apply` BEFORE the code (the model declares the column).
- Human is unticked because the published privacy policy promises deletion after verification.
- Kept series stay `completed`; the night job removes only their originals (`_delete_kept_originals`).
  Favourites, flagged series, "Other species" and "not identifiable" with < 5 voters are protected as before.
- The admin estimate uses the same rule.
- Deployed 2026-12-28 09:49 UTC on biomon and myproject (column first). Read-only check from myproject: tonight 94 series,
  1,093 photos (empty/human only); 530 other completed series are kept.
- Texts updated and published the same day: terms, privacy policy, data user agreement (version 2 of 28.12.2026) and the
  guide `data-access-and-security`, uk + en. Nobody was asked to sign again: the owner will send version 2 for
  signature later. The texts promise a notice on the site and consent at the next login for substantial changes.
- Not done on purpose: already archived series are not restored (needs a script matching the local archive to rows).

## 2026-12-28: Estimate, keeping CT thumbnails of non-empty series forever (no code change)

Question: nightly cleanup would remove only series finished as empty; other finished photos keep the thumbnail only.
Measured on prod (read-only): 924,541 photo rows; finished 788,326, of which empty 547,012 and non-empty 241,314;
pending 136,215. Thumbnails: mean 211 KB (189 KB on finished non-empty ones).
Result: thumbnails of all finished non-empty photos = about 47-55 GB, about 31k of them already on disk, so
re-uploading adds about 40-47 GB. Volume: 97 GB free. Growth about 50 GB/year at the 2026 upload volume.
Note: restoring from a local archive needs a matching script (original_filename + captured_at + location);
a normal re-upload would create new unverified series.

## 2026-12-26: Telegram/Discord notices about finished uploads

- Owner's request: a message with who, when, where, institution, count, size and outcome after a photo batch and after new audio.
- `flask upload-notices` (`app/utils/upload_notices.py`), meant for cron every 15 min (:07, :22, :37, :52; every 5 min for the first minutes, the owner asked for less); Discord channel #biomon. It reads ct_db and pam_db
  instead of hooking the upload routes: batches closed by myproject or scripts are seen too, and audio has no "end of set"
  event. A set of audio = no new file for the location for 15 min; after a longer pause the rest comes as a second notice.
- One message per person and kind per run (a script closing 20 batches makes one message, problems listed first).
- State in `instance/upload_notices.json`; the first run only notes the current state. It moves on only after a messenger
  accepted the text (`send_notification_now`). A damaged state file raises instead of announcing everything again.
- Limits: the size of photos is what is stored on the server (the original size is not recorded); an abandoned photo batch is
  reported when the nightly cleanup marks it failed; for audio the server knows only the files it received.
- Preview: `flask upload-notices --dry-run --since-hours 80`. Tests: `tests/test_upload_notices.py` (pgserver).
- Deployed 2026-12-26 10:11 UTC: `git pull`, one manual run (created the state), cron line added (old crontab in `/home/yura/crontab-before-upload-notices-*.bak`). No DDL, no HUP.

## 2026-12-26: Server cutter: 3 s before the detection, the detection, 3 s after

- The owner had asked for 3 + 3 + 3 s; stage 3 (2026-12-24) cut 9 s from the detection on (shift 0). Now `audio_cut.clip_window`:
  shorter only at the edges of a recording. `segments.window_start_s` stores where the detection begins (3, less at the start).
- The audio worker was restarted on the new code at 08:51 UTC (`logs/restart_pam_audio_worker_20261226.log`); its clips are 9 s, window 3.
- Then all pending clips were recut once from the F: archive (owner's request, no site feature):
  `scripts/recut_pam_segments_from_archive.py`, `cut` locally, `apply` on the server. 1,568 server clips and 28,593 older ones,
  mostly bare 3 s. A clip was replaced only if its audio equals the new clip from the detection on (24,661 exact, 5,500 with
  correlation > 0.999: browser rounding or one channel of two). Votes, species and status untouched; 23,033 cached
  sonograms deleted, they are drawn again on first view.
- Left as they were, 25: 13 legacy clips linked to ANOTHER detection of the same species in the same recording (the sound is
  e.g. at 204 s, the link says 189 s); 2 toad clips of 10 s cut 3.5 s after the detection; 1 at the right place but
  correlation 0.991 (reason unknown); 5 whose old FLAC is damaged; 4 without a detection. Ids of the first 21 are in
  `logs/recut_pam_segments_20261226.log`.
- Then 21 of those 25 were fixed (owner's decision, `scripts/fix_pam_segments_left_by_recut.py`, 10:05 UTC): 12 relinked to the
  detection whose sound they hold (same species, recording and score; audio exact) and recut; 9 recut at their linked
  detection. 5456 (mallard) could not be relinked: no mallard detection at 210 s, so it now shows its linked one, 93 s.
  All 7 votes kept; the 4 on the toad clips 29066 and 29142 were given on audio starting 3.5 s later. Old files:
  `/home/yura/backups/manual/pam_segments_left_by_recut_20261226`. Only the 4 clips without a detection remain old.
- Checked: 30,202 pending, no file missing, window = min(3, start) everywhere, 60 random clips identical to the archive
  (`logs/verify_recut_...`, `logs/spot_recut_...`). Disk 162 GB, 57 GB free. Old clips were not kept: they are inside the new ones.
- The location field on the verification page got the border of the other filters (style.css forces #ccc on single selects only).

## 2026-12-26: PAM verification: faster filter lists, only the 3 s window plays

- Filter lists for verifiers were slow: every query's access condition was "public OR own institution" with two EXISTS,
  so Postgres read all 811 k recordings twice. Now one EXISTS over a location set (`segment_access_sql_for`). Same rows:
  0 segments differ for 19 institution sets on the real pam_db. Used by all PAM segment endpoints and the reminders.
- Only the 3 s to be verified play by default; the ↔ tick plays the whole clip and is cleared with every segment (owner's
  request: people confirmed what they heard outside the window). Icons with tooltips instead of text, one row.
- Found: the yellow lines marked the MIDDLE 3 s of every clip over 4 s, but all long clips start with the detection
  (9 s server clips since 2026-12-24; the 30 pending 10 s manual ones: 5 compared with the F: archive, offset 0.0 s).
  So the marked window was wrong. Fixed; votes given meanwhile were not changed.
- `segments.window_start_s` (migration 0024, `scripts.init_pam_segment_window`), NULL = 0, because the manual cutter has a shift.
- Tests: `tests/test_pam_segment_play_window.py`; full PAM run 2,360 passed, 2 failed: the species list count 493, which
  the parallel "Pavo cristatus" commit made 492 (not from this change). Playback checked in the browser, windows at 0 and 3 s.
- Deployed 2026-12-26 08:43 UTC (migration 0024, HUP, 25 of 25 probes 200; `logs/deploy_pam_segment_window_20261226.log`).
  Filter lists for a verifier on production: 1.2 s (2.5-4.3 s before), admin 0.2 s. No votes had been given on the
  server-cut 9 s clips, so the wrong lines affected no answer there.

## 2026-12-26: Location filter on the PAM verification page

- Request: after picking an institution, verify only chosen locations; several at once (added mid-task).
- `filter_location_ids` in next-segment, stats and filter-options (`_verification_location_filter`). The map links'
  `location_ids` was not reused: it goes through the detection and is fixed for the visit.
- Choosing another institution clears the picked locations: otherwise the impossible pair empties the species list and
  the species choice is lost. Locations do not narrow the institution list, so switching needs no clearing first.
- Institutions and locations come from one query (`_verification_places`). A separate one would have added about 1 s for
  non-admins, whose access condition already makes filter-options take 4.5-5.5 s through the tunnel (existing, not changed).
- The screenshot showed unreadable chips in the dark theme; styled for both themes (`pam_style.css` v77).
- Checked on the real pam_db read only (`scripts/pam_verify_filters_ui_harness.py`), real SQL in
  `tests/test_pam_verification_location_filter.py` (pgserver). No new strings to translate, no DB change.
- Deployed 2026-12-26 07:58 UTC (pull + HUP, 25 of 25 probes 200, checked on production as an admin and as a verifier;
  `logs/deploy_pam_location_filter_20261226.log`). A verifier's filter lists take 2.5-4.3 s there, as before the change.
- `sqlite:///:memory:` loses its tables after 300 s (pool recycle): a full PAM test run over 5 min fails one random test
  with "no such table: user", and a UI harness dies. The new harness uses a temporary file; the test config is unchanged.

## 2026-12-26: Verification segments drawn at random with local thresholds; audio leaves as a stream

- Why: files could leave the disk only after cutting, and cutting waited for an empty queue, so uploads stood on HTTP 507.
- Now: per detection a random draw against a threshold of species, 25 km neighbourhood and month (`app/pam/segment_rates.py`,
  README section). Cutting and deletion after every 24 files. All coefficients on `/pam/admin/segment-selection` (owner's request).
- Discussed and rejected: 24-hour or calendar-day batches with a counter; "3 best" clips per rare species (needs the end of
  the upload); database-wide thresholds (a corncrake gives 0.4 or 0.002 depending on month and place).
- Added while coding: species out of season take no budget; audio below 720 h a month counts as 720 h, so a few hours of
  recording do not take the whole budget.
- Preview on the 8,616 waiting files (read only): 390 segments (VERBA 224, BEECH 125, MIXED 41 so far), 0.6-2 s per portion.
- The existing pending queue and its order are unchanged. Tests: all PAM test files pass (1,293).
- Deployed 05:37 UTC (worker stopped 05:36, migration 0023, HUP; 12 of 12 probes 200). First run of the new worker 05:45-05:47:
  353 segments cut from 8,736 files, all files gone, free space 4.4 -> 57.5 GB. All five locations' files were marked "no copy".

## 2026-12-26: Five-location upload stopped by disk space; marked "no copy needed"

- Upload of VF1_VERBA, VL1_BEECH, VL2_MIXED, VL3_YAR, VL5_SOSNSHYL waits on HTTP 507 since 02:36 UTC: 4.4 GB free,
  limit 5 GB. The uploader retries every 15 min by itself.
- Cause: files can be replaced only after cutting, and the worker cuts only when its queue is empty (`run_once`
  loops first, `batch_ready` is asked after the loop). Its "disk is filling up" rule therefore never fires while
  files are queued. Not fixed, the queue empties in about 9 h.
- The uploader's "no copy" tick reached none of the five folders. On the owner's request 14,668 files were marked
  `no_copy`; every one has its original on F: (compared by name). The rest is marked as it arrives by a one-off on the
  server, `/home/yura/logs/pam_mark_no_copy_20261226.py` (every 5 min, ends when complete or after 72 h; a reboot stops it).

## 2026-12-25: PAM detections below the species thresholds removed

- 18,230,370 of 32.1 M rows deleted in two parts: below 0.25 (17,972,992), then below `species.audio_min_confidence`
  (257,378). Kept: rows linked to a segment, a verification or bat details, and eight species whose low scores are proven
  by verified segments (4 birds, 4 frogs). All eight have the threshold 0.1 now. The frogs were found
  by FrogNET 3, the model the server runs (owner; recorded for the 120,208 old frog detections, classifier 4): of their verified segments 113 of 121 below 0.25 and 97 of 104 at 0.25-0.5 are right.
- Copies, never to be deleted (owner's request): `/mnt/HC_Volume_104588395/backups/manual/pam_detections_below_*.csv.gz`
  with a README. `scripts/purge_low_detections.py restore <file> ["Species name"]` puts them back; tested on 20,000 rows in a
  rolled-back transaction.
- Indexes and table rebuilt (VACUUM FULL 38 s). Free space on `/`: 2.7 -> 6.4 GB.
- 38 species with the threshold 0.9 never scored that high and are left only where linked to segments.
- Import page: default 0.25, floor 0.25 for managers and 0.1 for admins, enforced by the server.

## 2026-12-25: BirdNET 3.0, classifier versions, FrogNET on the server (deployed 2026-12-25)

- Compared on 3708 verified segments (all drawn from 2.4 detections): at confidence >= 0.5 BirdNET 3.0 keeps 2125 of 2381 true and
  117 of 1327 false ones, 2.4 keeps 1979 and 499 (precision 0.95 against 0.80). Better in 14 of 18 species; Otus scops and
  Athene noctua are worse. About 2.5 times slower on the server.
- One current score per detection plus a version label, older scores in a history table (migration 0022, `classifier_versions.py`,
  rules in `app/pam/README.md`). Rejected: a score column per release (DDL for each release, every reader would have to choose) and
  a row per release (duplicates in every count, verification split between rows).
- Server: BirdNET 3.0 for all files; FrogNET only for files in frog season. Season dates are per species, for birds too (whole year now).
  Frog thresholds: 0.5 for the five reliable species, 0.99 for the other six.
- 143 thousand earlier frog detections are labelled FrogNET without a version, not BirdNET 2.4.
- Local GPU program: BirdNET 3.0 only. ONNX Runtime with TF32 changes 3.0 scores by up to 0.46; `NVIDIA_TF32_OVERRIDE=0` makes them
  equal to the server's (1248 of 1248).
- Checked: tests, migration on a copy of the production schema, both models on the server without writing to the database.
- Deployed 2026-12-25 14:14 UTC: migration 37 s, site answered 200 throughout. Real recordings processed on production in a rolled-back
  transaction (old scores to history, unmatched rows kept). Pages behind the login not opened after the deploy. First real upload not seen yet.

## 2026-12-25: First full round trip by a manager; download folders with coordinates

- azazellj uploaded 2937 files (22.9 GB, locations 564-566, Біла-Став-1..3); BirdNET had no failures, 30 790 detections, 475 segments cut.
- The owner downloaded all of them with the desktop window to `F:/1_Acoustic_recordings/3_New_unsorted_files/2_Processed`:
  names and sizes match the server for 2937 of 2937, a sample of 15 checksums re-read from the disk matches, all confirmed (`synced_at`).
- Folder names are now `ТО @ <name> @ <lat> @ <lon> @`, the archive's own convention (the `soundscape` repo parses it). Coordinates come
  from the existing `/api/pam/audio/locations`, so the server needed no change (`pam-audio-sync` commit 0df76c2, all 54 tests pass).
  Rejected: `<name>_<lat>_<lon>`, which no archive tool reads. The three folders already on the disk were renamed by hand.
- Біла-Став-3 ends on 2026-12-23 15:09, almost two days before the other two recorders: recorder stopped or files not uploaded, to be asked.

## 2026-12-24: Download tab in the desktop uploader (deployed 2026-12-24)
- Owner's request: see what waits on the server, download it into location folders, survive network loss, a pulled-out disk
  and power cuts, remember the folder, take first what the server deletes first.
- shared-pam: `GET /api/pam/audio/sync/summary` (per location: ready, processing, failed, copied, lost, expires_at);
  `sync/list` is ordered by deletion time and accepts `exclude` and `after`; file/ack limits 20000 an hour. No DB change.
- `pam-audio-sync`: `owner/download_engine.py`, `owner/download_tab.py`, loaded by `uploader/app.py` only when `owner/` exists,
  so the zip for other people has no such tab. Confirmation is sent only after flush, read-back and SHA-256.
- Chosen: the password is still not stored, so after a power cut one login is needed, then the run goes on by itself.
- Tests: faults through a local HTTP server (`tests/test_download.py` there), API in `tests/test_pam_audio_sync.py`.
- "No copy needed" (`audio_uploads.no_copy`, migration 0021, `scripts.init_pam_audio_ingest --apply` BEFORE the code): files the
  owner already has are classified and cut, then deleted at once and not offered for download. Set per folder at upload
  (`X-No-Copy`) or per location later (`sync/no-copy`, up to the last id the person saw). Admin only: a manager must not be able
  to make the server drop recordings the owner still wants.
- `sync/space` (admin only) feeds the line about the server's storage under both tabs, refreshed every 15 s while files move.
- Deployed 2026-12-24 20:37 UTC (migration 0021 first), API checked on real data without confirming anything. Not done: first real download.
- Today's 2291 STAVY files marked "no copy needed" by the owner; the 20:45 UTC worker run removed them (14.18 GB).
  30 011 detections and 459 segments stayed.

## 2026-12-24: PAM audio upload page made like the camera-trap one (deployed 2026-12-24)

**Why.** Owner: the first page was poor; managers need institution, location and a map, and must not see
storage settings.

**Done (shared-pam).** New page `/pam/audio-upload` (own copies of the map, filter and marker-spread code, as
submodules stay independent); queue and settings stay on `/pam/admin/audio`. The hub card opens the new page.
Admin only until the owner opens it: `AUDIO_UPLOAD_MIN_ROLE`.

**Checked.** Harness (port 5089): choice from list and map, filters, new location (server reply stubbed),
upload with one bad and one undated file, second run skips what was sent, 375 px wide, English.
PAM tests: 1253 passed, 1 skipped.

Worker cron enabled the same day (every 10 min at :05, :15 ...; log `/home/yura/logs/pam_audio_worker.log`; previous crontab in `~/backups/crontab_before_pam_audio_20261224.txt`).

Same day: first real upload ran at ~58 files/min with the tab on screen and ~10 when hidden (browsers slow down timers of
hidden tabs), so FLAC encoding moved to background workers, 4 files at once. DeepFaune now waits during audio uploads.

Same day: measured with BirdNET and an upload running together: CPU 60 %, site 0.003-0.008 s, 2.4 GB RAM free, 24 files
classified in 43 s, 45-58 files/min received; BirdNET need not wait for uploads. Desktop uploader added in
`pam-audio-sync` (window, map, queue, multi-core); it needs the new `/api/pam/audio/locations` (coded, not deployed yet).

Same day: locations API deployed; STAVY sent with the desktop uploader (2291 of 2292 files, the last one is a cut-off
recording full of zeros; ~90 files/min). The browser upload page can be opened to single managers:
`pam_settings.audio_upload_user_ids` (needs the manager role too); first one: user 76.

**Left.** STAVY re-run; opening the page to managers.

## 2026-12-24: PAM segments know how they were selected; metrics use random ones only (deployed 2026-12-24)

**Why.** Owner: accuracy must be estimated on random sets only. The planned server-side
audio processing will cut by priority (100/0 for now, changeable), which would bias it.

**Done (shared-pam).** Migration 0019, `segment_selection.py`, filter in all queries of
`pam_evaluation_utils.py`, method sent by both cutter pages, two number fields in the
species form, `scripts/init_pam_segment_selection.py`. Details: shared-pam README,
"Segment selection and accuracy metrics".

**Known limits.**
- The date rule labels stratified samples cut after 2026-11-15 as priority too, although
  they were random; nothing in the old rows tells the two apart.
- `evaluation` rows are not recalculated by the migration: press "recalculate". A species
  left with fewer than 5 random segments keeps its old row.

**Decisions for the next step (server-side BirdNET worker, not built yet).**
- BirdNET runs on `/mnt/HC_Volume_104588395` like DeepFaune, and the two are scheduled apart in time.
- All BirdNET parameters at defaults except the confidence threshold, read from `species.audio_min_confidence`.
- Species list for BirdNET: `F:/5_Species_lists/species_list_merged.txt` (auto list for 49.9/23.7 + East-Europe vagrants, 493 species, duplicates removed).
- Still open: free-space limit, early replacement of classified files, keeping 1-2 % of below-threshold detections, server CPU/RAM/speed check.

**Deploy.** `scripts.init_pam_segment_selection --apply` BEFORE the code (the new code
reads the columns), once more after it.

## 2026-12-17: Series photo viewer on phones (shared-ct, not deployed)

**Why.** `/observation/<id>/photo/<n>` opened badly on phones.

**Root cause.** In the <=992 px block `.photo-display-section { height: 60vh }`
lost to the base `flex: 1`: in a column with an auto-height parent the zero flex
basis beat `height`, so the photo box collapsed to ~0 px and the frame never
fitted. Also: the info column was ordered above the photo (`order: -1`, 40vh
nested scroll), only mouse events were handled, every frame loaded the full
original and the arrows reloaded the page, the copyright line sat inside the
black overflow box under the zoom buttons.

**Changes.** `photo_viewer.html` (script rewritten): thumbnail first, original
swapped in at once on wide screens and on first zoom on phones / data-saver
(same on-screen size, no jump); pointer events: drag to pan, pinch, horizontal
swipe, double tap; neighbour thumbnails prefetched; load error message; zoom %
is now relative to "fits the box" (100%). CSS: `flex: none` + 70dvh, photo
before the info column, bigger touch targets, `touch-action: pan-y` (none when
zoomed), copyright moved under the box. `_send_photo_file`: `Cache-Control:
private, max-age=3600`. CSS cache `?v=67`. One new msgid (camera_traps domain).
Tests: `tests/test_ct_photo_viewer_mobile.py`. Checked in the browser pane at
375 px with a static harness and synthetic pointer events, not on a real phone.

**Next.** Deploy: submodule `shared-ct` -> pointers in biomon and myproject, HUP.

## 2026-12-17: Coordinate quality of CT and PAM locations (deployed 2026-12-17)

**Why.** Several national parks have camera-trap photo sets without camera
positions. Hung on the centre of the territory they can still feed trends,
diel activity, seasons and institution totals, but must stay off maps and out
of every analysis placed by the point.

**Decisions (agreed in chat).**
- Two columns, not one: `coordinate_uncertainty_m` (whole metres) and
  `coordinate_category` (`exact` / `territory_centroid`). The number alone does
  not say a point was invented. Legacy value 20 m (what the exports always
  wrote), so exports and results stay identical; the owner's first estimate of
  30 m for smartphone points was dropped for that reason.
- Spatial filter = category `exact` AND uncertainty <= 1/4 of the spatial unit
  (250 m for the 1 km grid). The owner's point: a centroid may sit far from the
  camera even when its radius fits a cell, so the unit itself is too loose.
- Centroids are precomputed per institution and per isolated massif into a
  reference table (`territory_centroids`), not created as empty locations
  (they would show up in every location list, map and service plan).
- Same coordinates are allowed only for centroids, one location per physical
  camera: photos have no deployment FK, a series reaches its deployment by
  location and date, and camera-days are a union per location, so parallel
  cameras on one location would merge their effort. Time-separated deployments
  can still share one location.

**What.**
- `coord_quality.py` in shared-ct and shared-pam (independent copies), DDL via
  `scripts/init_coord_quality.py` (dry run / `--apply`), PAM migration 0017 (0015 and 0016 are the spectrogram presets).
- `TerritoryCentroid` model; `scripts/build_territory_centroids.py` from the
  geodata boundaries (`report_kit.suggest_boundary` + OVERRIDES for Roztochia).
  Dry run on prod geodata: 23 institutions, 35 points (Carpathian BR 6 massifs,
  Rivne SNR 3, Zacharovanyi Krai 2), log `logs/territory_centroids_dryrun_20261217.log`.
- Filters: CT and PAM gap pages, CT dashboard and species maps, CT biotope
  auto-assignment (radius), SDM `read_camera_locations` (shared-sdm), report
  maps in both modules (totals keep every location, table marks `≈`).
- Exports: DwC (CT, PAM) and Camtrap DP take the column; centroid rows get
  their own `georeferenceSources` text; the CSV column set is unchanged.
- API: `_location_quality` in CT `routes.py` for create (upload pages), admin
  create and update; `GET /api/territory-centroids`. Form block
  `_coord_quality_fields.html` + `static/js/coord_quality.js` on upload-fast,
  upload-video, manage-locations. CT translations (19 strings).
- Tests `tests/test_coord_quality.py` (pgserver DDL, API, geometry, readers),
  fixtures of old gap tests updated to the new column list, manage-locations
  page test. Harness `upload-fast-map-ui` got fake centroid/create endpoints;
  checked in the browser: presets, manual metres, centroid fill and lock.
- `scripts/check_coord_quality_schema.py`: schema-only copy of prod ct_db and
  pam_db in pgserver, init applied twice, endpoints and readers exercised:
  ALL OK (`logs/check_coord_quality_schema_20261217.log`).

**Not done.** Nothing applied to prod (init and centroid scripts only dry
run). PAM readers not filtered yet (co-occurrence, biotopes, map endpoints,
SDM PAM atlas): no PAM centroid can exist until PAM gets the form. Deployment
import does not warn about overlapping deployments on a centroid location.

**Deployed 2026-12-17.** `init_coord_quality --apply` on prod (ct 813 and pam 237 locations, all 20 m / exact),
then biomon HUP; myproject bumped to shared-ct 7032912 (its PAM pointer left as is) and HUP; then
`build_territory_centroids --apply`: 23 institutions, 35 rows. Before each HUP the new code was checked with
`scripts/smoke_module_routes.py` (every GET page/API of CT, PAM, SDM, docs, admin as admin, read only):
biomon 172 routes, myproject 119, 0 failures. Logs on the server: `logs/deploy_coord_quality_*_20261217.log`,
`logs/deploy_territory_centroids_20261217.log`, `logs/smoke_coord_quality_biomon_20261217.log`.

**Deploy order.** `scripts.init_coord_quality --apply` before the code →
`scripts.build_territory_centroids --apply` → shared-ct, shared-pam,
shared-sdm pointers in biomon and myproject → HUP both.

## 2026-12-16: PAM ecoregion moved from the institution to the location

**Why.** Пляшівка-1 (pam_db location 512) stands in Male Polissia but showed up
in Roztochia: a PAM location had no region of its own and inherited the home
region of its institution (host `institutions.ecoregion_uk`) through
`location_institutions`. Project azazellj (id 32) has 23 recorders, most in
Roztochia, so all of them were Roztochia. A region describes where a recorder
stands; the institution describes who owns it and decides access. The two are
now separate.

**Decision.** Region is a column of the location (`locations.ecoregion_code` →
new table `ecoregions`), PAM first; CT later as its own step (120+ uses in
`routes.py`, analytics precomputed per region scope, so a recalculation is
needed there). Rejected: adding institution 28 to the location (puts it in two
regions and gives that institution's managers access), changing project 32's
region (wrong for its other locations), assigning regions from polygons (no
agreed boundary layer; Roztochia / Male Polissia limits differ between schemes).
`institutions.ecoregion_uk` stays as the institution's home region: it seeds
the region of a new location.

**What.**
- `app/pam/migrations/0014_location_ecoregions.sql`: `ecoregions (code,
  name_uk, name_en, sort_order)` seeded with roztochia, male_polissia, polissia,
  carpathians, steppe; `locations.ecoregion_code` FK + index.
- `scripts.init_pam_location_ecoregions` (dry run / `--apply`): schema plus a
  one-time backfill of NULL regions from the institutions; conflicts (two
  institutions, two regions) stay empty and are listed; reruns never overwrite.
- `app/pam/ecoregions.py`: `ScopeSelection` (institutions + regions as a union),
  `selection_condition`, region lists, `plan_backfill`.
  `get_institution_filter` accepts a `ScopeSelection`, always inside the access
  condition, so a region never widens access. Old links with
  `ecoregion=Розточчя` still work (name or code accepted).
- Switched to location regions: overview and species dashboards (all their API
  endpoints and the XLSX export), soundscape, co-occurrence (page, filters,
  run/sweep/export), sample-upload region buttons (now a location filter).
- `/pam/manage-locations`: "Екорегіон" select in the location form; a new
  location takes the home region its institutions agree on until the person
  picks one; `update-location` changes the region only when the payload has it.
- Tests: new `tests/test_pam_location_ecoregions.py` (filter on pgserver,
  migration idempotent, form save/clear/reject/default); rewrote
  `tests/test_pam_dashboard_ecoregions.py` and the region tests in
  `test_pam_cooccurrence.py`, `test_pam_sample_window_filters.py`;
  `test_pam_locations.py` mocks know the two new queries.
  Harness `pam_locations_ui_harness.py` has regions (checked: save, reload,
  default for a new location, manual pick kept).

**Applied on prod pam_db (2026-12-16, through the tunnel):** migration +
backfill, 237 locations: carpathians 92, roztochia 113, polissia 30,
male_polissia 2, no conflicts (`logs/init_pam_location_ecoregions_20261216.log`).
Пляшівка-1 is still Roztochia by inheritance; the user changes it on the page
once the code is deployed.

**Deployed 2026-12-16** on biomon (git pull, shared-pam 7af23db, `kill -HUP`;
log `logs/deploy_pam_ecoregions_biomon_20261216.log`). Smoke: /uk/pam 200,
soundscape scope API lists regions from locations.

**Follow-up bug (same day, pre-existing since 2026-03-04).** A user reported that a
biotope set on /pam/manage-locations vanished after a reload. The edit route
never wrote `biotope_ids` (only create did); the page updated its own copy, so
the marker turned green until a reload. Fixed in shared-pam 3e04a5f: biotopes are
replaced when the form sends the key, unknown ids give 400. Tests
`tests/test_pam_location_biotopes_update.py`.

**Left.** CT: same change as its own step. Other locations of
project 32 may also stand outside Roztochia: check them on the page.

## 2026-12-15: Deployment photos on service visits (CT and PAM)

**Why.** One person installs a recorder or camera, another services it and cannot
find it. Any service visit (any purpose) can now carry a few photos of the spot.

**What.**
- `deployment_photos.py` in shared-ct and shared-pam (independent copies): table
  `service_visit_photos` (FK to `service_visits` ON DELETE CASCADE), files under
  `<DEPLOYMENT_PHOTOS_PATH>/{camera_traps,pam}/<location>/<visit>/`, i.e. on prod
  `/mnt/HC_Volume_104588395/deployment_photos/`, next to `camera_trap_data` and
  `pam_data_import`. Without the config key the root is derived from each module's
  own data path, so myproject needs no `.env` change.
- Upload re-encodes: EXIF orientation applied, at most 2048 px, JPEG without EXIF
  (phone GPS would undo the coordinate blur); 320 px thumbnail. Browser shrinks first.
  Limit 10 photos per visit, 25 MB per file.
- manage-locations (both modules): file picker in the visit form (new and edit),
  existing photos with a delete cross, thumbnails in the history. Create routes return
  `visit_id`; the page uploads files one by one after saving.
- Service plans (`/pam/service-plan`, `/camera-traps/service-plan`, `/sdm/service-plan`):
  a row of 34 px thumbnails (newest 8 of the location); a click opens a viewer
  (arrows, swipe, Esc).
- Rights: add/delete like editing the visit (author or admin); view for managers of
  the location and admins only (PAM verifiers see the history but not the photos).
- Graceful: without the table everything renders as before and uploads answer 503;
  the table is noticed within a minute without a reload.

**Decisions.** Server-side files, not DB blobs (backups of the DBs stay small).
Photos are served by id through an access check, never by path. Raw SQL with a
table probe instead of an ORM model, so code can ship before the DDL.

**Checks.** `tests/test_deployment_photos.py` (22, incl. real PostgreSQL via pgserver
with each module's own DDL and both upload routes), existing PAM/CT location tests
adjusted. Harness `scripts/deployment_photos_ui_harness.py` (port 5088), screenshots
in `logs/deployment_photos_ui_20261215/`.

**Deploy.** `scripts.init_deployment_photos --apply` (both DBs + folders), shared-ct,
shared-pam, shared-sdm, then pointers in biomon and myproject, `kill -HUP`.

## 2026-12-15: Planned points by typed coordinates on both gap-analysis pages

**Why.** A user asked to place planned points (CT `/camera-traps/analysis/gap-analysis`,
PAM `/pam/gap-analysis`) by typing coordinates, not only by clicking the map.

**What.** Under «Заплановані точки»: two fields (latitude, longitude) and «Додати».
Decimal degrees WGS 84, dot or comma as the decimal separator (`49.8501` = `49,8501`).
A pair pasted into either field while the other is empty fills both: `49.85, 24.02`,
`49,85, 24,02`, `49,85; 24,02`, `49,85 24,02`. Range-checked (lat ±90, lon ±180), errors
shown under the form. The new point gets the next «Точка N» name, is stored like clicked
points (localStorage) and the map pans to it (zoom ≥ 13), so a swapped lat/lon is visible
at once. Parser `parseCoordinate` / `parseCoordinatePair` / `readCoordinates` exported on
`GapMapTools`; both copies of `gap_map_tools.js` identical again (`?v=2`), PAM CSS `?v=65`.

**Decisions.** Two fields rather than one: with a comma decimal separator a single field
is ambiguous (`49,85,24,02`). The pair shortcut accepts exactly two numbers with only
separators around them; anything else (DMS `49°51'`, `49.85N`) is rejected, not guessed.
DMS not supported (not asked).

**Checked.** No JS runtime in CI: static checks in `tests/test_gap_map_tools.py`
(form ids on both pages, exported parser). Parser run in the browser on 18 cases (dot,
comma, pasted pairs, `°`, out of range, garbage, DMS): all as intended; form submit,
pasted pair and error message checked by hand on a scratch page. `pytest -k gap`: 184 passed.
EN translations added in the CT and PAM domains.

**Deploy (done 2026-12-15).** No DB change: biomon `git pull` + submodules + HUP; myproject
shared-ct pointer 4d5efcf (its pytest 234 passed) + HUP. Smoke as admin via test_client:
CT and PAM gap pages 200 with the form and `?v=2` on biomon, CT gap page and the /identify
API 200 on myproject. Logs: `logs/deploy_gap_coord_input_{biomon,myproject}_*.log`.

## 2026-12-15: Profile CT stats count identifications per series

**Why.** `/profile` showed «Усього визначень» as `COUNT(DISTINCT photo_id)`. /identify
copies one answer onto every photo of a series, so the number grew with series length
(top verifier: 176 852 "identifications" for 62 582 series).

**What.** `get_user_ct_stats` (shared-ct) now counts distinct (series, species) pairs:
one per series, two when a person named two species. «Опрацьовано серій» was already
per series and matches `/camera-traps/contributors` (`COUNT(DISTINCT observation_id)`).
Species-name lookup moved from `= ANY(:ids)` to an expanding `IN` so the query also
runs on SQLite; test `tests/test_profile_ct_stats.py` runs the real SQL.

**Deploy.** No DB change: shared-ct → pointer in biomon and myproject, `git pull` + HUP.

**Follow-up (same day): «з них тварин» replaces «Усього визначень».** Per-series
identifications differed from series only by multi-species series (7 of 26 294 for
the owner), so the line said nothing. The owner asked for series processed and, under
it, how many had an animal. `animal_series` = series where the user named at least one
answer outside `PROFILE_NOT_ANIMAL_IDS`: empty, other species, car, motorbike, person,
not identifiable, quad bike, and livestock (horse, cow, sheep, goat). Dogs and cats
count ("they roam on their own", owner), so this list is deliberately not
`routes.DOMESTIC_SPECIES_IDS`. Groups ("Птах", "Оленячі", insects) count. Series, not
(series, species) pairs, so "of them" can never exceed the total.
Owner on prod: 26 294 series, 6 702 with animals.
The PAM block got the same treatment: «Підтверджень» became the sub-line «з них підтверджень» (same query).
Labels tried and rejected by the owner: «Корисних визначень» (every answer is useful),
«з них диких тварин» (then dogs and cats would drop out). «Унікальних видів» unchanged
(still includes domestic species). Only biomon shows this page; myproject unaffected.

## 2026-12-15: Weekly email reminder for PAM verifiers

**Why.** User request: the same weekly letter camera-trap verifiers get, but for
people with PAM verification rights, telling them how many segments wait for them.

**What.**
- `app/pam/notifications.py` (shared-pam a252356): recipients = holders of the
  `pam_verifier` role with an email, `has_role` true (agreements), not opted out.
  Count = pending segments without the person's vote, location access as on the
  verification page, species filtered by `required_role`. Letter from 10 segments,
  split by institution / public locations, opt-out instructions in the footer.
- `routes.segment_access_sql_for(user)`: the access rule of `_segment_access_sql` for
  an explicit user (cron has no `current_user`); the old function now wraps it.
- biomon: `User.notify_pam_pending` (migration c8e4f1a6b2d3, server default true),
  profile checkbox via `NOTIFICATION_PREFS`, `flask send-pam-reminders [--dry-run]
  [--only USERNAME]`; `send-id-reminders --dry-run` (shared-ct 5657b34).
- Tests: `tests/test_pam_notifications.py` (SQL on pgserver); full suite 3565 passed.

**Decisions.**
- Recipients are explicit role holders, as in CT (not managers/admins via hierarchy).
- `required_role` filter added although the page's "remaining" card lacks it: a letter
  about bat segments a volunteer can never open would be wrong. The letter can
  therefore show fewer segments than the card.
- Cron on Tuesday 09:00 UTC (CT stays Monday) to stay within the daily mail limit.

**Deploy (done 2026-12-15).** pull + submodules, `flask db upgrade`, HUP, smoke 200
(`logs/deploy_pam_reminders_biomon_20261215_0837.log` on the server). Dry run: 37 letters,
23-26k segments each, ~70 s. Test letter to yurastrus sent. Crontab of yura backed up
to `/home/yura/logs/crontab_backup_*.txt`, new line logs to `/home/yura/logs/pam_reminders.log`.
First scheduled run: Tuesday 2026-12-15 09:00 UTC (same day as the deploy).

**Follow-up (same day).** The user saw both letters side by side: the CT subject
"серій для ідентифікації" did not say what it was about. Now "серій фото для
ідентифікації, biomon" (shared-ct c695e29, test in test_ct_reminder_breakdown.py),
deployed on biomon; myproject bumped to c695e29 (pytest 234 passed) and reloaded.

## 2026-12-14: Camtrap DP export next to Darwin Core

**Why.** User request: besides the GBIF Darwin Core CSV, export camera-trap data as
Camtrap DP (TDWG, v1.0.2), the format camtrapdp/camtrapR and the GBIF IPT read with
deployments (effort) and media kept.

**What.** `app/camera_traps/camtrap_dp.py` (shared-ct): pure mapping + `build_package`
(zip: datapackage.json, deployments/media/observations CSV) + `fetch_and_build` (ct_db
reads). Route `GET /<lang>/camera-traps/api/data-download-camtrap-dp` (analyst+, same
institution scoping as DwC). Export page: «Завантажити Camtrap DP (ZIP)» and a metadata
block (title, project, sampling design, data/media licences). `get_ct_occurrence_data`
got `return_rows=True` (no SQL change) so both exports share records and consensus rules.

**Decisions.**
- Event-level observations (event = series); no media-level rows, no bounding boxes
  (`bbox_json` is in thumbnail pixels and one box per photo, not per animal).
- Deployments: biomon links photos to deployments by date overlap, so the exporter
  assigns series the same way and invents "inferred" deployments for the rest
  (gap > 15 days, the coverage-calendar rule). Effort is computed from all series in
  scope, so species filters keep non-detections. Alternative rejected: one deployment
  per location over the whole period (would claim years of effort with no photos).
- Timestamps: ct_db stores camera wall clock labelled UTC; written with Europe/Kyiv
  offset. Vote times written in UTC.
- Pseudo-species map to real higher taxa (Canid → Canidae), domestic groups to species.
- Media URLs are the login-only `/photo-file/<id>/raw`; stored names (coordinates) never
  leave.

**Found in the data.** 98 series (477 photos) had their series year corrected by hand
after upload but not their photos; media timestamps follow the series (`media_offset`).
43k of 147k series lie outside any deployment record; 25k fall in overlapping ones.

**Checks.** `tests/test_ct_camtrap_dp.py` (29, incl. pgserver SQL test). Real data via
`scripts.preview_camtrap_dp` (read only): RSNR 2026 in 4 s (22 deployments, 30k media,
7.2k observations); whole archive 119 s over the SSH tunnel (989 deployments, 888k media,
149k observations, 16 MB). Both pass `frictionless validate` and the 1.0.2 profile schema;
every event and photo lies inside its deployment. Page checked in the harness
(`scripts/camtrap_dp_ui_harness.py`, port 5087).

**Deployed 2026-12-14** on biomon and myproject (git pull + HUP, no DB change) with an
orange Beta badge on the button. On prod RSNR 2026 builds in 2.1 s; the whole archive in
109 s (biomon gunicorn `--timeout` is 600, so there is room). myproject's model contract test flagged
`inst.get(` on a dict (false positive); the variable was renamed.

**Left.** If the archive grows several-fold, move the whole-archive build to a background
job like the DOCX report.
Not yet tried: publishing a package through the GBIF IPT.

## 2026-12-14: audit for "empty list means everything"; verifier role rule (fixed, deployed)

Audit of every caller of the per-institution helpers in shared-ct and shared-pam. Export,
upload, locations, deployments, service plans, reports and coordinate blur all handle an
empty list correctly (nothing, or public locations only). Two aggregate endpoints did not:
- shared-ct cbcd359: `/api/stats/species-dynamics`, global scope, seasonal chart summed every
  location for a viewer with no institutions; now public locations only.
- shared-pam a919c03: `/api/pam/yearly-trends-table` (public "Порівняльна таблиця") had no
  access check at all: private locations of every institution and `required_role` species
  (147 species marked pam_verifier) were shown to anyone. Now `get_institution_filter` plus the
  required_role filter; EXISTS instead of a join also stops double counting. On prod: anonymous
  192 species, admin 311, test_license 309.
Agreements (biomon d019d4e): test_license lost `pam_verifier` after getting analyst rights,
because the need for institution 3 (a public PAM owner) rose to "data". The verifier role is
now withheld only when a public owner is not covered even at volunteer level; institution
rights still wait for the data agreement. Export notice on the CT page centred.
Full suite 3518 passed. Deployed on biomon and myproject (logs/deploy_access_fixes_20261214.log).
Not changed: the ecoregion scope of CT dashboards still sums all institutions of the region.

## 2026-12-14: CT export leaked every institution to analysts without export rights (fixed, deployed)

Found while testing agreements: test_license (analyst + manager, agreement unsigned) could
preview and download camera-trap data. Cause predates agreements: `_get_export_institution_ids`
returned `[]` for a non-admin without export institutions, and `data_export.py` /
`camtrap_dp.py` read an empty list as "no filter", i.e. all institutions. PAM already had an
explicit guard. Fix in shared-ct 4553060: 403 on preview / CSV / Camtrap DP for such users,
`[]` → `AND FALSE` in the data layer (None stays "unrestricted" for admins), message on the
export page with a signing link when the host has agreements. Also fixed a wrong English
fuzzy string ("creating the location" shown for file errors). Tests:
`tests/test_ct_export_no_institutions.py`; full suite 3512 passed, 1 flaky setup error in
test_ct_species_proposals (passes alone). Deployed on biomon and myproject; verified on prod
that test_license gets 403 on all three routes. Whether anyone used the hole before cannot be
told: the app log does not record export calls and nginx logs were not readable.

## 2026-12-14: Terms of use, privacy policy and per-institution agreements

**Why.** Notion task "Правовий режим даних biomon". Analysts, managers and verifiers saw and
downloaded institutions' data without any written undertaking. Base: the FZS Data Sharing
Agreement v0.2 (Daria Svidzinska et al., under review), adapted from an FZS ↔ park contract
into an individual's undertaking towards each data owner.

**Texts** (`legal/drafts/*/{uk,en}.md`, version 1 of 14.12.2026, Ukrainian prevails): Terms of
Use, Privacy Policy (Hetzner, Brevo, reCAPTCHA, CDNs, tiles; retention 3 y / 2 y), Volunteer
Verifier Agreement, Data User Agreement. Both agreements allow showing a single frame to a
specialist privately for identification. Owner's decisions in `legal/README.md`.

**Mechanism** (`app/agreements/`): signatures per kind and institution set, grandfathered
rights, admin invites; gating inside the host `User` helpers so shared-ct/shared-pam follow
unchanged; verifier role withheld while a public-location owner is unsigned; sign page with
scroll-gated checkboxes and typed name; signed copies in the profile; admin chip + «Запросити
підпис» / «Нагадати про підпис» + email; registration consent links the texts and records a
terms signature; optional terms gate (`TERMS_ACCEPTANCE_REQUIRED`, off).

**Alternatives rejected.** Hooks in every admin grant path (the User-level gate covers them all
and cannot be forgotten in a new path); a request table where an open request withholds (a new
grant would have needed a hook to create the request); gating public-photo viewing (public
photos are open to anonymous visitors anyway, so verification is what gets gated).

**Tests.** `tests/test_agreements.py` (27); full suite green (see
`logs/pytest_agreements_20261214.log`). Browser check on `scripts/agreements_ui_harness.py`:
signing, banner, profile, signed copy, admin chip and button, terms gate, English, register.

**Test account.** `test_license` (user 111) created on prod for the owner's own test:
ct_verifier + pam_verifier, view CT/PAM in institutions 3, 6, 7; no grandfathering, so all
rights wait (volunteer for 3, 6, 7 and public owners 1, 5, 30, 31, 32). Password set by the
owner in the admin form; delete the account after testing. The owner signed the volunteer
agreement as test_license (signature 1, 8 institutions); then the signature name field was
made never-prefilled (deployed), and test_license got analyst + manager with view/export/
manage in 3 and 6: data agreement now pending for 3, 6, 7.

**Left.** Daria (user 20, analyst in 25 institutions) is the first real signer: admin presses the
button for her. Decide when to switch `TERMS_ACCEPTANCE_REQUIRED` on. Legal review of the texts
was not done (owner's working default).

## 2026-12-10: "Remember me" on login (phones kept logging people out) (deployed)

**Problem.** Users on phones had to log in again after a while idle; desktop
seemed to remember them. Cause: `login_user(user)` without `remember`, and
`session.permanent` never set, so `PERMANENT_SESSION_LIFETIME` (7 days) had no
effect and the login lived only in a browser-session cookie. Desktop browsers
keep running for days and restore session cookies; mobile Safari/Chrome evict
backgrounded tabs and the cookie goes with them.

**Fix.** Checkbox "Запам'ятати мене" on the login form, ticked by default
(user's choice over the no-checkbox `session.permanent` variant, so people on
a shared computer can untick it). `login_user(user, remember=...)`;
`REMEMBER_COOKIE_DURATION` 30 days, HttpOnly, SameSite Lax (Secure already in
ProductionConfig). Deactivated accounts are still dropped by `load_user`.
Translation "Remember me" added (root domain).

**Not covered.** Changing the password does not revoke existing remember
cookies (same as the old session cookie: both carry only the user id). Logout
clears it on that device only.

**Checked.** 5 new tests in `tests/test_login_hardening.py` (default ticked,
cookie set/not set, session lost but remember restores login, deactivated user
rejected); auth tests 18 passed.

**Deployed 2026-12-10 14:05 UTC** on biomon only (root repo, not a submodule, so
myproject is untouched): git pull + `kill -HUP`, CT hub 200, https://biomon.app/uk/login
renders the checkbox pre-checked, en label "Remember me". Log
`logs/deploy_remember_me_biomon_*.log`. People already logged in keep the old
session cookie until they next log in with the box ticked.

## 2026-12-09: AI hint no longer says "undefined" (deployed)

**Problem.** Series 147289 showed "AI пропонує: undefined" on /identify, while
the "Рамки ШІ" boxes said "Людина 100 %" and "Собака 66 %". DeepFaune stores two
answers per photo: `prediction_label` is the series (sequence) verdict, the
same on every frame ('undefined' 0.66 here: top class dog below threshold), and
`base_label` is the frame's own answer (empty ×2, human ×3 from the detector,
undefined ×1 with top-1 dog). The hint showed the series verdict raw ('undefined'
has no mapping); the boxes showed frame answers and already replaced
'undefined' with top-1.

**Fix (shared-ct `ffbc1c3`).** `ai_runner.undefined_hint_fallback`: when the
series answer is 'undefined' and unmapped, the hint takes the frame answer on
the most frames (empty/undefined skipped, an undefined frame counts as its
top-1), ties by best score; no such frame → series top-1; nothing → keeps
'undefined'. Score shown = that label's best frame score; the species is
pre-selected like any hint. Filter, export, consensus unchanged (user asked:
"для решти серій як є").

**Checked.** 7 tests (`tests/test_ct_ai_undefined_hint.py`), full suite 3438
passed; one old test used 'undefined' as an example unmapped label, now
'wolverine'. Read-only probe on prod (`scripts/probe_undefined_hint.py`, log
`logs/probe_undefined_hint_20261209.log`): 3413 series with an 'undefined'
answer → bird 651, human 361, red deer 314, roe deer 313, jackal 195…; 67 stay
'undefined'. 147289 → human 1.0.

**Open.** Labels mapped with no species (chamois 114, reindeer, porcupine,
wolverine, ibex, genet) still show the raw English label, as on the boxes.

### Follow-up: the AI filter agrees with the hint

User asked whether the /identify AI dropdown follows the new hint: it did not
(filter read the raw series answer, so 147289 was not under "Людина").

- `UNDEFINED_FALLBACK_CTES` (SQL form of `undefined_hint_fallback`) turns the
  winner `win` into `win_eff`; used by `_winning_prediction_subq` (filter, now
  a `text()` subquery) and by the dropdown counts in
  `get_species_with_ai_predictions`. Export, consensus, AI accuracy page keep
  the raw series answer.
- Rule aligned both ways: an unmapped winner group counts as 'undefined' when
  ANY of its rows is 'undefined' (two series mix 'chamois' + 'undefined'); the
  second tier is now the frames' top-1 labels (was the picked row's top-1),
  so SQL can express it.
- Parity on prod (`scripts/probe_undefined_filter_parity.py`, log
  `logs/probe_undefined_filter_parity_20261209.log`): 3305/3305 series agree.
  "Людина" filter: 3425 → 3728 series.
- Cost: filter query ~360 → ~560 ms (correlated subquery for ~3k undefined
  winners, 0.06 ms each). A join version materialised `win` (+250 ms);
  `lower()` on all 843k labels was dropped (labels are stored lower-case).
  /identify prefetches the next series, so this is mostly hidden.

## 2026-12-08: AI filter "Не пусто" now includes labels with no species (deployed)

**Deployed** (shared-ct `1d186f6`, biomon `552e5f9`, myproject `15fe681`;
myproject pytest 234 passed).

**Question.** On /identify, Розточчя showed "Будь-який (2298)" and "Не пусто
(35)", and "any - empty" did not equal "not empty". Read-only probes on prod
(user 1): YNNP 2254 candidate series = 2153 DeepFaune "empty" + 94 series whose
winning label has no species row (`prediction_species_id` NULL) + 7 others;
PSNNP 13109 = 12559 empty + 455 unmapped + ~95. Overall ~1.9k series with an
unmapped label sat in "Будь-який" but in neither "Пусто" nor "Не пусто", and
no AI filter could reach them. The small "not empty" numbers themselves are
right: DeepFaune calls almost every pending series in those parks empty.

**Change (owner chose option 2 of 2).** "Не пусто" = every series whose
winning AI answer is not "empty", unmapped labels included: count (LEFT JOIN
species, a NULL row adds to `not_empty` and gets no list item) and filter
(`observations_subq_for_ai_group`: outer join, `species_id IS NULL OR
scientific_name != 'empty'`). "Лише тварини" is unchanged. A series with no
prediction at all is still outside "Не пусто" (none today). Rejected for now:
option 1, mapping the unmapped labels to species in the label map (would
also name those series; still possible later).

**Checked on prod before HUP:** ALL 33782 - 25703 = 8079 = not_empty, YNNP
2250 - 2153 = 97, Розточчя 2266 - 2165 = 101; page counter for YNNP: any 2248,
empty 2153, not_empty 95. Seen in passing, not touched: YNNP "Лише тварини"
shows 3 in the list but the counter gave 0.

## 2026-12-08: Propose a missing species from /identify (deployed)

**Deployed 2026-12-08** (shared-ct `5e44c53`, biomon `0303994`, myproject
`4cc0177`; myproject pytest 234 passed). `init_species_proposals` dry run,
then `--apply` on ct_db (2 s, table + column + partial index), then biomon
pull + HUP, myproject pull + smoke before HUP + HUP. Prod checks as admin via
test_client (GET only) on both hosts: /identify 200 with the button,
next-observation API 200, /admin/species 200. Logs:
`logs/deploy_species_proposals_{dryrun,apply}_*` on the server.

**Fix, same day (deployed: shared-ct `63610d4`, biomon `882ce93`, myproject
`2d4d329`).** The proposal form was always open and the "➕" toggle looked dead:
`.species-proposal-form {display: flex}` beats the `[hidden]` attribute. Added
`.species-proposal-form[hidden] {display: none}`; the toggle is now an amber
dashed outline (not the primary blue), with aria-expanded. CSS `?v=63`.
Regression test checks the rule. Lesson: any class that sets `display` on an
element toggled with `hidden` needs its own `[hidden]` rule.

**Why.** Verifiers often see a species that is not in the list and write to
the owner. A read-only probe of prod: 510 series carry an "Other species" (-2)
vote from 19 people, only 5 with a comment naming the animal (Крук, Павук,
"Щур?"...). The names were lost, and since 2026-11-29 "Other species" never
closes a series, so those series wait forever.

**What.** Under the species list on /identify: "➕ Виду немає у списку" opens
a small form (Ukrainian name, Latin name if known, group: mammals / birds /
other). "Запропонувати й обрати" creates a proposal and selects it. Pending
proposals show to every verifier as the group "Запропоновані (чекають
перевірки)", so the second person picks the same one instead of retyping it.
The empty search result has a "Запропонувати вид" link that prefills the form
with the query (Latin letters go to the Latin field).

**Storage (option B of three).** New table `species_proposals`; the vote is
stored as "Other species" (-2) with `identifications.proposal_id`. Consensus,
exports, cleanup, analytics and myproject see nothing new: the series simply
waits as with any "Other species" vote. Rejected options: a `pending` status
on `species` (every reader of `species` would need a filter, one missed spot
leaks an unreviewed name into DwC exports), and free text only (no grouping
of spellings, no way to join an existing proposal).

**Admin.** `/admin/species` shows "Запропоновані види" on top: names, group,
author, series/people, a link to a photo, a "looks like existing species X"
hint. Actions: "Схвалити…" (new-species form prefilled; taxonomy from the GBIF
backbone match when a Latin name is given at species rank), "Об'єднати" with
an existing species (look-alike preselected), "Відхилити" (votes stay -2).
Approve and merge rewrite the proposal's -2 votes to the real species (a
person who named both on the same photo keeps one row, UNIQUE key) and recount
consensus for pending series. Completed series are not recounted.

**Rules.** At least one name and a group. Same name as an active species ->
that species is returned and selected (no proposal). Same name as a pending
proposal -> reused. At most 5 open proposals per person. One species outside
the list per answer (two -2 rows would break UNIQUE(photo, user, species)).
A stale page voting for an already approved/merged proposal votes for the
real species. No notifications (owner's decision).

**Speed.** /identify: one query on a few-row table inside a savepoint. Submit:
proposals are read only when an entry carries one. Admin-only paths do the
rest. Partial index `identifications(proposal_id) WHERE NOT NULL`.

**Files.** shared-ct: `species_proposals.py` (new), `models.py`
(`SpeciesProposal`, `Identification.proposal_id`), `routes.py` (identify,
validation, submit, step-back answer), `species_admin.py` + both templates,
`identification.html`, CSS (`?v=62`), translations. biomon:
`scripts/init_species_proposals.py`, `tests/test_ct_species_proposals.py`
(22 tests), conftest, harness `identify-hotkeys-ui` (proposals table).
Checked in the harness: search -> link -> form prefilled, Enter in the form
proposes and never submits the identification, payload
`{species_id: -2, proposal_id: 1}`.

**Deploy order.** `venv/bin/python -m scripts.init_species_proposals`
(dry run), then `--apply` BEFORE code (the model declares the column; ct_db is
shared, one run covers myproject), then shared-ct -> pointers in biomon and
myproject, `kill -HUP`.

## 2026-12-08: Per-institution verification statistics page (deployed)

**Deployed 2026-12-08** (shared-ct `192a030`, biomon `a922b04`, myproject
`32637d3`; myproject pytest 234 passed). No DB change: git pull + `kill -HUP`
on both. Prod checks (test_client as real users, read-only): admin list 200
with links, institution 1 page ~1 s, species/all-time 200; a single-institution
user sees 1 link, own page 200, another institution 404. myproject smoked
before HUP (pages + `/api/next-observation-for-identification` 200).
Logs: `logs/deploy_inst_verification_stats_*` on the server.


**What.** Institution names on `/<lang>/camera-traps/institution-stats` now
link (same window) to `/<lang>/camera-traps/institution-stats/<id>`: how and
when verification happens in one institution. Toggle "По людях / По видах"
for the table (today / week / month / year / total, plus active days and
series per active day for people, number of verifiers for species), and an
analytics block with a period switch (90 d / 365 d / all time): cards (checks,
distinct series, active verifiers, days with verification, checks per active
day, median days upload -> first vote and -> closing vote, queue now), charts
by month (stacked by top 6 people or species), ISO week of year, hour of day,
weekday, a weekday x hour heatmap, top 15, speed histogram, verifiers per
closed series and the open queue by number of votes.

**Unit.** One "check" = one person's verification of one series. Rows are
collapsed in SQL to (series, person, species) with MIN(created_at), then in
Python to (series, person). Times converted to Europe/Kyiv
(`identifications.created_at` is timestamptz, server tz UTC). Closing time
has no column, so "closing vote" = last vote of a completed/archived series.

**Access (user asked mid-task).** Not every logged-in user: admin opens any
institution, others only one in `ct_access.allowed_institution_ids`; else 404
(no existence leak; also for users without institutions). On the list the
name is a link only where the viewer may open it. Data inside are scoped with
`get_institution_filter(..., selected_inst_id=[id])`. Names: full name for
manager/admin, username otherwise (as on /contributors).

**Files.** shared-ct: `verification_stats.py` (fetch + pure
`build_verification_stats`), route `institution_verification_stats` in
`routes.py`, `templates/institution_verification_stats.html`, link in
`institution_stats.html`, CT-domain translations. biomon:
`tests/test_ct_institution_verification_stats.py` (15 tests), harness
`scripts/verification_stats_ui_harness.py` (port 5086, `/__login`,
`/__login/verifier`; real ct_db read-only), launch.json entry.

**Checks.** Full suite 3402 passed, 44 skipped
(`logs/pytest_verification_stats_20261208.log`). Harness on prod ct_db:
RSNR page ~1.5 s (species mode, all time ~1.9 s) over the remote connection,
charts render, no console errors; verifier of institution 1 gets only that
link and 404 on institution 9. RSNR queue chart is tiny because only 67 of
26 343 series are open (verified by a direct count).

**Rejected.** SQL-side aggregation per chart (eight GROUP BYs, timezone SQL
differing between PostgreSQL and SQLite): largest institution has ~54k
(series, person) pairs, fetched in ~1 s, so one fetch plus pure Python is
simpler and testable.

**Deploy.** No DB change, no packages: shared-ct -> pointer in biomon and
myproject, `git pull` + `kill -HUP`.

## 2026-12-09: "⬇ GIF" opened to every ct_verifier (deployed)

**Deployed 2026-12-09** (shared-ct `6dd8a15`, biomon `ba2daff`, myproject
`1a755a8`, which moved its pointer by this one commit only; myproject pytest
234 passed). git pull + `kill -HUP` on both. Prod check (read-only view render
with `login_user`): a plain ct_verifier and an analyst both get the button on
biomon and myproject; myproject next-observation API 200 as admin.

Owner's request: the GIF button is now shown to every ct_verifier and up
(`can_export_gif = has_role('ct_verifier')`, i.e. everyone who can open
/identify). The flag stays so the button can be restricted again by putting a
higher role there. Tests updated (`tests/test_ct_identify_gif.py`).

## 2026-12-08: "⬇ GIF" on /identify, series as an animated GIF (deployed)

**Deployed 2026-12-08** (shared-ct `f1a20ee`, biomon `5f3a5a0`, myproject
`740c9f6`; myproject pytest 234 passed). No DB change: git pull + `kill -HUP`
on both. Prod check (read-only view render with `login_user`): button shown to
analyst, manager, admin, hidden from a plain ct_verifier; myproject identify
and next-observation API 200 as admin. Logs: `logs/deploy_identify_gif_*`.
Check trap: grep for `id="series-gif-btn"`, not the bare id, which the JS
always contains.

**What.** A small button in the autoplay row (after "кадр/с") downloads the
series on screen as a GIF. Frame delay = current autoplay speed (1000/fps ms).
Shown to analyst, manager and admin (`can_export_gif = has_role('analyst')`,
role hierarchy), hidden from plain verifiers.

**How.** Fully in the browser: frames are the same `photo-file/<id>/thumb`
thumbnails the page already shows, scaled to max 640 px wide, per-frame
256-colour palette, encoded by `gifenc@1.0.3` loaded from jsdelivr on first
click (dynamic `import()`, CSP already allows jsdelivr). Capped at 300 frames.
File name `series_<obs_id>.gif` (no stored filename, which embeds coordinates;
GIF carries no EXIF). Rejected: server-side encoding (CPU on a busy box, new
endpoint to secure for no gain, since the frames are already in the browser).

**Limits.** Role gating is UI-only by nature: a verifier already sees every
frame. Long series (video frames) make large files (~2-300 KB per frame at
640 px for real photos).

**Checked.** `tests/test_ct_identify_gif.py` (button per role, delay, name);
harness `identify-hotkeys-ui`: valid GIF89a, 6 frames, 25 cs at 4 fps, 640x480.
Deploy: no DB change, `shared-ct` → pointers in biomon and myproject.

## 2026-12-07: CT photos linked by id instead of the stored name (deployed)

**Why.** Stored photo names start with the location's exact lat/lon (all
892,442 photos), and they were part of every photo URL (/identify JSON,
gallery JSON, photo viewer, flagged list). Owner's choice: keep the names on
disk and for new uploads (option B, no file moves, no backup churn), only mask
them from users. Rejected for now: renaming files + rows (option A).

**What changed (shared-ct).** New `/<lang>/camera-traps/photo-file/<id>/<thumb|raw>`
(lookup by id, same `can_view_photo_file` check, raw falls back to the
thumbnail); all pages and JSON use it; `debug_filename` dropped from the
identify JSON. Old by-name routes now 404 unless the person is an admin or a
manager. robots.txt disallows the new path. Tests:
`tests/test_ct_photo_file_by_id.py`; identify-order and SEO tests adapted.

**Found: GPS in EXIF.** A sample on the server: 5 of 300 thumbnails and 2 of
64 raw files carry a GPS IFD. Those files still reveal a position to anyone
who downloads the image. Not fixed yet.

**Deployed 2026-12-07** (shared-ct `830a09a`, biomon `040bec6`, myproject
`9cbcf38`; full suite 3380 passed, one unrelated setup flake in
`test_pam_gap_routes` that passes on rerun; myproject 234 passed). No DB change,
git pull + `kill -HUP` on both sites. Prod check on both: anonymous gets 200 on
`/photo-file/<id>/thumb` of a public photo and 404 on the by-name URL; admin
gets 200 by name; the identify JSON as admin carries `photo-file` URLs and no
stored name. Deploy log on the server: `logs/deploy_photo_by_id_*.log`.
Next: strip GPS from EXIF (Notion task in the pool, 2026-12-07).

**Follow-up the same evening: "Save as" still offered the stored name.** Flask's
`send_from_directory` always sends `Content-Disposition: inline; filename=<file
on disk>`, and browsers use it in "Save as" (owner saw it in the gallery).
`_send_photo_file` now passes `download_name=photo_<id>.jpg`. shared-ct
`d877d4e`, biomon `f08a410`, myproject `8dac1f4`; deployed with HUP; prod
header checked on both kinds: `inline; filename=photo_910663.jpg`. The by-name
routes (admins/managers only) still send the stored name, on purpose.

## 2026-12-07: Blurred location coordinates deployed (biomon + myproject)

**Order (graceful, no downtime):** `git pull` on biomon (workers untouched) →
`scripts.init_coord_blur` dry run → `--apply` (ct_db 810 and pam_db 192
locations shifted 99.4..100.6 m; old code ignores the new columns) → new code
smoke-tested on the server via `create_app()` test client (anonymous vs admin
points 99.5..100.4 m apart on the CT and PAM maps) → `kill -HUP` biomon →
myproject: shared-ct bumped to 7baa901 (`63e0528`, its tests 234 passed),
pulled, smoke-tested as admin incl. the CT JSON API, `kill -HUP`. Both sites
answer 200. Logs on the server: `logs/deploy_coord_blur_{dryrun,apply}_20261207.log`.

**Found during the deploy: stored CT photo filenames embed the exact
coordinates** (`utils.py` builds `<lat>_<lon>_<timestamp>_<batch>.JPG`, e.g.
`49_06525_22_59087_20240719_...`). Anyone who sees a photo URL (verifiers on
/identify, thumbnails, public gallery) can read the camera's position. Not
fixed yet: needs a new naming scheme for new uploads and a rename of existing
files and their DB rows.

## 2026-12-07: Blurred location coordinates for CT and PAM (coded, not deployed)

**Why.** An audit showed that verifiers (and anonymous visitors, for public
locations) saw exact camera / recorder coordinates on the dashboards, species
maps, gap-analysis pages, PAM manage-locations (read-only view of
`pam_verifier`) and the PAM detailed Excel. The owner's concern is theft of
equipment.

**Decisions (owner, 2026-12-07).**
- Exact point only for admins and managers of the location's institution;
  everybody else gets a point shifted exactly 100 m in a random direction.
  Public locations are blurred too.
- The shifted point is stored in extra columns, like the real one, and is
  redrawn only when the real coordinates change. The distance is one constant
  (`BLUR_DISTANCE_M`) plus a recompute switch in the init script.
- Analytics that do not show coordinates keep using the exact point.
- GBIF/DwC export stays exact for analysts and managers within their own
  (export) institutions. PAM's export could include public locations of other
  institutions: those now go out shifted, uncertainty +100 m. CT's export was
  already limited to export institutions.
- Rejected: HMAC-derived offset without storage (one leaked secret reveals
  every point at a known 100 m distance), snapping to a grid (cameras in one
  cell collapse onto one point).

**What was built.**
- `coord_privacy.py` in shared-ct and shared-pam (independent copies): DDL with
  a BEFORE INSERT/UPDATE trigger, `shown()` (never exact by accident; a missing
  shifted point falls back to ~1 km rounding), `CoordView` per request.
- CT: `/api/stats/locations`, `/api/stats/distribution-map`,
  `/api/location/<id>`, gap-analysis points. Model declares the columns
  (`FetchedValue`, the app never writes them).
- PAM: manage-locations, `locations-with-status`, `get-locations-map`,
  `get-unique-points` (and so the detailed Excel), gap-analysis points,
  co-occurrence points/pairs/CSV (projected `x`/`y` too), DwC export.
- `scripts/init_coord_blur.py` (dry run / `--apply` / `--recompute` /
  `--only`), `scripts/check_coord_blur_schema.py` (prod schema without rows in
  pgserver, init script, 13 endpoints x 6 roles: no 500s, no swallowed SQL
  errors; log `logs/check_coord_blur_schema_20261207.log`).
- Tests: `tests/test_coord_privacy.py` (helpers, trigger on pgserver incl.
  recompute with a new distance, CT map API per role); PAM manage-locations
  and service-status tests; fixtures of gap/co-occurrence tests updated.
- Dry run on prod: ct_db 810 locations, pam_db 192, columns and trigger absent.

**Not covered / to know.**
- `quality_control` role still sees exact points on deployments/data-quality
  (full-access role, unchanged).
- Distances between co-occurring recorders stay exact (relative only).
- Location names can reveal a place; EXIF GPS in raw CT photos not checked;
  whether GeoServer publishes `ct_db.locations.geom` was not checked.

**Next:** deploy when the owner asks: `scripts.init_coord_blur --apply` on prod
BEFORE the code, then shared-ct / shared-pam pointers in biomon and myproject.

## 2026-12-07: PAM weighted consensus deployed to biomon.app

**Order (chosen for zero downtime):** code first, then the migration, then the
weights. The new code tolerates missing tables, while the reverse order would
leave a window where old workers render new templates (pam_admin links
`pam.pam_verifier_weights_page`, which old workers do not have).

1. `git pull` on the server first aborted: an untracked
   `logs/deploy_register_checkboxes_20261207_1009.log` collided with the committed
   copy (byte-identical, moved to /tmp). Nothing had changed, no HUP had run.
2. Pull + submodule (shared-pam 700a117) + `kill -HUP` in one chain. Smoke:
   /uk/camera-traps/ 200, /uk/pam 200, new page 302 anonymous, 200 as admin
   (with tables still missing).
3. Dry run on prod: 3,759 closed segments, 3,368 same verdict, 391 would wait,
   0 flips; 117 pending with >= 2 votes. Old `update_segment_stats` saved to
   server `logs/pam_update_segment_stats_before_0012_20261207_1303.sql`.
4. `--apply`: migration 0012, threshold 1.49, k 10 seeded.
5. Weights filled: 160 person x species rows, so the rule is on. Estimate API:
   0 of 117 pending would close now (they lack a 2/3 majority anyway), so the
   "recheck" button was not pressed. Segment statuses unchanged (archived 8,141,
   completed 416, pending 26,332): closed segments are never recomputed.
6. Journal: only the usual "Exception during reset" from old workers closing a
   stale SSL connection at HUP (same pattern on Dec 5, 6 and earlier today).

**Revert without code:** `INSERT INTO pam_settings (key, value) VALUES
('consensus_mode','majority')`; full revert of the trigger from the saved SQL.

Logs: server `logs/deploy_pam_weighted_consensus_{code,dryrun,apply}_20261207_*.log`,
local `logs/deploy_pam_weighted_consensus_fill_20261207.log`.

## 2026-12-07: research, weighted consensus for PAM verification (proposal only)

**Ask:** port the CT weighted closing rule (votes weighted by each person's
per-species record, `confirmed / (n + k)`) to PAM, to penalise newcomers and
judge people per species.

**Key difference found:** PAM verification is binary per segment (a BirdNET
clip of ONE species: yes / no / don't know), not "which species". Closing lives
in the pam_db trigger `update_segment_stats` (>= 2 yes/no votes, >= 2/3 one
way), so every writer (vote route, sample import) goes through it.

**Probe (read-only, prod pam_db via tunnel 5433):**
`scripts/probe_pam_weighted_consensus.py`, output
`logs/probe_pam_weighted_consensus_20261207.log`. Findings:
- 26 332 pending, 8 141 archived, 416 completed segments; 15 584 yes/no votes
  by 14 people; 7 727 segments have one voter, 3 883 have 2-3, only 215 split.
- Graded agreement per person 89-99 %; "yes" is less reliable than "no" for
  the main verifiers (user 3: yes 89 %, no 98.6 %).
- Graded votes are dominated by amphibians (green toad, spadefoot, pool frog,
  fire-bellied toad); owls and other birds have 50-200 graded votes each.
- BirdNET confidence predicts consensus (< 0.3: ~15 % yes, >= 0.95: ~80 %).
  Adding it one-sidedly to "yes" (CT style) wrecks rejections (T 1.49, ai 0.5:
  ~1 900 closed segments reopen), and it would make BirdNET evaluation circular.
- Without AI, k = 10: T 1.0 closes 3 578 of 3 759 currently closed, 0 flips,
  0 single-voter closes; T 1.49 closes 3 368, 0 flips.

**Owner's decision (same day):** implement with k = 10, T = 1.49, no BirdNET
vote, plus admin service pages mirroring CT (accuracy, weights, settings).

**Implemented (not deployed):**
- `app/pam/consensus.py` (pure rule), `pam_settings.py`, `verifier_weights.py`
  (refresh with advisory lock, daily auto-refresh after a vote, recheck of
  waiting segments), `weights_routes.py` + `pam_verifier_weights.html`
  (accuracy overall / on "yes" / on "no", weights, threshold and k editor with
  Estimate, Recheck button). CSS block copied from CT, `pam_style.css?v=63`.
- Migration `0012_weighted_consensus.sql`: `pam_settings`,
  `pam_verifier_weights`, trigger with the weighted condition. Kept the 2/3
  head condition (unlike CT's "> half") so every PAM reader that infers a
  verdict from vote counts stays consistent; closed segments judged by 2/3 only.
- Display: pending segments with >= 2 votes leaning one way are shown as
  provisional (`single_*`) in charts and the species ranking; "consensus"
  counters in two routes now count closed segments only.
- `scripts/init_pam_weighted_consensus.py` (dry run on prod: 3 368 of 3 759
  closed segments keep their verdict, 391 would have waited, 0 flips, 117
  pending with >= 2 votes), UI harness `scripts/pam_verifier_weights_ui_harness.py`.
- Tests: `tests/test_pam_consensus.py` (pure), `tests/test_pam_consensus_trigger.py`
  (trigger + page on a throwaway Postgres via the dev package `pgserver`,
  installed in venv, not in requirements; skipped without it). Fixed the SQLite
  fixture of `test_species_admin` (segments.status). i18n: PAM domain cycle,
  67 en strings.
- Checked in the browser pane via the harness (page, editor, estimate; no
  console errors). Rejected: computing the rule in Python only (the trigger is
  the single path for every writer); BirdNET as a vote.

**Next:** deploy (README "Weighted closing rule" -> Deploy): init script
`--apply`, code, then `--fill-weights` switches the rule on.

## 2026-12-07: registration institutions as checkboxes (iOS "0 items")

**Report:** an applicant on an iPhone ticked every institution on /register
and the field still read "0 елементів", so it looked like nothing was picked.

**Diagnosis:** display only, no data loss. Prod log at 09:44 UTC (matches the
screenshot) shows `Robin179` submitted all 32 institutions, and both
verification requests (ids 47 ct, 48 pam) carry 32 pending institution rows.
iOS Safari labels a grouped `<select multiple>` as "0 items" while its picker
is open; people read that as failure.

**Fix:** `app/templates/register.html` now renders one collapsible `<details>`
per ecoregion with a checkbox per institution (`name="institutions"`, so the
route and `SelectMultipleField` are unchanged), a per-region `n/total` badge and
a live "Вибрано установ: N" counter. A group opens itself when re-rendered with
ticks after a failed submit. Hint text no longer mentions Ctrl/swipe; en
translation updated (root i18n cycle). Tests: two new in
`tests/test_verification_institutions.py`; registration suites 76 passed.
Checked in the browser pane at 375 px (5 regions, 32 boxes, counters update).

**Deployed 2026-12-07 10:09 UTC** (graceful: pull 57e1bb6..89caa44 + HUP, no
restart, no DB change). Smoke: /uk and /en register 200, 32 checkboxes, no
`<select id="institutions">` left, CT hub 200, biomon.app/en shows the new
counter. Log `logs/deploy_register_checkboxes_*.log`.

## 2026-12-07: "Рамки ШІ" toggle on /identify (DeepFaune boxes) — not committed

- **Ask:** a checkbox next to autoplay, remembered between sessions, that draws
  thin red DeepFaune boxes over the photo with the classifier confidence.
- **What is stored (checked on prod, read only):** `ai_predictions.bbox_json`,
  ONE best box per photo (first animal box, else human/vehicle). 843k rows,
  764k with a bbox, ~600k of those are (0,0,0,0) = nothing detected, ~164k real.
  Coordinates are **pixels of the classified file**, not 0..1 as the adapter
  docstring claimed (fixed the docstring). The worker uses raw if present,
  else the thumbnail; on prod max x2 = 960 and thumbnails are 760-960 px wide,
  so the frame is the thumbnail. No detector confidence is stored.
- **Done (shared-ct):** `ai_runner.get_observation_ai_boxes` + pure
  `ai_boxes_from_rows`; `get_observation_ai_prediction` now returns `boxes`
  `{photo_id: {x1..y2, label, score}}` from the winning model, non-zero only.
  Caption = per-photo `base_label`/`base_score` (top-1 label when 'undefined'),
  mapped to the species name via `ai_label_map`. A failure there logs and
  returns `{}`, the hint itself is unaffected.
  `identification.html`: checkbox "▭ Рамки ШІ" (localStorage `ct-ai-boxes`,
  off by default), layer placed over the letterboxed picture, box in % of the
  shown thumbnail's natural size; skipped if it does not fit the thumbnail
  (measured on another file). Redraws on frame change, image load, resize.
  CSS in `camera_traps.css` (cache `?v=61`). EN translations added.
- **Tests:** `tests/test_ct_ai_boxes.py`.
- **Local check:** `scripts/identify_hotkeys_ui_harness.py` now serves boxes;
  `HARNESS_AI_BOXES=<dir>` with `ai_box_samples.json` + `ai_box_thumbs/` uses
  real prod thumbnails and boxes (launch config `identify-ai-boxes-ui`).
  Boxes land on the animals for 760, 866 and 960 px thumbnails.
- **Left:** commit (shared-ct, then biomon pointer), deploy biomon + myproject.
  No DB change.

## 2026-12-07: Empty chip in PAM overview multi-select filters

- **Symptom:** on `/pam/overview`, picking a value in "Біотопи" or "Локації"
  added a second, empty closable chip next to it.
- **Cause:** `refreshSelect` in `pam_overview.html` rebuilt every filter with a
  leading `{id: '', text: ''}` placeholder option. In a `<select multiple>`
  select2 4.1 leaves that option selected (`val()` = `[""]` right after the
  rebuild, reproduced on a bare page); it is hidden while alone, then shows as a
  blank chip once a real value joins it. Harmless for the API (empty string was
  in the joined list) but looks broken.
- **Fix (shared-pam 4e1fd97):** the blank option is added only when the element
  is not `multiple`. Single-select taxonomy filters keep it (select2 needs it for
  the placeholder).
- **Other pages checked:** only `pam_overview` had it. `pam_species_detailed`
  appends a blank `new Option('', '', false, false)` to its multi-selects, which
  stays unselected (verified, no chip). CT/PAM export and yearly-table helpers
  add no blank option.
- **Test:** `tests/test_select2_multi_placeholder.py` flags any
  `{id: '', text: ''}` in app templates/JS without a `prop('multiple')` guard.
- **Wider sweep (same day):** every `<select multiple>` in biomon's main app and
  all four submodules (shared-ct, shared-pam, shared-docs, shared-sdm) was
  checked: static Jinja options (no blank), select2 `data:` rebuilds without a
  blank (CT/PAM export, yearly table), and `new Option('', '')` appended
  unselected (`dashboard_scope.js`, `pam_species_detailed`), which is safe. The
  remaining blank options (`upload_fast`, `upload_video`, verification
  interface, SDM atlas) sit in single selects. No other case found.
- **Deployed 2026-12-07** to biomon only (myproject does not use shared-pam):
  pull + submodule update + HUP; `/uk/pam/pam_overview` 200, and on biomon.app
  the biotope list has no blank option and a pick gives one chip. Log:
  `logs/deploy_pam_overview_empty_chip_biomon_*.log`.
- **Hardening, also deployed 2026-12-07 (shared-pam 823c076):** the two harmless
  spots that still appended an (unselected) blank option to multi-selects now
  add none: `dashboard_scope.js` (institution/ecoregion filter on
  `pam_overview` and `pam_detailed`) and `updateSelectOptions` in
  `pam_species_detailed.html` (biotopes, locations). Test extended. Live check
  on biomon.app, both pages, all three filters: no blank option, one chip per
  pick, placeholder back after clearing. Log:
  `logs/deploy_pam_multiselect_blank_biomon_*.log`.

## 2026-12-03: CT/PAM DOCX reports formatted in Chronicle of Nature style

- Why: the owner wants the reports to follow Ukrainian conventions for this kind
  of document. A Gemini-suggested prompt pointed at ДСТУ 3008/8302/4163 and the
  Chronicle programme; reviewed critically: ДСТУ 3008 is for R&D reports and
  ДСТУ 4163 for orders/letters, so the owner chose the Chronicle as the target.
- Sources actually read: the Chronicle programme (наказ 465/430 of 25.11.2002)
  from the original DOC files in the owner's Litopys archive (online copies are
  rate-limited or paywalled before Section 5), and the Roztochya 2025 Section 5
  volume plus `litopys-generator` for typography. The programme governs content
  only, not typography. Checklist: `app/camera_traps/REPORT_FORMAT.md` (copy in pam).
- Decisions (owner): systematic species order; title block kept; **own
  numbering, done by Word** (heading list + SEQ caption fields), since the file
  is a report, not a finished Chronicle section, and whoever pastes it into a
  volume renumbers it with F9. Rejected: Programme numbering (5.2.1 …) baked in.
- Done: new `DocxWriter` in both `report_kit.py` copies (styles, heading list,
  SEQ captions, Latin italics, Red Book names red, empty-cell height, numeric
  right-alignment), `systematic_key()`; reports strip text numbers from
  headings, sort tables systematically, decimal comma in Ukrainian. Charts and
  maps still pick species by records.
- Checked: 89 report tests pass; real RSNR 2026 CT and PAM reports built from
  the production DB (read-only), opened in Word and rendered to PDF.
- Left: column widths of wide tables could be tuned; true phylogenetic family
  order (families are alphabetical inside an order for now).

## 2026-12-02: PAM segment cutters work with a FLAC archive (deployed 2026-12-02)

- Why: the owner's local recording archive is almost all converted to FLAC,
  but pam_db lists 727,930 recordings as `.wav` (28,278 as `.flac`). All three
  cutting paths (sample upload to server, local export, segment window)
  matched the exact filename, so every converted recording came back "no
  file", and the folder catalog could not resolve FLAC-only folders.
- Owner's requirement (mid-task): a clip cut from FLAC must be the same as
  from WAV, same sound, identical spectrogram.
- Fix (shared-pam f9d0dac):
  - match by stem: `PamSegmentCutter.recordingKey`, `PamRecordingIndex.key`,
    `findIn` tries `.flac`, the DB name, then other spellings; the
    recording-locations endpoint expands each name into
    `.wav/.WAV/.flac/.FLAC` (exact values, index kept) and groups by stem.
    Checked read-only on prod: 0 stems shared by two locations, 0 wav+flac
    pairs, so dropping the extension is safe. The new SQL ran read-only on
    prod and resolved real names.
  - FLAC decoded in `OfflineAudioContext` at its STREAMINFO rate (was: the
    sound card rate, 48 kHz, i.e. resampled, double size).
  - Chromium's FLAC decoder scales positive int16 by 1/32767; the identity
    test caught a 1-LSB difference on 30k samples. Both the WAV byte path and
    `encodeWav` now use that convention with rounding. Side effect: WAV cuts
    are now bit-exact too (before, positive samples lost 1 LSB to truncation).
  - Decodes capped at 2 in parallel (60-min recording ≈ 350 MB decoded).
  - Server WAV→FLAC of uploaded clips verified lossless; not changed.
- Tests: new `tests/test_pam_flac_cut_identity.py` (headless Chrome, real
  cutter, byte compare WAV vs FLAC and vs source samples at 4 offsets, plus
  folder/index matching); route tests updated/added. Full suite 3302 passed,
  44 skipped (`logs/pytest_flac_cutter_20261202.log`).
  `tests/test_pam_recording_index.cjs` updated with a FLAC case but NOT run:
  no Node.js on this machine.
- Deployed 2026-12-02 to biomon (pull + HUP, graceful; dd4759d → 4182675,
  pam c6f7e7f → f9d0dac). Smoke as admin: sample-upload 200 with ?v=5
  scripts, segment-window 200, recording-locations resolves a .flac name to
  location 9 and a .wav to 12. Served segment_cutter.js has the new code.
  Log: `logs/deploy_pam_flac_cutters_biomon_20261202_*.log`. myproject does
  not use shared-pam. Not done: a check on real archive files.

## 2026-12-01 (evening): PAM report verified-only by default; layout fixes (deployed)

- Why: BirdNET detections above the threshold hold many false positives, including species that
  cannot occur on the territory; a non-specialist would copy them into the Chronicle of Nature.
- New "Verified data only" tick on `/pam/report`, on by default. `report_pam.verified_view` keeps
  only days in `GapData.confirmed` (dvm.verification_result = 1); the diel query follows. The
  threshold box hides while the tick is on.
- Before building, the page calls `GET /api/report/verified-count` (`report_pam.count_verified`,
  same counting as the report). 0 days: a note says the report would be empty and offers
  "untick and build" with the risk spelled out. Fewer than `VERIFIED_FEW_DAYS` (20): the note offers
  both "build from verified" and "untick and build". The same risk text sits next to the tick.
  The server refuses a verified-only start with 0 days (409).
- DOCX: verified mode has its own counting rules and a "Data selection" row; unverified mode opens
  with a bold warning not to copy the species list into official documents unchecked.
  Filename gets `_verified`.
- Reality (prod, 2026): verified data are scarce. RSNR has 14 confirmed detection days (2 species)
  vs ~30k above 0.95; Yavoriv NNP has none. So the note will show for nearly every report until
  verification catches up; that is intended.
- Layout: PAM page wrapped in `.rep-page` (max width 1320 px, centred; was edge to edge),
  CT title centred (`text-center` is not defined in CT CSS). `.rep-page [hidden]` forced, since
  `.btn` display beat the hidden attribute.
- Tests: 6 new in `tests/test_pam_report.py`. Full suite: all pass except
  `test_docs.py::test_bundle_with_one_language_changed_warns_and_flags`, which fails only in the
  full run and passes alone (unrelated, docs module).
- Commits: shared-pam c6f7e7f, shared-ct a15a86f, biomon dd4759d, myproject e538b5b. Deployed with
  HUP; prod smoke in `logs/deploy_pam_report_verified_*_20261201.log`.

## 2026-12-01 (later): DOCX report deployed (admin only)

- Graceful degradation added: `report_kit.docx_available()` in both copies. Without python-docx
  the page renders with the build button disabled and a hint; `/api/report/start` answers 503.
  Tests for both modules; new string translated (en) in both domains.
- Server: `pip install python-docx==1.2.0` into the biomon and myproject venvs (was missing);
  tile.openstreetmap.org reachable (200).
- Commits: shared-ct e2fcb00, shared-pam 99848b7, biomon 69a4fa9, myproject 5db81eb (shared-ct only;
  the PAM pointer is biomon-only).
- Deploy: pull + submodule update, import check, `kill -HUP` for biomon and myproject.
- Prod smoke (test_client, read only), logs `logs/deploy_docx_report_{biomon,myproject}_20261201.log`:
  admin sees the hub card and gets 200 on the page and APIs (geodata list on); a manager sees no card
  and gets 302 (CT) / 403 (PAM). Anonymous gets 302 to login.
- Real build on the server: RSNR 2026 CT, 976 records, 20 species, OSM tiles loaded, docx 6.3 s
  (test file deleted afterwards, 12 MB on an 86% disk).
- Next: open to managers and analysts (change `REPORT_MIN_ROLE` and the card condition), more content.

## 2026-12-01: Downloadable DOCX report in CT and PAM (Beta, admin only; deployed same day, see above)

- Request (owner): a page in each module that builds a Chronicle-of-Nature-like
  report (tables, charts, maps) for one institution and downloads it as DOCX,
  modelled on the `litopys-generator` toolkit (Google Drive, Літописи природи),
  but for any territory. Owner's answers: core content first, grow later; a
  year or any dates; KML used for one report only (not stored); boundary list
  from geodata partner layers first, then the DZK register; geodata optional
  (another host may not have it); admin only for now, managers and analysts
  later; do not commit, owner tests first.
- Pages: `/<lang>/camera-traps/report`, `/<lang>/pam/report`; hub cards for admins.
  `REPORT_MIN_ROLE = 'admin'` in each `report_routes.py`. Below admin the
  institution list is already limited to `access.manage_institution_ids`
  (checked again on job start), so lowering the role needs no other change.
- Files (independent copies per submodule, no cross-imports):
  `report_kit.py` (boundaries, KML/KMZ, OSM basemap maps, DOCX writer, job
  store), `report_ct.py` / `report_pam.py` (data + document), `report_routes.py`,
  `templates/ct_report.html` / `pam_report.html` (PAM CSS in `pam_style.css`, v bumped).
- Numbers reuse the gap-analysis data layer, so they agree with the site:
  CT record = species-location-day from verified series with consensus-accepted
  species, camera-day by the coverage-calendar rule; PAM record = detection day
  at a BirdNET threshold (default 0.95, set on the page), rejected never count,
  confirmed always. Report prose lives in `T` dicts in the report modules, not in
  gettext: jobs run in a thread without a request locale.
- Boundaries: `carpathiansua/polissiaua/polissiaby.pa_partners`, `roztochya.boundary_rsnr/_ynnp`,
  search in `baselayers.wdpa_ua_based_on_DZK_23102025`. Refs are whitelisted
  (`partner:<layer>:<id>`, `extra:<key>`, `dzk:<id>`). Found on real data:
  `carpathiansua.pa_partners.id` is text (compare `id::text`); simplify-then-repair
  order matters (Nobelskyi failed in ST_Union); GeoJSON rounding leaves invalid
  rings (Uzhanskyi, Pushcha Radzivila) so `clean_polygons` repairs in shapely.
  All 33 listed boundaries load valid. Suggestion by name: 25 of 32 institutions
  get their park; projects, Ravske Roztochya RLP, the two steppe reserves get none
  (use DZK search or KML). Designation tie-break added (Carpathian NNP vs BR).
- Maps: Web Mercator, OSM tiles fetched by the server with a disk cache in
  `instance/report_tiles` (30 days), white background when offline
  (`REPORT_BASEMAP=False` turns tiles off). Boundary centred with a 12% buffer;
  points outside it do not stretch the frame. Matplotlib via `Figure`, not pyplot (threads).
- Jobs: background thread, status JSON + DOCX in `instance/ct_reports` / `instance/pam_reports`
  (file based, so polling works across gunicorn workers), 6 h TTL, owner-only download.
- Real data (read only): RSNR 2026 CT 2.2 s query + 4 s DOCX (15 cameras, 976
  records, 20 species, 5 RDBU); PAM RSNR 2026 ~16 s (192 species, 32 RDBU at 0.95);
  Yavoriv NNP PAM via the page ~40 s incl. first tile download.
- Tests: `tests/test_ct_report.py`, `tests/test_pam_report.py`. Harness with the
  real ct/pam/geodata and a fake admin: `scripts/report_ui_harness.py` (port 5084,
  `/__login`). CLI previews: `scripts.preview_ct_report`, `scripts.preview_pam_report`.
  Sample outputs in `logs/` (`ct_report_RSNR_*`, `pam_report_*`).
- Deploy notes (not done): no DB changes. Check `python-docx` on the server venv
  (present locally, missing from requirements.txt). Server needs outbound HTTPS
  to tile.openstreetmap.org for basemaps. Submodules `shared-ct`, `shared-pam`
  → references in biomon and myproject (myproject has no geodata: list simply off).
- Open: owner testing; then lower the role; later content (multi-year tables,
  trends, GBIF) as in litopys-generator; per-species PAM thresholds from `evaluation`.

## 2026-11-30: Weekly CT reminder, pending series split by institution (deployed 2026-11-30)

- Problem (owner): the Monday letter (`flask send-id-reminders` →
  `shared-ct/notifications.py`) showed one number that mixed series from the
  person's own institutions with every public location, so a verifier could
  not tell how much of it is "theirs".
- Now the letter lists one row per camera-trap institution of the user with
  pending series (largest first), then `Публічні локації` (public locations
  tied to none of their institutions), then `Всього` (unchanged distinct
  count, the same number as before and in the subject). A location shared by
  several of the user's institutions counts in each row, so the rows can add
  up to more than the total; the letter says so in one line when it happens.
- Admins: rows cover every institution (they see all locations) and the rest
  row is `Локації без установи`.
- Unchanged: who gets the letter, opt-out, the ≥ 10 threshold (on the total).
- Code: `_pending_query` (shared base filter), `_pending_breakdown`,
  `_breakdown_lines`; `_count_pending_for_user` kept as a wrapper.
  Tests: `tests/test_ct_reminder_breakdown.py`; the two opt-out tests now
  patch `_pending_breakdown`.
- Preview without sending (read-only, prod via .env):
  `venv/Scripts/python -m scripts.preview_id_reminders [username ...]`;
  run of 30.11 in `logs/preview_id_reminders_20261130.log` (69 verifiers).
  Many verifiers have 20+ institutions, so their letter is a long list.
- Test letter: Prylutskaa's breakdown (2 institutions + public) sent to the
  owner's gmail and approved.
- Deploy: no tables. `shared-ct` → pointers in biomon and myproject (the cron
  runs from biomon; myproject has `Institution.label`, so the import is safe).

## 2026-11-28: CT service log, backfilled install visits for two locations

Locations 32 (`Ставчанське, Горбки, к. 11, в. 3`) and 116 (`ЯНПП біля Майдану`)
had cameras in the field but no `service_visits` rows, so /manage-locations showed
no service state. Inserted one "New location trap setup" (purpose 1) per location
directly in prod ct_db: `visit_datetime` = location `created_at` (truncated to the
minute), user = location creator (1), battery and SD unknown (NULL / false), comment
marks the row as a backfill. New ids 105, 106. Output in
`logs/ct_backfill_install_visits_20261128.log`. Guarded with `NOT EXISTS`, so a rerun
inserts nothing.

Follow-up (same day, user-supplied): both visits set to battery `NiMH 1900 mAh`
(id 3) and `sd_card_changed = true`; the CT log has no card-size column, so
"Картка SD 16 ГБ" is in `comments`.

## 2026-11-25: Sample upload, export to a local folder (deployed 2026-11-25)

- Owner's request: the reverse of /pam/verification/sample-upload. Find
  detections of chosen species with the same filters (institutions,
  locations, months, years, dates, confidence), optionally only partly or
  fully verified ones, find the recordings in the local archive through the
  location.json index, and either cut segments or copy whole files into an
  output folder, one subfolder per Latin name. Two steps (count, then
  confirm) so terabytes are never copied by accident. Same limit field.
- Decision: a destination switch on the same page instead of a new page
  (owner's suggestion). Server stays the default and every deep link lands
  there; whole files are locked in server mode (no disk space on the server).
  The gap-planning button is server-only.
- Server (shared-pam): `build_sampling_query` got shape switches
  `skip_sampled`, `verification`, `verdict`, `per_recording`; defaults return
  the historical SQL verbatim (pinned by a test). `/prepare` with
  `destination: "local"` plans up to 20 species (`MAX_EXPORT_SPECIES`, keeps
  the request well under the gunicorn timeout) and answers `per_species`
  counts; without `destination` the request and the answer are unchanged.
- Verification definitions: full = consensus in detection_verification_map;
  partial = real votes on the detection's segments (any model) but no
  consensus; verdict = consensus, else majority of votes; ties only under
  "any". Rejected detections are exportable on purpose (negatives for
  classifier training/evaluation are as useful as positives).
- Browser: new `static/js/local_export.js` (summary, streaming copy, cut via
  the existing cutter, skip-existing resume, merged `manifest.csv` per
  species folder, refuses an output folder inside the archive). The existing
  `segment_cutter.js` and `recording_index.js` are untouched.
- Rejected alternatives: server-side copying (files never leave the
  operator's disk); a separate page (would duplicate the whole filter
  cascade and the folder index).
- Real-DB probe (read-only, `scripts.probe_pam_export_plan`): Bufo bufo 124
  segments / 108 files, 26 confirmed, 76 rejected, 6 tied partial;
  Fringilla coelebs 5000-row plans in 0.1-4.5 s per query.
- Fixed in passing: the en translation of "можна кілька; не вибрано = усі"
  from the previous entry was empty in pam.po.
- Tests: new `tests/test_pam_local_export.py` (36); sampling, window filters,
  co-occurrence, priorities 290 passed; all PAM tests 1048 passed before the
  last template tweak. Full suite: 3206 passed, 2 failed, both unrelated:
  `test_docs::test_menu_link_for_everyone` (no SDM item in the main menu,
  outside PAM) and an order-dependent co-occurrence test that passes alone
  (`logs/pytest_local_export_20261125.log`).
- Commits: shared-pam faa2d04, pointer bump in biomon.
- Browser check in `scripts/pam_local_export_ui_harness.py` (port 5083) with
  OPFS standing in for the native folder picker: server-mode body unchanged;
  local mode two species x segments wrote 6 WAVs (48044 B each, 3 s at
  8 kHz), 2 missing reported; second run skipped all 6; whole files copied
  byte-identical, shared recording copied into both species folders;
  output inside archive refused; deep links from species dashboard,
  priorities and co-occurrence prefill as before; no console errors; no
  horizontal scroll at 375 px.
- Deploy: no tables, no packages. **Deployed 2026-11-25 11:35 UTC**: server
  pull to d0d2743, pam faa2d04; template and module imported in the prod app
  before reload; `kill -HUP` of the biomon master (gunicorn --timeout 600).
  Smoke: /uk/camera-traps/ 200; sample-upload as admin (test client, GET
  only) 200 with the destination switch; /uk/pam-static/js/local_export.js
  200; no errors in the journal besides the normal HUP SIGTERM lines.
  myproject does not use shared-pam, nothing to do there.

## 2026-11-25: Sample upload, empty location box means "all locations"

- Owner's report: on /pam/verification/sample-upload, choosing an institution
  without picking locations left "Prepare sample" disabled, and the species
  list stayed the global catalogue until a location was picked. The owner
  wants "no location picked" to mean every location of the institution.
- Fix (template only, shared-pam 4ce8cf6): `effectiveLocationIds()` returns
  the picked locations, or all locations listed for the chosen institutions
  (all accessible ones when no institution is chosen either). Used by the
  species request, the prepare button state and the stratified /prepare body.
  The species list now loads per institution as soon as one is chosen; the
  full catalogue is kept only when nothing at all is chosen (cheap query).
- Gap planning (/prepare-gaps) unchanged: it still sends only picked
  locations, because the server already treats an empty list as the whole
  institution (`all_locations`) and also covers locations without detections.
- No server change: /species and /prepare already filter the ids through
  `_sample_managed_location_ids`, so access is enforced as before.
- Label hint "(можна кілька; не вибрано = усі)" with en translation; uk/en
  catalogs compiled.
- Tests: PAM sampling/co-occurrence/priorities suites 254 passed; browser
  check in `scripts/pam_sample_link_ui_harness.py`: institution chosen, no
  locations -> species request `location_ids=1,2,3`, prepare enabled, body
  `location_ids [1,2,3]`.
- **Deployed 2026-11-25** (graceful): server pull to 837ff98, pam 4ce8cf6;
  template compiled in the prod app before reload; `kill -HUP` of master
  1416419, three workers back; / 200, sample-upload 302 (login) as expected.

## 2026-11-25: PAM "flag for re-review" (port of the camera-trap flag)

- Owner's request: the same flag as on /camera-traps/identify (🚩 + optional
  comment, author recorded, list at /camera-traps/admin/flagged), on the PAM
  verification page, listed under /pam/admin, protecting the segment from
  deletion after consensus.
- In PAM the unit is a segment; deletion after consensus is
  `cleanup_completed_verifications` (status 'completed' -> files removed,
  status 'archived'). It now selects `AND NOT flagged`.
- Schema (pam_db, migration 0011, `scripts.init_pam_review_flag`):
  segments.flagged / flag_note / flagged_by (main-DB user id, no FK) /
  flagged_at, partial index. Unlike CT (author packed into flag_note), the
  author got its own column because a migration was needed anyway.
- Routes: POST `/api/verification/segment/<id>/flag` (pam_verifier, same
  institution access as voting, JSON), POST `/pam/admin/flagged/<id>/unflag`
  (admin only), GET `/pam/admin/flagged` (species, location, recording time,
  spectrogram, audio player, votes, author, flag time, comment; "Verify"
  deep link while pending). Badge with count on /pam/admin.
- The flag does not vote, does not change status, queue or analytics (as CT).
  After flagging, the page moves to the next segment.
- Tests: `tests/test_pam_segment_flag.py` (7); PAM + translation suite 1016
  passed (one flaky benefit-queue test failed once, passes alone).
- Code: shared-pam 03f6af4.
- **Deployed 2026-11-25** (graceful): server pull to 4053cac, pam 03f6af4;
  `scripts.init_pam_review_flag` (4 columns, 0 flagged; log
  `logs/init_pam_review_flag_20261125.log` on the server); admin smoke via
  test_client before reload (/pam/admin, /pam/admin/flagged uk+en,
  verification page with the button, CT: all 200); `kill -HUP` of master
  1416419, three new workers, master unchanged, 200 after. myproject not
  touched (its shared-pam pointer is not used for PAM changes).
- Not done: no real flag set on prod yet (owner to try one from the
  verification page).
- Follow-up the same day (owner's screenshots): the verification button row
  overflowed its box (now flex-wrap + side padding, flag button compact and
  outlined amber; on phones back and flag share one grid row); flagged-list
  card: spectrogram padded and `contain` instead of cropped, author line no
  longer split by pre-line. CSS v55. shared-pam 8dd8e0f, 7a4ce92; deployed
  with pull + HUP.
- Verification page: "My statistics" moved from the left panel to a new
  right column (`.verification-main`: segment panel / empty state / spinner,
  then stats), so it sits under the verdict buttons; on screens <= 1024 px
  the layout is one column and the stats follow the buttons. Checked in a
  rendered harness at 1400 px and 375 px (no horizontal scroll). CSS v56,
  shared-pam aae778a, deployed with pull + HUP.
- "My statistics" vs filters (owner: "not all numbers change"). Audit
  `scripts.audit_pam_verification_stats` (read-only, API vs direct SQL on
  prod, user yurastrus): no filter, class and species matched; any case with
  an institution was wrong: Total/Positive/Negative ignored the institution
  (2489/1464/909 shown, 2112/1244/786 true for institution 1); only
  Remaining was narrowed, by an old deliberate choice. Fixed in
  api_verification_stats (institution narrows all three queries), test
  added; shared-pam 3b51573, biomon 286f5a1, pull + HUP; audit after: all 6
  cases OK.
- Left as is, worth knowing: "Total" counts every answer including
  "don't know" (116 for this user), so Total != Positive + Negative. Stats
  refresh when "Apply" loads a segment, not on each select change (same as
  the queue).
- Verification page: the audio player block lost its own frame and
  background (owner's screenshot); CSS v57, shared-pam 8dba9b6, pull + HUP.
- Then: species name removed from the left info card (shown once, above the
  verdict buttons); the xeno-canto link became a small "XC" button to the
  right of that name (title/aria "Listen on xeno-canto"); space between the
  player and the name cut to ~10 px. Harness check 1400 px and 375 px. CSS
  v58, shared-pam 65d01f5, biomon 78b9ab7, pull + HUP.
- "My statistics" made compact (owner picked variant C of three mockups):
  one line "My answers N (yes / no / don't know) · remaining M" and a bar of
  yes / no / don't know among answered + remaining for the current filter
  (empty track = what is left). "Don't know" is derived on the client as
  total - yes - no - skipped. Height ~165 px -> ~60 px desktop, ~105 px at
  375 px (items do not break mid-phrase). CSS v59, shared-pam 44ca46e,
  biomon 3671596, pull + HUP; PAM tests 1013 passed.

- Owner's idea: weight each verifier's vote by their record on that species,
  with a penalty for small records (10 of 10 may be luck), and close a series
  on a score threshold (first proposal: sum of accuracies >= 1.96).
- Code: `scripts/weighted_consensus_model.py` (one-coin Dawid-Skene with a
  shared confusion pattern; LOO labels; penalties raw / Wilson / Beta shrink
  to class average / shrink with user skill / novice prior; closing rules
  current, sum-of-accuracies, posterior >= tau), `scripts/probe_weighted_consensus.py`
  (read-only; votes cached in `instance/weighted_consensus_votes.pkl`),
  tests `tests/test_weighted_consensus_model.py` (12 pass).
- Data (2026-11-23): 115,232 series (91.3k archived, 2.2k completed, 21.8k
  pending), 48 verifiers, 91 classes; 90.6k series have exactly two votes.
- Penalty choice by held-out next-vote log-loss (`logs/probe_weighted_consensus_part1_20261123.log`,
  `..._coldstart_...`): light Beta shrinkage toward the class average wins
  (m 3-10); Wilson lower bound is the worst, also for novices and in a
  leave-one-verifier-out cold start; a pessimistic "novice pool" prior also
  predicts worse. Cap 0.995-0.999 beats 0.98-0.99. Differences overall are
  small: 97 % of votes come from verifiers with 500+ graded votes.
- Chosen for the rule study: `beta_class m=10 cap=0.995`.
- Rules (`logs/probe_weighted_consensus_rules_20261123.log`, examples in
  `..._examples_...`):
  - posterior >= 0.99 needed two guards: at least 2 people behind the leader
    (else one lynx vote vs one "other species" closed as lynx) and today's
    rule for "not identifiable". With them, on 3,246 real disagreements it
    agrees with the final majority in 99.8 % of the series it closes; it
    holds open 0.45 % of closed two-vote series (martens, birds, horse,
    legacy "not identifiable").
  - Simulation (model as ground truth, so favourable to the posterior rule):
    wrong closures 0.40 % today vs 0.14 % at tau 0.99, votes per series
    2.10 vs 2.13.
  - Sum of accuracies is worse than today: 0.69-0.93 % wrong (opposing votes
    are not subtracted), and at 1.96 it holds open 32 % of agreeing pairs.
- Open points for the owner: novice guard as a policy ("at least one voter
  with 50+ graded votes" would have held 0 historic pairs); species-experience
  guard for rare / Red Book species (303 historic pairs had no voter with
  20+ graded on that species: wildcat, bear, polecat, lynx, wolf); the model
  trusts agreement on rarely-confused species (two newcomers on lynx -> 1.0),
  which experienced-user data cannot check.
- Next if approved: nightly table of r(user, species), `can_close` reads it,
  tau and guards in config, backtest again on fresh data before deploy.

### Same day, later: the owner's agreed (explainable) rule, backtested

- Owner wants something adaptive but explainable, without modelling. Agreed:
  person's vote = precision on that species x n/(n+1); DeepFaune vote =
  its accuracy on that species at that confidence x (1 - copy rate); votes
  for other species are subtracted; close when the lead >= threshold and at
  least one person voted; "not identifiable" keeps today's rule.
- Copy rate = excess over the base rate of people repeating a wrong AI
  answer they saw before voting, smoothed (m=10) to the all-species value.
  First version graded against ONE other voter, which marks whoever sided
  with a correct AI as a copier; now needs two others and a strict majority.
  Data for it is thin (Empty 420 usable votes, other species tens or fewer);
  overall copy ~0.5-0.57, so DeepFaune's Empty weight comes out ~0.49.
  A proper measurement needs the AI hint hidden on a random share of series.
- Code: `AgreedWeights`, `rule_margin` in `scripts/weighted_consensus_model.py`;
  backtest `scripts/probe_agreed_consensus.py` (fetch now also stores vote
  times and the series-level DeepFaune answer, same rule as
  SERIES_PICK_ORDER_SQL). Tests: 17 pass.
- Results (`logs/probe_agreed_consensus_*_20261123.log`, finished series,
  weights cross-fitted; "contradicted" = later voters' majority named another
  species, the only independent check):
  - today: 2.05 people per series;
  - one person alone: contradicted 3.36 %;
  - threshold 1.45 + DeepFaune: 1.59 people per series, 48.7 % closed by
    the first person (Empty 64.6 %, fox 10 %, almost nothing else),
    contradicted 0.36 % of 45k checked early closures; rare species need
    more votes (wolf/lynx/bear 15-23 %, mustelids 56 %);
  - threshold >= 1.6: DeepFaune never lets one person close; 1.9 + DeepFaune
    = 2.10 people per series, 6 % of series need more than they got.
  - Caveat: the checking second person also saw the AI hint, so 0.36 % is a
    lower side; with copying ~0.5 the real rate may be up to ~2x.
- Owner then simplified the AI vote to `score x 0.5` (no copy rate). At
  1.45: 1.46 people per series, 61 % closed by the first person, 0.53 %
  contradicted; animals now also close on 1 person + AI (roe deer 40 %,
  contradicted ~1.2 % vs Empty 0.43 %). Calibrated accuracy x 0.5 gives
  almost the same (0.50 %).
- Threshold sweep 0-3 step 0.1 (`scripts/sweep_agreed_threshold.py`,
  `logs/sweep_agreed_threshold_20261123.{csv,png}`): the effect is in steps,
  because a person weighs <= 1 and the AI <= 0.5: < 1.0 one person closes,
  1.0-1.5 one person + agreeing AI, 1.5-2.0 two people, >= 2.0 three.
  Inside a step the threshold sets how good the voters must be. In the
  1-person+AI band contradiction falls 1.23 % (1.0) -> 0.70 % (1.3) ->
  0.61 % (1.4) while closed-by-first falls 69 % -> 65 % -> 63 %.
- Owner picked 1.5 as safer. Applied to all 93,496 finished series with all
  their votes, weights from all data (`scripts/probe_threshold_on_finished.py`,
  `logs/probe_threshold_on_finished_t15*_20261123.log`):
  - as specified: 95.3 % close on today's species, 1 changes (not
    identifiable -> empty), 4.7 % would need more votes. Cause found: an AI
    vote for ANOTHER species is subtracted, so two strong people saying roe
    deer against DeepFaune 'empty' get 1.40, and every kulan series is
    blocked by DeepFaune's 'horse' (it has no kulan class).
  - with `ai_named_only` (AI points only for a species a person named):
    96.4 % same, 1 changed, 3.6 % open = 3,379 series: 844 had one person
    (legacy closures), 396 two people, 1,755 three people (2:1 splits; the
    weighted lead of 2 vs 1 is ~0.95, so a split needs ~2 more agreeing
    votes). Most affected: pine marten 78 %, jay 71 %, quad bike 100 %,
    'other species' 100 %, squirrel 37 %, mustelids 28 %.
- **Agreed rule (owner, 2026-11-23), defaults of `rule_margin`:**
  points(species) = sum over people who named it of precision x n/(n+1)
  + 0.5 x DeepFaune score, the latter only if a person named that species;
  close when points(leader) - points(second) >= 1.5 and a person voted;
  "not identifiable" keeps today's rule (5 voters, majority). Effect: a
  series always needs two people; one person + AI never closes.
  Sweep with the fix (`logs/sweep_agreed_threshold_named_20261123.*`): at
  1.5, 2.07 people per series (today 2.05), 2.9 % of finished series need
  more votes. Not implemented on the site.
### Same day: weighted rule implemented in the site (not deployed, not committed)

- Owner: implement on the site, leave finished series as they are.
- shared-ct: `consensus.py` (+ `verifier_weight` = confirmed/(n+1), `grade_votes`,
  `pick_series_ai`, `weighted_close`), `verifier_weights.py` (new; table
  access, series AI answers, refresh with pg advisory lock, throttled
  background refresh when older than 24 h), `models.py`
  (+ `VerifierSpeciesWeight`), `utils.py` (`closing_decision` used by every
  vote, the moderator check and the admin recount; weighted recount reads
  pending series only).
- biomon: `config.py` (CONSENSUS_MODE weighted, threshold 1.5, AI factor 0.5,
  max age 24 h), `scripts/init_verifier_weights.py` (dry run / --apply,
  also the manual refresh), `scripts/probe_weighted_pending.py`,
  tests `tests/test_ct_weighted_consensus.py` (17).
- Decisions: the leader must also have a head-count majority so every
  reader (consensus_ctes ranks by heads) sees the same winner; moderator
  agreement on a closed series is judged by the majority rule, so a
  confirming vote never reopens a finished series; missing or empty table =
  majority rule (safe on a host without the init script). The checks use
  the request session's connection (a second connection on SQLite's shared
  pool rolled back the request's changes in tests).
- Full suite: 3135 passed, 44 skipped; 1 unrelated failure deselected
  (`test_docs.py::test_menu_link_for_everyone`, caused by the uncommitted
  `app/templates/base.html` changes already in the tree).
- Read-only checks on prod: dry run 963 records for 48 people;
  `probe_weighted_pending`: of 21,770 pending series 1,380 have 2+ people,
  the weighted rule would close 0 of them now (as the majority rule), so
  deploying changes no current series.
- Deploy (when asked): `init_verifier_weights --apply`, then shared-ct ->
  pointers in biomon and myproject (shared ct_db, both hosts need the code).

- Deployed 2026-11-23 (init --apply: 963 rows; HUP biomon and myproject;
  smoke 200; pending series changed: 0). Later the same day: export label
  for pending series where everyone agreed ('human identifications agree,
  awaiting more votes (unconfirmed)'), shared-ct dce67ba. On the biomon
  server only the camera_traps submodule was checked out at dce67ba: biomon
  master also carries 1907271 (uncommitted work of parallel sessions:
  error pages, logging, menu) which was pushed but NOT deployed; the server
  repo therefore shows the submodule as modified until a full pull.
- Later the same day, owner: threshold 1.49 and MIN_IDENTIFICATIONS 1, so
  one person with weight >= 0.99 plus DeepFaune (score ~1) may close a
  series. Fine sweep 1.40-1.50 (`scripts/sweep_threshold_fine.py`,
  `logs/sweep_threshold_fine_20261123.{csv,png}`): only 1.48 (0.34 %) and
  1.49 (0.23 %) are below the ~0.4 % of two people; at 1.49 one person
  closes almost only Empty (and marmot), animals still get a second person;
  1.66 people per series instead of 2.07. Guard added (shared-ct a6db56d):
  the majority fallback never closes with fewer than two people.
- Deployed 1.49 + MIN 1 on both sites (myproject 6efc167 pulled; on the
  biomon server the submodule was first set to a6db56d and config.py edited
  in place). Effective config checked on both hosts: MIN 1, weighted, 1.49,
  AI 0.5. No recount: about
  12k pending Empty series with one person + DeepFaune would close at once
  and be archived the next night; they close as they get votes, or via the
  admin button if the owner decides.
- Then the full pull on the biomon server (owner's request): `git checkout
  config.py`, reset the PAM worktree (its local changes were byte-identical
  to shared-pam 99d50ed), `git pull` to 4fd4771, submodules camera_traps
  a6db56d, pam 99d50ed. This also put 1907271 live: error pages, request ids
  in logs, `http_errors.js`, LOG_LEVEL INFO. Smoke with the new code before
  HUP (/, CT, PAM, 404 page, CT next-observation as admin), HUP, again after:
  all as expected, 0 errors; log lines now carry `rid=`. Server repo clean.
- Owner pressed "recalculate consensus" afterwards: 11,961 pending series
  closed, all Empty, one person + DeepFaune each (checked read-only); all
  had their last vote more than a day ago, so the nightly cleanup archives
  them at the next run. Expected misses by the backtest: ~0.2 %.
- No AI signal marks doubtful ones among the 11,961 (every frame of every
  model 'empty', no detector boxes, top-1 empty everywhere). Flagged instead
  the 50 that sit within 15 min of an animal series at the same location
  (4 within 2 min, 15 within 5), so the cleanup keeps them
  (`scripts/flag_empty_near_animals.py`, author weighted-consensus-audit,
  ids in `logs/flag_empty_near_animals_*.log`; admin list /admin/flagged).
- Admin page `/<lang>/camera-traps/admin/verifier-weights` (shared-ct
  0ae2e8e, `weights_routes.py`, `templates/verifier_weights.html`, button
  "⚖️ Ваги верифікаторів" in the admin panel header): people summary,
  person × species with n, confirmed, precision, weight, ✓ where one person
  + DeepFaune closes, filters by person and species, "Rebuild now" starts a
  background refresh. Deployed to both sites (full pull, server repos
  clean); anonymous access redirects to login; rendered as admin on both.
- Experience constant k (owner): weight = confirmed / (n + k), config
  VERIFIER_EXPERIENCE_K = 10 on both sites (shared-ct b326aba, biomon
  bce5bc3, myproject b812938). Sweep `scripts/sweep_experience_k.py`
  (`logs/sweep_experience_k_20261123.log`) at 1.49: people per series
  1.66 -> 1.69, closed by the first person 41 % -> 39 %, needing more votes
  2.8 % -> 3.9 %, contradicted 0.23 % -> 0.22 %. 10/10 now weighs 0.5, so
  two newcomers never close; "alone + AI" needs ~990 agreed votes on that
  species. Pending series closed by it now: 0. Weights page shows k.
- 2026-11-24, rule settings editable on the weights page (owner): new
  table ct_db.ct_settings (shared-ct 7b315f9, `ct_settings.py`, model
  CTSetting; biomon f7f010f, myproject 6d285fc). The weighted rule reads the
  closing threshold and the DeepFaune factor from it (30 s per-process
  cache, out-of-range ignored); config values are only the fallback, and
  the threshold fallback is now the conservative 1.5 on both sites.
  /admin/verifier-weights: ✏️ next to the threshold and DeepFaune cards
  opens one editor (− / + steps of 0.01, ranges 1.0-3.0 and 0.0-1.0),
  "Estimate" (read-only JSON: alone + AI from-weight, who gains or loses it
  on which species, pending series it would close now), "Save" with a
  confirm listing the changes; only changed values are written with login
  and time. Prod: `scripts.init_ct_settings --threshold 1.49 --ai-factor 0.5
  --apply` BEFORE the reload, so the rule never fell back to 1.5. Checked
  on both hosts: 1.49 / 0.5 in force, fallback 1.5; estimate on prod 2.0 s.
- Same day: the owner set threshold 1.5 and DeepFaune 0.51 on the page
  (alone + AI still from weight 0.99). Then k became the third setting
  (`verifier_experience_k`, 0-100, config fallback; shared-ct 0de53a2,
  myproject b8e4bea): weights, rule, page and estimate read it; the estimate
  compares old and new weights. Seeded k = 10 on prod before the reload.
  In force on both hosts: 1.5 / 0.51 / 10.
- Side findings: verifier 29 has Empty precision 0.71 over 4,976 votes;
  DeepFaune "horse" and "corvids" agree with people in 18 % / 8 % of series
  (label mapping worth checking).

## 2026-11-20: PAM verification taxonomy filters (deployed)

- Added mutually cascading class, order, family, species, and institution
  filters. The current species also appears centered above the verdict buttons.
- Applied the four-file patch to the production PAM worktree at `3840dbb`
  without a commit. Gunicorn master 1416419 handled HUP and all three workers
  were replaced. An authenticated smoke test against production data returned
  HTTP 200 for the verification page, family cascade, stats, and filtered queue.
- Rollback files and the applied patch are on the server at
  `/home/yura/.local/state/biomon/pam-verification.Xhoy3GOg`. The production
  PAM worktree contains local changes to reconcile before the next Git update.
- Shortened the labels to Class and Species. Reloaded with HUP and verified
  both labels in Ukrainian and English. The previous template is backed up at
  `/home/yura/.local/state/biomon/pam-labels.I8ZhDnc4`.

## 2026-11-19: AI calibration per series, not per frame (deployed 2026-11-19)

- Owner decision: calibration (`/admin/ai/accuracy`) counts one sample per
  series. The series' AI answer comes from SERIES_PICK_ORDER_SQL and its
  was_correct (same on all frames of one series+model+species, read with
  BOOL_OR); score = that species' best frame.
- Effect on prod (`logs/ai_calibration_per_series_20261119.log`): human
  66.8% per frame -> 89.3% per series, empty 97.7 -> 98.4, roe deer 99.1 ->
  98.9; sample sizes are now series (empty 50.7k, roe deer 3.95k).
- Speed: first version with `IN (verified series)` read ai_predictions twice,
  ~470 ms. One pass (`was_correct IS NOT NULL OR prediction_species_id IS
  NULL`, unmapped labels kept so the pick is the same as the hint's) ~285 ms,
  identical numbers. Old per-frame query was ~105 ms; admin-only page.
- Commits: shared-ct `6142f89`, biomon `c03f6a1`, myproject `2bb83d5`. Test
  `test_counts_series_not_frames`; full pytest 3098 passed (same `test_docs`).
- **Deployed 2026-11-19** (pull + HUP): biomon calibration page 200 in ~400 ms
  with data; myproject identify API 200, calibration 200, socket 302.

## 2026-11-19: One series-level AI answer for hint, filter and export (deployed 2026-11-19)

- Owner: series 132583 was listed under "Ведмідь бурий" in the /identify AI
  filter while the hint said "AI пропонує: Пусто, 100%". Seen several times.
- Cause: predictions are per photo (here 14 bear frames at 0.99, 13 empty at
  1.0) and three places reduced them to a series answer differently:
  hint `get_observation_ai_prediction` took the highest-scoring frame (empty
  wins on 1.0); filter `_winning_prediction_subq` and the options SQL took an
  arbitrary frame of the best model (DISTINCT ON without a per-frame order);
  export `AIPick` (data_export, also the nightly CSV backup) took the
  highest-scoring frame, so such series were exported as empty.
- Scale on prod: 1601 series mix empty and animal frames; 1393 had an 'Empty'
  hint despite an animal (955 pending, 30 completed, 563 archived).
- Rule now (`SERIES_PICK_ORDER_SQL` + Python `pick_series_prediction` in
  ai_runner): most accurate model, then 'empty' only when every frame is
  empty, otherwise the species on the most frames, ties by best frame score,
  then species id. Applied in all four places.
- Speed (prod, `scripts/probe_ai_series_pick.py`, read-only, loads the new
  modules from a folder so it runs before deploy;
  `logs/probe_ai_series_pick_20261119.log`): hint 2-3 ms both; queue with an
  AI filter ~390 -> ~300 ms; UNNP export ~350 ms both; filter options first
  ~290 -> ~420 ms because the planner expected ~300 prediction rows (got
  ~400k) and nested-looped species over all series; counting per species
  before joining species brought it back to ~270-300 ms.
- Effect on prod data: bear in the filter 4 -> 6 series, 'not empty' group
  7910 -> 8202, 'animals' 6129 -> 6383.
- Not changed: AI calibration (`ai_calibration`) scores `was_correct` per
  frame, so empty frames inside an animal series count as AI errors. A
  question of definition, left for the owner.
- Commits: shared-ct `6986a5c`, biomon `f494fac`, myproject `4bc43a5`. Tests:
  `tests/test_ai_series_pick_rule.py` (10), mocks updated in
  test_ai_quantity_max / test_ai_prediction_label_fallback, export-shape
  checks in test_ct_export_scoping. Full pytest 3097 passed, same unrelated
  `test_docs` failure.
- **Deployed 2026-11-19** (pull + HUP, graceful): biomon /uk/camera-traps/
  200, hint for 132583 now bear 0.99; myproject identify API 200,
  ai-species 200, socket 302. Parallel session releases (`797bc83`,
  shared-ct `682faf7`) were already on prod.

## 2026-11-19: Three-tier default /identify queue (deployed 2026-11-19)

- **Deployed 2026-11-19** (pull + HUP): biomon `fe21330`, myproject `f091a0f`
  (pytest 234 passed; identify API as admin 200, socket 302). Live latency of
  the default queue: ~265-310 ms warm, 443 ms first call
  (`logs/probe_identify_latency_after_three_tiers_20261119.log`); date sort ~12 ms.


- Owner approved: default 'priority_random' now ranks series with an animal
  vote (anything but 'Empty', NULL counts as animal) first, then only-'Empty',
  then untouched; random inside each tier (`_identify_tier_expr`, one
  correlated scalar on the probe photo). Review mode keeps two tiers.
- Speed, measured on prod with `scripts/probe_identify_tiers.py` (read-only,
  patches the sort in, so it works before deploy;
  `logs/probe_identify_tiers_20261119.log`): two tiers ~255-285 ms; three
  tiers ~340-350 ms. EXPLAIN showed execution unchanged (~270 ms) and ~100 ms
  of JIT compilation: the higher cost estimate crossed
  jit_optimize_above_cost. With `SET LOCAL jit = off` (only for this query,
  postgres only) three tiers run ~270 ms, i.e. no regression.
- Tried and rejected: LATERAL rewrite computing the probe photo once (~10%
  gain, awkward in the ORM). The real cost is the per-row probe over all ~52k
  pending series. A big win (~10x) would need a denormalised
  `observations.vote_tier` kept by `check_consensus_for_observation` plus a
  partial index; not done (schema change, sync risk).
- Commits: shared-ct `43ac251`, biomon `fe21330`. Tests
  `tests/test_ct_identify_three_tiers.py` (5); full pytest 3087 passed, same
  unrelated `test_docs` failure as below.
- Note: another session committed in parallel (shared-ct `e6b4d36`, biomon
  `8d0de46`, already on prod); my commit sits on top and only touches routes.py.

## 2026-11-19: Moderator review vote reopened agreed CT series (deployed 2026-11-19)

- Owner worried /identify showed a series that already had two votes
  (41928). Checked on prod: it had one 'Empty' vote (user 76, 20.09); the
  owner's vote was the second and closed it. Default sort is correct.
- Scan of all pending series found 126127 with three matching 'Empty' votes
  still pending. Cause: a moderator vote on a completed series (review mode
  lists completed series) went through `moderator_override` in
  `check_consensus_for_observation`, which reopened the series and returned
  without a recount, even when the moderator agreed.
- Fix (shared-ct `9d8d4a4`, biomon `398b9d4`): the series reopens only when
  the moderator's species are not all among the accepted ones
  (`_moderator_agrees`). Callers without `moderator_user_id` keep the old
  behaviour. Tests: `tests/test_ct_moderator_review_vote.py` (4).
- Full pytest 3077 passed; one unrelated failure (`test_docs::test_menu_link_for_everyone`)
  comes from the uncommitted `base.html` change of the error-pages work.
- 126127 itself: the owner pressed the admin consensus recount at 10:26 UTC
  (closed it) and manual archiving at 10:26:58 (archived). My recount call
  afterwards was a no-op (`logs/close_series_126127_20261119.log`).
- Also seen: 77% of the default "voted first" tier (17,369 of ~22.4k pending
  series) carry a single 'Empty' vote. A three-tier sort was proposed, not done.
- **Deployed 2026-11-19** (pull + HUP): biomon `398b9d4` (/uk/camera-traps/ 200),
  myproject `de12aa4` (pytest 234 passed; identify API as admin 200, socket 302).
  Logs: `logs/deploy_moderator_review_vote_*_20261119.log`.

## 2026-11-02: /identify Ctrl+Enter reopened the AI filter list

- Owner: after choosing an AI species (select2), Ctrl+Enter opened that
  dropdown instead of sending, even with keys on. select2 refocuses its box on
  close and opens it on Enter/Space/arrows in its own keydown handler, before
  the page handler on document sees the key.
- Fix: on `select2:close` of the scope and AI filters, blur the select2 box
  (next tick), as the species search already does after a pick.
- Reproduced in the UI harness with real clicks and keys: without the fix the
  list opened; with it the focus is on the page and Ctrl+Enter reaches the
  page handler. Test in `tests/test_ct_identify_view_all.py`.
- **Deployed 2026-11-02** (pull + HUP): shared-ct `c8f2e3e`, biomon `e6bd375`,
  myproject `1c2f666` (pytest 233 passed). /identify 200 with the fix in the page.

## 2026-11-02: /identify answer only after every frame was viewed (deployed 2026-11-02)

### Why
- Owner: a multi-photo series must not be submitted before all frames were
  shown. Guards against free-riders answering by the first frame, and against
  the owner's own slip of forgetting to restart autoplay after pausing it.

### What was done (shared-ct `identification.html`, CSS `?v=50`)
- Every frame shown by `displayCurrentPhoto()` (arrows, Home/End, autoplay,
  any jump) goes into `seenPhotos`; reset per series.
- Until all are seen, "Надіслати" carries `.submit-gated` + `aria-disabled`,
  shows `N/M` and a permanent hover title "view every photo first… not yet
  viewed: K". Not the `disabled` attribute: a disabled button shows no hover
  title in some browsers. A click does nothing (submit handler returns).
- Ctrl+Enter while gated shows the same text in `#unseen-warning` for 2 s
  (owner's spec), no jump to the unseen frame.
- Not gated: one-photo series, correcting one's own answer via "<"
  (`editingSubmitted`). Skip and Flag stay available.
- Client-side only: a determined user can still POST via the API. Owner's aim
  is habit and slips, not an adversary.
- i18n: one new string in the CT domain, en translated, compiled.
- Tests: `tests/test_ct_identify_view_all.py` (6). Harness: gated 1/6, click
  ignored, Ctrl+Enter warning visible then gone after 2 s, browsing all six
  ungates, submit works, next series gated again, autoplay counts frames.
  "<" could not be exercised in the harness (its fake API ignores
  `start_obs_id`); covered by the template test.
- **Deployed 2026-11-02** (soft: pull + HUP): shared-ct `c532fdb`, biomon
  `b4fa9bb`, myproject `92d9c2c` (pytest 233 passed). Server smoke: /identify
  200 as admin, gate markup and CSS `?v=50` present; myproject 302 as before.

## 2026-11-02: /identify switch to the next series took ~1 s (prefetch + cheaper query, deployed 2026-11-02)

### Why
- Owner: after submitting an answer, the next series takes about a second.

### Findings (prod ct_db, read-only, `scripts/probe_identify_latency.py`)
- The front end is strictly serial: POST submit-identification → only then
  GET next-observation-for-identification → only then the thumbnails load.
  Nothing for the next series is fetched while the verifier is still working.
- GET next series: ~0.4–0.6 s of SQL server-side with the default sort
  `priority_random` (~0.05 s with `date_desc`). EXPLAIN ANALYZE:
  - first-tier subquery `_identify_voted_subq` ("has anyone voted") joins all
    pending photos to all identifications (~0.4 s) although only ~5k series
    are candidates for the user;
  - the "not yet voted by me" NOT EXISTS seq-scans photos (820k rows, ~0.15 s).
  - Rewrites tried: correlated EXISTS (0.86 s, planner hashes it) and
    `photos.identification_count > 0` (0.36 s): both still seq-scan photos.
- POST submit: not timed (it writes); it issues one query per photo for the
  "already answered" check plus the consensus recomputation.

### Fix (owner chose "prefetch + SQL", same day)
- **Prefetch** (`identification.html`): after a series is shown, the page asks
  for the next one with `exclude_obs_id=<current>` and preloads its first 3
  thumbnails. Submit/Skip/Flag use it if the filters (query string) are the
  same, the same series is still on screen and it is < 2 min old; otherwise a
  normal request. A 404 from the prefetch falls back to a normal request
  (excluding the current series can be "nothing left" when it is not).
  Submit still waits for the POST before switching (no optimistic switch: a
  failed save must not be hidden behind a new series).
- **Server** (`routes.py`): new `exclude_obs_id` (repeatable, max 5) in both
  modes. Normal mode checks ONE photo per series (`_series_photo_probe`) for
  "voted by me" and for the priority tier. Valid because identifications are
  copied to every photo of a series; checked on prod: 29,411 pending
  (series, verifier) pairs, 0 partial. Rewrites with a correlated EXISTS over
  all photos or with `identification_count` were slower or relied on a counter
  that tests and imports do not always keep. Review mode unchanged.
  `has_other_identifications` is one query instead of a lazy load per photo;
  submit checks "already answered" in one query instead of one per photo.
- **Measured on prod (EXPLAIN ANALYZE):** verifier 580 → ~95 ms, admin
  (all 59k pending series) ~430 → ~310 ms. With the prefetch the wait after
  Skip is gone; after Submit only the save itself remains.
- UI harness (`scripts/identify_hotkeys_ui_harness.py`, now with a 0.6 s fake
  delay and `/__next_calls`): Skip switched in 12 ms; every prefetch carried
  the exclusion; a sort change discarded the prefetched series.
- Tests: `tests/test_ct_identify_prefetch.py` (6) + existing identify suites.
- Full suite: 2765 passed, 1 failed (`test_registration`, "no such table:
  user", test-order flake; passes alone 46/46). Log:
  `logs/pytest_identify_prefetch_20261102.log`.
- **Deployed 2026-11-02** (soft: pull + HUP, no init scripts): shared-ct
  `1318436`, biomon `8e14422`, myproject `67a4d2f` (its pytest 233 passed).
  On the server the next-series route takes ~0.1 s for a verifier and ~0.3 s
  for the admin (`scripts.probe_identify_latency`); myproject CT API smoke 200.

## 2026-11-02: PAM service plan page for the field + recorder model in the service log (deployed 2026-11-02)

### Why
- Owner wants the "service plan" table from manage-locations as its own page
  that reads well on a phone in the field: which recorders to service now,
  a map, KML export of any chosen set of points, coordinates to copy into a
  navigator, and service details (card, batteries, forecasts, last visit,
  recorder model). Managers only, within their institutions; reachable from
  the /uk/pam hub. Map and list must share one selection.
- The recorder model was not stored anywhere. Owner's list: SM Micro 2,
  SM Micro, SM Mini, SM Mini 2, AudioMoth, Other.

### What was done
- `pam_db.device_types` + nullable `service_visits.device_type_id`
  (migration `app/pam/migrations/0009_device_types.sql`, script
  `scripts.init_pam_device_types`, idempotent). Old visits keep NULL: shown
  as "unknown", nothing backfilled (owner did not choose a backfill).
- Service-log form on manage-locations: "Recorder model" dropdown, enabled
  and required only when the visit is an installation; server rejects an
  installation without it and drops it from any other visit. History shows it.
- `GET /<lang>/pam/service-plan` (`pam_service_plan`): role `manager` and
  locations of institutions from `manage_institution_ids` (not "can see");
  admin sees all. Data rendered into the page (one request on a weak signal).
  Forecast building moved into `_service_forecast_items()`, shared with
  `/api/pam/locations-with-status` (no behaviour change there).
- `service_forecast.current_equipment()` (pure): device from the last
  installation, latest fresh batteries and card with their dates; a new
  installation or a removal resets them; "kept" leaves the previous entry.
- Page: status filter, institution filter, Leaflet map with status-coloured
  points, cards (visit-by, model, batteries, card size, days left, schedule,
  last visit, last uploaded recording, lost days, coordinates). Tap on a point
  or a card toggles the same selection; bottom bar with KML export (built in
  the browser, styled by status) and copy coordinates; per card: copy,
  show on map, geo: link for Android navigators, Google Maps link; "Where am I"
  adds distances. Hub card in "Management" for managers; link from the plan
  block on manage-locations.
- Styles in `pam_style.css` (`svp-` prefix, `sp-` is the species editor),
  cache `?v=43`. No Bootstrap/Font Awesome on the site, so own buttons.

### Checks
- pytest: new tests in test_manager_scope_admin_pam (scope to managed
  institutions, closed to verifiers, empty for a manager with no managed
  institution, hub card), test_pam_locations (model required on install,
  stored, ignored on routine), test_pam_service_forecast (equipment, card size).
- Browser, `scripts/pam_locations_ui_harness.py` (no DB; now also fakes the
  plan data, honours $PORT): phone viewport, selection both ways, KML text,
  form dropdown enabled only for installation.

### Not done / next
- Deployed 2026-11-02: DB via `scripts.init_pam_device_types` (log in `logs/init_pam_device_types_20261102.log`), code pam bf135ed / biomon 684bd13, HUP. Prod check as admin: plan 200 with 102 locations, 38 with known batteries and card, model unknown everywhere until new installations; manage-locations has the dropdown; hub card shown.
- 2026-11-02 backfill: owner says every recorder installed in 2025-2026 was a
  Song Meter Micro 2 (so "Song Meter Micro" in older notes means the Micro 2).
  `scripts.backfill_pam_device_type --apply` set it on 41 installation visits
  (41 locations, no older installs exist); log
  `logs/backfill_pam_device_type_20261102.log` lists the ids for undo. Active
  points without an installation record in the log got it too, on the owner's
  OK: `--locations 110,33,12,279 --apply` put the model on the first visit of
  the current deployment (visits 4, 5, 6, 1). Because such a visit is routine,
  the update route now keeps a stored model (`COALESCE(:device_type_id,
  device_type_id)`), otherwise editing it would wipe the model (pam 2aed04d,
  deployed). Prod check: all 37 active points show SM Micro 2.
- The SD data rate (165 MB/h) is still one constant for every recorder; once
  models are recorded, other devices may need their own rate.

## 2026-11-02: AI hint showed English labels ("cow") without pre-selecting

- Verifier report: the AI hint on /identify sometimes shows the classifier's
  English label and does not tick the species (example: a cow).
- Cause: 10,001 DeepFaune predictions written 15-26 May 2026, before those
  labels got a row in `ai_label_map`, kept `prediction_species_id` NULL. Later
  predictions map fine, so no new cases appear. Labels: cow, equid, bird,
  mustelid, golden jackal, fallow deer, sheep, goat (~300 pending series).
- Fix 1 (data): `scripts/backfill_ai_prediction_species.py` fills the id from
  `ai_label_map`, NULL rows only (dry run by default). Applied on prod with
  the user's OK: 10,001 rows; logs/backfill_ai_species_*_20261102.log.
- Fix 2 (code, safety net): `get_observation_ai_prediction()` looks a NULL
  species up in `ai_label_map` by the lower-cased label, so a mapping added
  later works at once. Test: tests/test_ai_prediction_label_fallback.py.
  The AI filter list still reads `prediction_species_id` only; a new mapping
  needs the backfill script for it.
- Left as is: "undefined" (1,781 pending series, the model gave no species)
  and labels with no species in our reference (chamois, ibex, porcupine,
  reindeer). Possible follow-up: show "undefined" as "не визначено".
- shared-ct 24510ab, biomon 0b90603, myproject bd6bbf8; soft reload. Prod
  check: series 28321 -> {'species_id': -10, 'species_label': 'Корова'}.

## 2026-11-02: Count hotkeys on /identify (deployed 2026-11-02)

- A verifier asked for Ctrl/Cmd+digit = number of individuals. Not possible:
  browsers take Ctrl/Cmd+1..9 for tab switching before the page sees it.
  Used Shift+1..9 instead (Shift+0 = 10); plain digits still toggle tags.
- Shift+digit is checked before "?", because Shift+7 types "?" in the
  Ukrainian layout. Help still opens with physical Shift+/.
- Q focuses and selects the count field for counts above 10. Enter in that
  field now leaves it instead of submitting the form (Ctrl+Enter submits).
- The count field belongs to the species being entered, so with "+ ще вид"
  the key sets the count of the current species only.
- Checked in the harness by dispatched key events; shared-ct 491f5b5,
  biomon 4807738, myproject 552ec5e; both apps HUPed (soft reload), 200/302.
- Follow-up (user report): Shift+numpad digit still toggled a tag. With
  NumLock on, Windows drops Shift and sends the navigation key (End,
  PageDown, Insert...) with code NumpadN and shiftKey false. `digitShifted()`
  treats NumpadN + non-digit e.key + NumLock on as Shift. jQuery's event has
  no getModifierState, hence `e.originalEvent`. shared-ct 987d4e1, deployed
  with a soft reload.
- Follow-up (user request): a digit pressed before clicking into the count
  field silently toggles a tag. Two guards: an on/off button "⌨ увімк./вимк."
  next to "⌨ ?" (localStorage `ct-hotkeys-on`, on by default, everything but
  Ctrl+Enter stops; tag badges hide), and a 1.2 s yellow flash on a tag row
  or the count field whenever a key changes it. CSS ?v=48. shared-ct 1d5f5c6,
  biomon 2e4d474, myproject 187b727; soft reload, CSS served from prod.
- Hotkeys are now OFF until the user turns them on (user request), then
  remembered. New localStorage key `ct-hotkeys-enabled`: the first version
  wrote `ct-hotkeys-on=1` for everyone who merely opened the page, so reusing
  it would have left them on.
- Filter bar: "Регіон / Установа" and "AI вид" are select2 with search (same
  CDN build as the CT dashboards). "Пусто" (-1) is third in the AI list,
  right after "Не пусто", both in the template and in the JS rebuild after a
  scope change. CSS: the global `.select2-container { width: 100% !important }`
  also stretched the open dropdown (appended to <body>) across the page, and a
  38px !important rule made the field taller than its neighbours; both
  overridden for the bar only. CSS ?v=49. Harness now has 10 institutions and
  an AI list. Prod check as admin: options "Будь-який, Не пусто, Пусто
  (50287), Лише тварини, ...". shared-ct fb68b5a, biomon 6bc2e24, myproject
  8dbd718; soft reload.
- Bug after the default-off change: opening the page with keys off and then
  turning them on put each digit badge on its own full-width line. Cause:
  setHotkeysOn(false) -> closeTagSearch() -> renderTagKeys() called jQuery
  show()/toggle() while `.hotkeys-off .tag-key` hid the badge, and jQuery then
  wrote an inline `display: block`. Badges are now shown with
  `.css('display', '')`. A reload with keys already on hid the bug.
  shared-ct f2f691a, biomon 28a3ca8, myproject 5051f44; soft reload.
- User noticed Space "did something strange" with keys off. Cause: with the
  handler returning early, the browser default ran, and a mouse click leaves
  focus on the button, so Space or Enter pressed Skip/Send again (arrows move
  the species radio). Now, outside text fields: keys off -> Space, Enter and
  arrows are swallowed; keys on -> Enter is swallowed too (Space and arrows
  already had meanings). Ctrl+Enter stays the only key that sends. Side effect:
  arrows and Space no longer scroll the page there. Checked with real key
  presses in the harness (series id unchanged). shared-ct ac539f6, biomon
  412e626, myproject aabd7a0; soft reload.

## 2026-11-02: Keyboard shortcuts and help on /identify (deployed 2026-11-02)

### Why
- Owner asked for hotkeys on /identify (autoplay on/off, switching series,
  behaviour tags) plus a short help block at the bottom of the page.
- Before: only ←/→, Space (pause only) and an undocumented Ctrl+Shift+T.
  Bug found on the way: the handler bailed out on ANY focused input, so
  after a click on a species radio the keys went dead, and the browser's own
  ←/→ on a focused radio silently switched the chosen species.

### Decisions
- Tags get FIXED digit keys stored in the DB: `behavior_types.hotkey`
  (1..10, 10 = key "0", UNIQUE + CHECK). Owner's call: the usage ranking
  reorders tags with close counts, and learnt keys must not move. Seeded
  once from today's on-screen order (usage ranking); new tags get no key;
  moving a key is a deliberate UPDATE. Owner may revisit the approach later.
  Rejected: positional digits by ranking (keys drift), two-digit timed entry
  (every press waits for a timeout), letter mnemonics (differ uk/en, clash),
  per-user keys in localStorage (per browser, no shared instructions).
- Any number of tags stays reachable: `T` opens a tag search; while a query
  is typed the badges renumber the matches 1..9, 0 and a digit/Enter ticks one.
- Keys matched on `e.code` (physical key), so the Ukrainian layout works;
  fallback to `e.key` when a device sends no code.
- Ctrl+Enter submits (bare Enter is too easy to hit by accident). Flag 🚩 has
  no key (it opens a prompt).

### What changed
- shared-ct `models.py`: `BehaviorType.hotkey`.
- shared-ct `routes.py` `identify()`: keyed tags first in key order, the rest
  by usage; `behavior_hotkeys` passed to the template.
- shared-ct `identification.html`: one keydown handler (←/→, Home/End, Space
  toggles autoplay, [ ] speed, Shift+→ skip, Shift+← back, Ctrl+Enter, 1..9 0
  tags, T tag search, / species search, F favourite, I invert, ? help, Esc);
  digit badges on tags; `<details>` help table at the bottom (open state in
  localStorage); key hints in button titles. Species search: Enter now also
  leaves the field, Esc on an empty field leaves it.
- `camera_traps.css` (+ `?v=47`), CT translations (en).
- `scripts/init_behavior_hotkeys.py` (dry run by default, `--apply`).
  Dry run on prod (read-only, `logs/init_behavior_hotkeys_dryrun_20261102.log`):
  14 tags; keys 1 Moving, 2 Male, 3 Feeding, 4 Photo traps maintenance,
  5 Female, 6 Vigilance, 7 Adult with juveniles, 8 Dog walking, 9 Juvenile,
  0 Resting; no key: Social interaction, Biking, Grooming, Territory marking.
- `scripts/identify_hotkeys_ui_harness.py` (+ launch config
  `identify-hotkeys-ui`, port 5079): SQLite-only page for clicking through
  the keys. Checked there by real key presses: radio focus + ←, digits,
  F, [ ], Space, End, T search + digit, / search + Enter, Ctrl+Enter submit
  payload, Shift+→, ? help, dark theme.
- Tests: `tests/test_ct_identify_hotkeys.py` (order, badges, help rows,
  key range/uniqueness).

### Deploy (when the owner asks)
1. `venv/bin/python -m scripts.init_behavior_hotkeys --apply` BEFORE the code
   (the model declares the column; without it /identify 500s). ct_db is shared
   with myproject, one run covers both.
2. shared-ct commit → bump in biomon and `/var/www/myproject`, pull, HUP.

### Deployed 2026-11-02
- biomon pulled (1468114, shared-ct 7685cea). First `--apply` failed with
  `LockNotAvailable` on `ALTER TABLE behavior_types` (lock_timeout 5 s): a
  web worker's transaction held a read lock (the known idle-in-transaction
  bug). A minute later no lock holders; the retry applied. Keys on prod match
  the dry run (1 Moving … 0 Resting, 4 tags without a key).
- HUP biomon; admin smoke via test_client: /identify 200 with help block,
  CSS v47 and the 14 tags in key order; next-observation API 200.
- myproject bumped (0da98e5, its pytest 233 passed), pulled, smoked
  (/identify and next-observation 200) BEFORE HUP, then HUP: 200.
- Logs on the server: `/var/www/biomon/logs/deploy_behavior_hotkeys_*.log`.
- Follow-up (owner): help block moved into the left column (same width as
  tags + comment), shared-ct f3ba63e; pulled, graceful HUP of both apps
  while a verifier was working (HUP lets in-flight requests finish).

## 2026-10-30: Flagged series keep their photos; closing rule for multi-species series (deployed 2026-10-30)

### Why
- Owner noticed photos disappearing from series flagged for re-review.
  Prod check (read-only): 3 flagged series, 107 photos, 0 raw files left.
  72329 and 88709 were archived by the nightly cleanup (flag notes: "two
  raccoon dogs", "multiple species within a single series"); 92786 is
  `completed` with 3 thumbnails left and was due tonight (CLEANUP_DAYS=1,
  last vote 2026-10-29 11:38). Raw files of all three were already gone.
- Owner asked what happens when one verifier says dog and two say human:
  the series closes with human, the dog is lost. An auto-flag for such
  series was proposed and rejected by the owner (too many: 249 series/year
  for "any unaccepted species"). The narrow auto-flag (verifier named all
  accepted + one more) was coded and then REPLACED by the owner's rule below.

### What changed (shared-ct)
- `background_tasks.cleanup_old_photos` and its admin estimate
  `get_cleanup_statistics`: skip `Observation.flagged`. The "delete raw
  files of all non-favourites" button (`delete_unfavorited_raw_files`) skips
  photos of flagged series too. `cleanup.py` (orphans without a series) is
  unaffected by design.
- Unflag route: `admin` only (was any ct_verifier). The flag now decides
  whether photos may be deleted.
- Closing rule, `consensus.can_close` (owner's rule): if every verifier
  named one species, the old rule (top species > half). If someone named
  several, additionally every named species must be decided: named by more
  than half (accepted) or by fewer than half (rejected); exactly half keeps
  the series pending for the next verifier. Not naming a species counts as
  "not there". Same rule in the admin recalc button's SQL.
  On prod right now it changes nothing: no multi-species pending series;
  the recalc query closes 0 series with or without the new clause.
- Tests: `test_ct_flag_protects_from_cleanup.py` (cleanup, estimate, raw
  purge, unflag roles), closing-rule cases in `test_ct_consensus_rule.py`
  (+ 2000 random single-species series: can_close == old has_majority),
  two submit-level cases in `test_ct_identify_multi_species.py`; old unflag
  test now uses an admin; Postgres-only cleanup test schema got `flagged`.
  Full suite: 2711 passed.

### Deployed 2026-10-30 (shared-ct d1404ac, biomon b093030, myproject c388bf1)
No schema change (`flagged` already exists). shared-ct -> bump biomon and
myproject -> pull, HUP both. **myproject matters most**: the nightly
`cleanup-photos` cron runs from /var/www/myproject with ITS code.

### Follow-up: "Інший вид" keeps a series only as consensus (deployed 2026-10-30)
Owner spotted that the cleanup skipped a series if ANY verifier said
"Інший вид" (-2), even when everyone else agreed on roe deer. Prod
(read-only): of 4204 completed series 436 had an "Other" vote, 39 have it
as consensus, 397 (1913 photos) were kept forever by a minority vote.
Now `background_tasks._kept_by_consensus_ids` (consensus.py rule)
decides: only consensus-"Other" series are kept. Owner accepted that the
397 series become eligible and their photos are deleted on the first night
after deploy (flagged series and favourites stay protected). Prod check of
the new query: 39 series, as expected. Tests: two cases in
`test_ct_flag_protects_from_cleanup.py` (cleanup and estimate).

### Follow-up: "Неможливо визначити" needs five verifiers (deployed 2026-10-30)
Owner: a series closed as "not identifiable" (-6) after 2-3 votes is soon
cleaned away, although someone else might still recognise the animal.
Prod (read-only): 346 archived -6 series (342 with < 5 voters, photos gone),
80 completed (48 with 3-4 voters, 171 photos), 59 pending.
- `consensus.can_close`: if the top species is -6, at least
  UNIDENTIFIABLE_MIN_VOTERS = 5 verifiers; otherwise the series waits.
  Someone naming a real species keeps the old rule. Same in the recalc SQL.
- Cleanup keeps completed -6 series with < 5 voters (same helper), so the 48
  are safe from the moment of deploy.
- `scripts/reopen_unidentifiable.py` (dry run by default, `--apply`): sends
  those 48 back to the queue via `reopen_observation` (votes kept). Prod dry
  run: 48 series, 171 photos. Archived ones are not touched (no photos).
- Cleanup guard on prod after both rules: 87 series (39 + 48).
- Full suite: 2719 passed.
- Deployed both follow-ups together: shared-ct 4b1c479, biomon 6413963,
  myproject 5303233 (233 passed), HUP both, no downtime. Cleanup guard on
  prod: 87 series; nightly candidates 2154 -> 2503 series (5718 -> 7460
  photos), i.e. the minority-"Other" series are released as agreed.
  `reopen_unidentifiable --apply`: 48 series reopened (log
  /var/www/biomon/logs/deploy_reopen_unidentifiable_*.log); now -6 series:
  107 pending (all 913 thumbnails on disk), 32 completed (>= 5 voters),
  346 archived.

## 2026-10-29 (night): Several species per camera-trap series (deployed 2026-10-30)

Owner's request: a frame or a series can hold several species (fox and badger),
but /identify took one. Owner's conditions: "very careful, prod database, no
commit, test locally with triple attention, dry run first, check the effect on
current statistics".

### Design (decided with the owner)
- Storage: one row per (photo, user, SPECIES). Unique key changes from
  `(photo_id, user_id)` to `UNIQUE NULLS NOT DISTINCT (photo_id, user_id,
  species_id)`. No new table. Each species row has its own count and tags;
  the comment is shared.
- Consensus rule, one place: `app/camera_traps/consensus.py`.
  accepted = old top-ranked winner (always) + any other species named by MORE
  THAN HALF of the series' verifiers. Votes are people, not rows.
  Why the winner stays unconditionally: 395 closed series on prod have no
  strict majority (imports, moderators); requiring one would drop them.
  Why nothing moves today: with one species per verifier a second species can
  never exceed half, so accepted = {old winner}.
- Closing a pending series: unchanged meaning (top species named by > half of
  the verifiers, at least MIN_IDENTIFICATIONS people).
- Rejected: a child table per identification (every reader would need another
  join); "every species anyone named" (one careless vote would add species).

### What changed (shared-ct unless noted)
- `consensus.py` (new): SQL CTE `consensus_ctes(source_sql, rank_order)` with
  `RankedConsensus.accepted`, plus Python `tally_votes / accepted_species /
  has_majority`. Tests pin SQL and Python to each other.
- `utils.check_consensus_for_observation`: counts people (it counted distinct
  (user, species) pairs, which would have kept 2-people x 2-species series
  pending forever). `mark_observation_complete(accepted_species_ids=)`: AI is
  correct if it named any accepted species.
- `utils.migrate_pending_observations_to_single_identification` (admin
  "recalculate consensus" button): rewritten on the same rule. The old one
  compared ROWS with one species' voters: on the prod copy it would close 200
  pending series, 39 of them without a majority; the new one closes 161.
- `get_user_ct_stats`: COUNT(DISTINCT photo) instead of rows (same today).
- Submit (`routes.submit_identification`): accepts `entries` [{species_id,
  quantity, behaviors}], keeps the old one-species payload. Validation: 1..10
  species, no duplicates, "Пусто" (-1) alone, count >= 1. A photo the caller
  already answered is still left alone without `replace` (stale second tab
  must not add species). identification_count counts people per photo.
- Step back: `my_identifications` (all species); `my_identification` kept.
- Review mode: one line per verifier, "Лисиця ×2 + Борсук ×1".
- `verification_import`: rewrites a single-row answer as before, leaves a
  multi-species answer alone.
- Readers switched to `accepted`: top species, species filter cache,
  distribution map, activity heatmap, daily activity, gap analysis, location
  stats (series counted DISTINCT), export (one row per accepted species; the
  primary keeps its plain occurrenceID, others get `:taxon:<id>`; aggregation
  now joins on (series, species)), gallery (a series is found under each of
  its species), expertise (generalised to sets, identical numbers on
  single-species data, frozen old implementation in the test as reference).
- Tie-break: the readers that had none now resolve ties by species_id DESC
  (as the top-species chart already did). See "Effect on statistics".
- UI (`identification.html`): "+ ще вид" button, chips (click = back into
  the form, × = remove), entries sent on submit; CSS v=45; mobile order for
  the chips. EN translations added (CT domain).
- Not changed on purpose: `analytics_calculator` (monthly activity, trends)
  counts ANY species anyone named in a closed series, already before this
  change; it will count second species the same way.
- biomon: `scripts/init_multi_species.py` (DDL, dry run by default, --apply,
  --revert refuses once multi rows exist), `scripts/audit_multi_species.py`
  (read-only prod audit), `scripts/snapshot_ct_stats.py` (snapshot + diff of
  31 stats endpoints and 5 tables, sandbox-only), `scripts/sandbox_server.py`
  (dev server on the sandbox, port 5001, launch config `biomon-sandbox`),
  `scripts/sandbox_multi_species_e2e.py`.

### Safety setup
- The local `.env` CT_DATABASE_URL tunnels to PROD. All writes went to a
  private sandbox: a separate Postgres 16 cluster run as yura on the server,
  `/mnt/HC_Volume_104588395/ms_sandbox` (port 5544, localhost only), restored
  from `pg_dump` of prod ct_db (33 MB dump, 809k identifications). Tunnel:
  `ssh -N -L 5545:localhost:5544 yurastrus.dev`. Every script that writes
  checks `inet_server_port() == 5544` and refuses otherwise.
- Against prod only read-only work: the audit (READ ONLY transaction) and the
  migration dry run.

### Results
- Prod audit: 0 verifiers with >1 species per series, 0 duplicate (photo,
  user) rows, 11 NULL-species rows, 395 closed series without majority, 31
  closed series tied at the top.
- New consensus SQL on the whole DB: identical result to the old one, ~10%
  slower (1.0 s vs 0.9 s for all 99,490 decided series).
- Snapshot diff, old vs new code on the same data: identical for top species,
  all three export modes, gallery, monthly activity, AI accuracy table,
  statuses, expertise, behaviours, locations. Differences only where the old
  ROW_NUMBER had no tie-break; proven read-only that every differing series is
  a tie, 0 outside ties, 0 series with a second accepted species. The old
  arbitrary pick cannot be reproduced (it follows the query plan), so ties now
  resolve deterministically (species_id DESC). Final run on a clean copy:
  24 of 69,631 closed series (0.03%) change species; the largest shift is
  14 series moving from "Неможливо визначити" to a real species that tied
  with it (deer +5, others +1..+2). Logs: `logs/ms_snapshots/`.
- Sandbox writes: UI submit (roe x3 + tag, fox x1) wrote 2 rows per photo,
  counter = people; e2e with two pseudo-verifiers: series closes on the
  second, export gives 2 rows with stable IDs, both species in top species,
  map, heatmap; location stats +1 series (not +2); AI naming the second
  species counts as correct.
- Tests: new `test_ct_consensus_rule.py`, `test_ct_identify_multi_species.py`,
  `test_ct_expertise_multi_species.py`; updated import, export-scoping and
  mobile-order tests. Full suite green except the known order-dependent
  main-DB email/registration tests (also failing in earlier logs today).

### Deployed 2026-10-30 (owner asked), no downtime
1. Re-audit of prod (read-only) the same morning: still 0 multi-species
   answers, 0 duplicate (photo, user) rows; dry run unchanged.
2. Backup: `pg_dump` of ct_db -> `/home/yura/backups/manual/
   ct_db_before_multi_species_20261030_1001.dump` (33 MB; outside
   `postgres/`, which the nightly backup rotates after a day).
3. shared-ct ba12753, biomon 84c5f81, myproject e8c0a54 (its suite: 233
   passed on the new submodule).
4. Prod: pull biomon, dry run on the server, `--apply` (2.2 s incl. app start;
   log in `/var/www/biomon/logs/deploy_init_multi_species_*.log`), then HUP
   biomon. Smoke: public pages 200, CSS v=45; as admin (read-only test
   client) identify page has the "+ ще вид" button, next-observation,
   expertise, gallery, export, distribution map, gap analysis all 200.
5. myproject: pull, same admin smoke before HUP (5/5), HUP, 200.
6. HUP replaces gunicorn workers gracefully, so the site never stopped; the
   DDL held writes to identifications for ~1-2 s only.
7. Sandbox cluster stopped and deleted; local tunnel and dev server stopped.

Rollback if ever needed: code first (submodule back to 3d19400, HUP); the
new unique key can stay, old code works with it. `init_multi_species
--revert` only works while nobody has saved two species in one answer.

## 2026-10-29 (late): Species search box on /identify

A search field at the top of the species panel, right above "Загальні опції",
filters the list as you type (shared-ct `identification.html` + CSS).
- Every query word must be the START of a word in the label (split on spaces,
  hyphens, brackets), case-insensitive, apostrophe variants folded. Plain
  substring was tried first and rejected: "кун" also matched Єнот-полоскун.
  Latin names work too ("martes").
- Group titles with no visible species hide; "Нічого не знайдено" when empty.
- Enter ticks the first visible species and never submits; Esc clears.
- The input has no `name` (never sent with the identification); sticky inside
  the scrolling panel; the filter is reset after `form.reset()` on each new
  series.
- Tests: `tests/test_ct_identify_species_search.py` (static contract); the
  behaviour was checked in the browser on the local dev server.
- State: committed, pushed and deployed (biomon + myproject) on request.

## 2026-10-29 (evening): Bulk verifier editing on /admin/institution-access

Problem: adding several people as verifiers of one park meant opening each
user's form. Now each "Verify photos" / "Verify sounds" cell has two small
round buttons; other columns (manage, export) are out of scope.

What it does
- Green "+": every active non-admin user who does not verify that module in
  that institution yet, unticked. Tick + Save = `can_view_<module>` on the
  institution row (row extended, not replaced, via
  `VerificationRequestService._grant_institution`) and the global
  `ct_verifier` / `pam_verifier` role if missing (then the "rights granted"
  email). A pending verification request is approved for this park only;
  it stays open for other parks it names.
- Red "-": people who verify there, ticked. Untick + Save = view, export and
  manage of that module in that institution off (row deleted when it grants
  nothing). The role stays: the person may verify for another park. A red
  note under the name warns when export / manage go with it.
- Rows show name and login only, no email (a manager sees the whole list).
- Who: admin everywhere; a manager only in cells of parks they manage IN THAT
  MODULE. A manager may add anyone but revoke only people below them (not
  admins, not other managers); nobody revokes themselves (rows disabled,
  server skips them too).

Decisions and rejected alternatives (all owner's calls, same day)
- Untick removing the global role: rejected, hits every park.
- A per-institution `can_verify_*` flag: rejected, migration plus ~44 role
  checks in shared-ct, shared-pam and myproject.
- Search-to-add: rejected, you have to know names. Hence full lists.
- Manager's "+" limited to people already in their parks: rejected.
- Public locations (`visibility_level = 0`) stay open to every verifier, as
  before: untick removes the park's restricted locations only, and someone
  unticked from their only park becomes a public-only verifier who no longer
  shows on this page.
- Did not reuse `UserService._write_institution_links`: it rebuilds all of a
  user's rows from a form dict; flipping one row directly is safer here.

Where: `InstitutionVerifierService` in `app/admin/services.py`; routes
`GET/POST /admin/institution-access/<id>/verifiers/<ct|pam>` in
`app/admin/routes.py`; popup + JS in `admin_institution_access.html`; CSS at
the end of `static/css/style.css`; tests `tests/test_institution_verifiers.py`
(12). Root i18n domain updated (en translated, uk fuzzy guesses cleared).
Not checked in a browser (dev server runs on the prod DB behind login); the
owner chose to skip it. No migration, nothing to run on deploy.

Separate, found on the way: CT `flag/unflag` series routes check only the
role, not location access.

## 2026-10-29 (later): Species list polish, Red Book on pam_overview, species-page filters

All deployed to biomon (and shared-ct to myproject) on the owner's go-ahead.
- uk catalog bug: `pybabel update` put fuzzy guesses into the uk .po and
  `compile -f` shipped them ("Додати вид" showed as "стан невідомий"; the
  older "Невідомий вид" too). Cleared; `tests/test_uk_catalogs_no_fuzzy_guesses.py`
  now fails on any fuzzy uk msgstr in any domain.
- Species lists (CT, PAM): row lines, zebra on visible rows, Red Book names in
  red, sort by any column (Red Book by severity), PAM species visible to one
  role dimmed, viewport-high scroll box with sticky header and sticky
  "Edit" first column (horizontal scrollbar was only at the page bottom).
- pam_overview ranking: "ЧКУ" column (code/label/severity from
  `get_species_ranking`, constants in `app/pam/redbook.py`), sortable columns.
- pam_detailed did not restore filters from species links: it ignored dates,
  institutions and model, reset the URL confidence to 0.95 when evaluation
  thresholds loaded (species without a threshold), and clamped non-BirdNET
  confidence to 0.7 (model handler bound after the restore). Fixed; checked in
  the browser with two filter sets.
- One slip: the zebra and red-name commits went out while the owner's
  "don't commit/deploy yet" was in flight; not rolled back.

## 2026-10-29: Red Data Book of Ukraine 2021 status on species + species editors

Goal: show which species are in the Red Book, later use it in filters
across pages (step-by-step rollout; this is step 1).
- Source: ministry order No. 29 of 19.01.2021 (the list replaced the printed
  book). `scripts/redbook2021/extract_redbook_2021.py` turns the .doc (saved
  as .docx) into `redbook2021_animals.csv`: all 687 taxa, every class, kept in
  the repo so the import needs no Word.
- Storage: one column `species.redbook2021` VARCHAR(30) in ct_db and pam_db
  (no separate table: the two modules have independent species tables and a
  join would only complicate queries). Values are language-neutral codes
  (extinct, extinct_in_wild, endangered, vulnerable, rare, not_evaluated,
  data_deficient), NULL = not listed; CHECK constraint. DDL:
  `scripts/init_redbook2021.py` (= PAM migration 0008, same SQL for CT).
- Import `scripts/redbook2021/import_redbook_2021.py` (dry run default,
  `--apply`), Amphibia/Aves/Mammalia only. Match: exact binomial, then a
  SYNONYMS table (typos in the order itself: allbicilla, Gallingo, Denrocopos;
  taxonomy drift: Aquila clanga -> Clanga clanga, Parus cyanus -> Cyanistes
  cyanus, Bison bonasus -> Bos bonasus as CT has it, etc.). Same Ukrainian
  name with a different Latin is reported, never written. Re-run converges
  (clears stale codes).
- Applied on prod today: CT 16 of 90 species, PAM 95 of 344 (2 amphibians,
  62 birds, 31 bats). Re-run shows 0 changes. Logs:
  `logs/redbook2021_dryrun_*.log`, `logs/redbook2021_apply_*.log`.
- Species editors (admin only, both submodules): `/<lang>/camera-traps/admin/species`
  and `/<lang>/pam/admin/species`, cards in the hub admin blocks. Every column
  editable; Latin and common names free text; taxonomy, category,
  establishment means = dropdown of existing values + "add new"; picking a
  genus/family fills the ranks above it. Red Book and PAM required_role are
  fixed lists. CT system rows 'empty' / 'Homo sapiens' keep their Latin name
  (ai_runner looks them up by it). No delete (identifications/detections FK).
  Owner first wanted the pages outside /admin, then chose /admin as safer.
- Tests: `tests/test_species_admin.py` (21). Full suite: 2616 passed, 1 failed
  (`test_verification_institutions::test_the_form_carries_the_marker`) which
  passes alone and without these changes: order-dependent flake, not this work.
- Not verified in a browser: the dropdown JS (add-new toggle, taxonomy
  autofill) is covered only by reading; server side is tested.
- Deploy: `venv/bin/python -m scripts.init_redbook2021` already effectively
  done (prod DB was altered from dev through the tunnel), then code: submodules
  shared-ct 2c425ef, shared-pam 3d1f9f8 -> pointers in biomon and myproject.
- Next: show the status on species pages, then add a Red Book filter.
- Deployed the same day on the owner's request: biomon 9c5389a (init script
  re-run, idempotent; HUP; admin smoke of both editors 200, 90 and 344 rows).
  myproject: shared-ct pointer only (78d4479), its pytest 233 passed, admin
  smoke incl. the identification API 200, then HUP. myproject's shared-pam
  pointer was left where it was (f5bd0a2, 5 commits behind): PAM changes have
  been going to biomon only.

## 2026-10-27: Rights review page (/admin/access-review)

The two manual export cuts turned into an admin-only page, linked from
"Access by institution" (two buttons: camera traps, PAM).
- Form: action (revoke / grant), module, right (export / access), registered
  longer than N months (default 6, revoke only), verification threshold
  (default 50: series in CT, segments in PAM), exceptions (logins).
- "Analyse" lists proposals grouped by person, with a checkbox per person and
  per institution row; "Apply" changes only the ticked pairs, and only those the
  rule still proposes when re-run server-side (stale or crafted forms change
  nothing). Every apply is logged with the admin id and the pairs.
- Grant (owner's addition): proposes the right to whoever verified at least N
  there and lacks it; export only on top of access; a note warns when the
  person lacks the role that makes the right effective.
- Never revoked: admins, exceptions, young accounts, and (owner) the managers of
  that institution: managing it in either module protects all rights there.
- Revoking access also clears export and manage in that module and drops a row
  that grants nothing; granting access creates the row if needed.
- Logic in `app/admin/access_review.py`; `scripts/trim_ct_export.py` is now its
  CLI twin (`--direction`, `--right`, `--months`, `--min-units`).
- Prod dry run today (exceptions dbu, daria, bohdan): revoke export 0 / 0
  (already cut), revoke access CT 178 rows / 24 people, PAM 171 / 15; grant
  export CT 44 / 9, PAM 5 / 5; grant access CT 22 / 12, PAM 6 / 4. Nothing
  applied from the page yet.
- Tests: `tests/test_access_review.py` (18); full suite 2594 passed.

## 2026-10-27: Camera-trap export rights trimmed (first of a planned bulk cut)

Owner's rule: a person registered more than 6 months ago (before 2026-04-27)
keeps `can_export_ct` for an institution only after verifying at least 50
series on that institution's locations; otherwise the flag goes, for that
institution only (view, PAM and manage untouched). Excluded by the owner:
`dbu`, `daria.svidzinska`, `bohdan.datsko`.
- New `scripts/trim_ct_export.py` (dry run by default, `--apply`, `--exclude`).
  A series counts once if the person identified any photo of it; archived series
  count (archival keeps identification rows).
- Dry run first: 50 rows / 8 people; after the exclusions 29 rows / 6 people
  (m.vysochyn 15, vasylyna 5, Pavlo2007 3, tonya.tarasova 3,
  marichkamartsiv 2, vasyl.mochan 1). Applied in one transaction; a second dry
  run shows 0 left. Kept: 4 rows with 50+ series; 38 people younger than
  6 months not in scope.
- The full list of switched-off rows (to revert by hand if needed):
  `logs/trim_ct_export_before_apply_*.json` -> `revoke`; output in
  `logs/trim_ct_export_apply_*.log`.
- Same rule for PAM (`--module pam`, flag `can_export_pam`). Unit = verified
  segment (`segment_verifications` -> `segments` -> `recordings.location_id`),
  threshold 50; the 13 legacy segments without a recording are ignored. Same
  exclusions. Applied 23 rows / 4 people (m.vysochyn 15, Pavlo2007 4,
  vasylyna 3, vasyl.mochan 1); re-run shows 0 left; 1 person keeps 3 rows,
  14 people younger than 6 months. List: `logs/trim_pam_export_before_apply_*.json`.

## 2026-10-27: Manager rights per institution + "access by institution" page

Owner's problem: the global `manager` role made a person manager of every
institution they could see. Wanted: manager in park A, only verifier in park B;
manager rights granted by an admin only. Plus a new page that shows access per
institution (who manages / verifies / exports), to spot gaps and excess.

**Model.** Two flags on `user_institutions`: `can_manage_ct`, `can_manage_pam`
(migration `c3d9e1f27a40`). The role stays the gate, the flags say where:
`User.manage_institution_ids(module)` = manager role AND manage flag AND view
flag. Losing the role switches every flag off without touching rows.
Alternatives rejected: a role per link (bigger change to every `has_role`
call); deriving the role from the flags (hides who is a manager at all).

**Migration seed.** Every current manager gets `can_manage_X = can_view_X`, so
nothing changes on deploy; the admin narrows it afterwards.

**Scoped actions** (shared-ct / shared-pam `access.py`: `manage_institution_ids`,
`manages_any`, `can_manage_institutions`; hosts without the method, i.e.
myproject, fall back to the old meaning):
- CT: upload pages and location pickers, create-batch / process-single /
  finalize / batch-status / uploaded-files (batch must sit on a managed
  location; process-single also checks the location matches the batch),
  classification and verification import, create-location (now manager-only and
  the institution must be managed; was ct_verifier with any institution),
  manage-locations, update/create location, validity toggle, deployments,
  data quality, service log, location coverage, expertise, gallery favourites,
  /identify review mode and the moderator vote.
- PAM: manage-locations, location details/create/update (update had no
  per-location check at all before), service log, coverage, import.
- Admin: managers offer and edit only institutions they manage; the manage
  column exists only in the admin's form and the flags are ignored in a
  manager's POST; `admin`/`manager` roles are never offered to a manager
  (`ADMIN_ONLY_ROLES`). Fixed on the way: a manager saving a user rewrote all
  rows and dropped the parks the manager did not see; those rows are kept now.
- Verification-request queue and "new request" emails go to managers of the
  named park only.
- Left global on purpose (no institution in the action): SDM, PAM segment ZIP
  upload, PAM evaluation recalculation/cleanup, CT stats recalculation,
  contributors' full names.

**New page** `/admin/institution-access` (admin: all institutions, manager:
those they manage): columns Manage / Verify photos / Verify sounds / Export /
View only, people as badges in the user-list colours, red "nobody" where a park
has no manager or no verifier, filter "only institutions with gaps". User list
got a switch to it and a ★ on managed parks.

**Audit of real managers** (`scripts/audit_manager_scope.py`, read-only on
prod; before the migration it simulates it on a SQLite copy with the
migration's own `seed_sql`): all 7 managers keep exactly the same institutions
and locations (CT 916/879/882/3/108/48/916, PAM 79/26/26/0/0/0/99). Logs:
`logs/manager_scope_before_*`, `logs/manager_scope_after_sim_*`.
One intentional reduction: review mode used to include public locations of any
institution. All 30 public CT locations belong to ПЗ "Розточчя" (445 series);
5 managers without that park (#29, #33, #34, #39, #50) can no longer moderate
them. They still see and verify them.

**Incident (no harm):** the first simulation used `create_app('testing')`,
which keeps the .env database URL, so `create_all()` and a role insert ran on
the production main DB. The insert failed on the first row (unique key) and
rolled back; prod is at alembic head with no new tables and 10 roles. The
script now uses its own SQLite engine with an assert.

**Tests:** `tests/test_ct_manager_scope.py` (23), `tests/test_manager_scope_admin_pam.py`
(20); 30 older test fixtures now give their managers explicit manage flags.

**Deployed 2026-10-27 ~19:35 UTC.** Server: `git pull` + submodules, then
`flask db upgrade` (f4a5b6c7d8e9 -> c3d9e1f27a40; log on the server in
`logs/deploy_manager_split_upgrade_*`), seed set 105 manage flags per module =
sum of the 7 managers' institutions (25+22+23+2+1+1+31), HUP. Smoke as admin and
managers #29, #39 (11 CT/PAM/admin pages incl. review mode): all 200.
`scripts.audit_manager_scope` on the real rows: no manager lost anything
(`logs/manager_scope_after_deploy_*`). myproject: shared-ct bumped to 99c186d
(commit 32136f2, its 233 tests pass), deployed and HUPed; admin and a manager
(fallback path, manage ids = visible ids) get 200 on the CT pages.
Follow-up (owner): person badges on the new page rendered in the global link
blue; forced white text, style.css bumped to v=4, deployed (37010d2).
Regression found and fixed the same day (owner removed manager from
daria.svidzinska and ira.shpakovska; checking their access showed it):
`/pam/manage-locations` is open to `pam_verifier`, but the split had narrowed its
list to managed institutions, so verifiers saw an empty map; and a misplaced
replacement had narrowed the read-only PAM service history to managers. Now the
page lists what the user sees, marks only managed locations editable (read-only
note otherwise) and offers only managed institutions in the editor; history is
back to "sees the location". shared-pam 5d90be5, biomon 98b7970, deployed.
On prod: daria 79 locations / 0 editable, ira 26 / 0, bohdan.datsko 26 / 26.
Lesson: a page gated below `manager` must never be scoped by manage ids.

## 2026-10-26: Forecast numbers set from the field data

Owner's answers: every recorder is a Song Meter Micro; Summary logs stay on
the F: drive (not uploaded); lithium brands differ (Energizer/Pixel until
2025 ran ~3 months, Varta bought in 2026 last little longer than NiMH). No new
site feature wanted, only right numbers.
- SD rate fixed at 165 MB/h (24 kHz 16-bit mono WAV); per-location rate
  learning removed (the sub-165 bounds it found were data errors).
- Battery calibration only from runs of the last 365 days, so a brand change
  under one type flows through: lithium now 339 h (n=12, 2026 Varta), NiMH
  2500 252 h (n=3).
- `battery_types.estimated_recording_hours` on prod set to field values with
  `scripts/set_pam_battery_field_hours.py`: 1: 300->260, 2: 240->210,
  3: 220->200, 4: 450->340 (log in `logs/set_pam_battery_field_hours_*`).

## 2026-10-26: Song Meter Micro battery logs checked against the forecast

Owner pointed to `F:/1_Acoustic_recordings/1_Hearable_recordings`: each
deployment folder has a `*_Summary.txt` with voltage per minute. New read-only
`scripts/analyze_songmeter_battery.py` (output in `logs/songmeter_battery_*`).
208 deployments (2023-2026), all 24 kHz, 5-min files (~165 MB/h).
- NiMH: 76 runs to cut-off, median 261 recorded hours (IQR 237-286). Matches
  the biomon calibration (258 h, n=5).
- Lithium: only 6 runs to cut-off, median 432 h; biomon log says 360 h (n=15).
  Not resolved.
- Voltage is flat down to 5.3 V (~250 h left), then 5.1 V ~135 h, 5.0 V ~68 h,
  4.8 V ~27 h: a log's last voltage would give the real charge of "kept"
  batteries. Not wired into biomon yet (needs a decision from the owner).

## 2026-10-26: PAM recorder service forecast reworked (manage-locations)

Owner asked to improve the service ("Сервіс") logic of
`/uk/pam/manage-locations`. Proposal first, then all four stages approved.

**Diagnosis on the real log** (106 visits, 51 locations, joined with
`recordings`): the SD forecast used a fixed 290 MB/h, so a 64 GB card was
"full" after 35 days while real runs lasted 50-114 days, which made the card
the limiting factor almost everywhere. "Batteries kept" was counted as 200
fresh hours and a kept card as empty. Rated battery hours did not match the
field (lithium AA rated 450 h, median of 15 real runs 360 h). Locations with
recordings but no log looked like ordinary "unknown". The status endpoint ran
one query per location; `lang_code` was pasted into SQL with an f-string
(SQL injection for any logged-in user) in the service history and species
biotope queries.

**Done (shared-pam):**
- `app/pam/service_forecast.py`: pure module. Visits are replayed with
  carry-over of kept batteries and cards; battery capacity per type and the SD
  rate per location are learned from completed runs; statuses ok / warning /
  critical / overdue / stopped / removed / inactive / no_log / unknown; "visit by"
  date and days of data lost.
- `routes.py`: status API rewritten around one range join (~0.3 s instead of a
  query per location; a `LATERAL MAX()` variant took ~5 s), `?location_id=`
  for the panel; create/update share `_parse_service_visit` (purpose-dependent
  fields, no future dates, hours 1-24); new delete endpoint; only author or
  admin may edit/delete; `lang_code` bound as a parameter.
- Template: new legend, tooltips, forecast block in the panel, form rules and
  prefill from the last visit, delete button, service plan table; form hidden
  for users who cannot save. CSS in `pam_style.css`. i18n: pam domain cycle,
  all new strings translated.
- Tests: `tests/test_pam_service_forecast.py` (new) and
  `tests/test_pam_locations.py` (status tests rewritten for the new query
  shape; validation, edit-rights and SQL-parameter tests added).

**Decisions / assumptions:**
- `is_operational` is not used for calibration: in the log it says "not working"
  next to comments like "batteries still alive".
- The SD rate bound is per location, not global: two runs show about 115 MB/h,
  most others 210-290 MB/h (likely different sample rates), so one global
  minimum would hide real alarms.
- A removal stores card "kept" and 0 h instead of making the columns nullable
  (no prod schema change).
- "Stopped" only when the deployment's data are in, silent for 7+ days AND the
  forecast is exhausted; silent data with resources left is treated as a
  partial upload.

**Deployed 2026-10-26** (git pull + HUP, no init scripts; biomon only, myproject has no shared-pam). Prod check as admin via test_client: status API 200, 99 locations in 0.34 s; single-location forecast, page and history 200.

**State:** committed, pushed and deployed. Not checked in a browser
(owner checks UI). Next: owner review of the plan table; consider an index
`recordings(location_id, datetime_start)`; seasonal battery calibration once
there are winter runs per type.

## 2026-10-26: Investigation: photo order inside a series on /identify (no fix yet)

Owner report: in a series the animal sometimes "jumps back" (half way across
the frame, then at the start again). Investigation only, no code changed.

**Cause (confirmed on prod ct_db, read-only).** Every viewer path
(`routes.py` ~3323, ~4174, ~4387, ~4551) does
`sorted(observation.photos, key=lambda p: p.captured_at)`. `Observation.photos`
has no `order_by`, and `captured_at` has whole-second resolution (0 series with
sub-second times). Burst cameras take 2-3 shots in the same second, so ties are
broken by whatever order PostgreSQL returns rows (≈ heap order). With the
parallel /upload-fast pool (4 concurrent `process-single`) rows are inserted in
random order, so the heap order is not the camera order. The grouping SQL
(`fast_upload.py`) also breaks ties by `photo_id`, so `sequence_number` is
wrong in the same places.

Numbers (`scripts/probe_series_photo_order.py`): 44,251 multi-photo series
(pending/completed); 96.6 % contain ≥2 photos in the same second (IMG_ 100 %,
I_ 99 %, IMAG 92 %); **6,888 series (15.6 %) are shown out of camera order**
(6,805 pending, 83 completed). Example obs 115525: `I_00271a, I_00271c,
I_00271b`. Not a clock-rounding problem in the cameras: they simply don't
store sub-seconds; the filename counter (and a/b/c burst suffix) does hold
the true order. Only 5 tie-free series disagree with filename order, all
counter rollovers (IMG_0999 → IMG_0001), where time order is right.

**"Дата (спочатку нові)".** That option only orders series by
`series_start_time DESC`; photos inside a series are still ascending and the
frontend never re-sorts. Likely perception: one long visit split into several
series is walked end → start. Not a bug in the code.

**Fix (same day, owner's go-ahead).** shared-ct `509a22d`:
- `utils.sort_series_photos` + `SERIES_PHOTO_ORDER_SQL` =
  `captured_at, original_filename COLLATE "C", id`, used by all four viewer
  paths, the legacy `group_batch_into_series`, the flagged page's first photo
  and `photos_chronological`.
- `fast_upload.group_batch_into_series_sql`: one `shot_ord` window drives LAG,
  the series index and `sequence_number`. Checked on prod (read-only SELECT)
  for obs 115525: `I_00271a, b, c, I_00272a…` numbered 1..9.
- Plain string order rather than natural sort, on purpose: Python `str`
  comparison equals PG `COLLATE "C"`, so viewers and `sequence_number` agree.
  Camera counters are zero-padded, so natural sort would add nothing.
  Series boundaries don't change (tied photos have the same time).

**Existing numbers:** `scripts/renumber_series_photos.py` (dry run by default,
`--apply` writes, idempotent). Dry run on prod: 103,990 photos in 22,068 series
would change. All of them are same-second ties: 35,496 match the old
`(captured_at, id)` numbering, the rest came from the legacy path that sorted by
`captured_at` alone. Not applied yet (owner deploys).

Tests: `tests/test_ct_series_photo_order.py` (8). Full suite 2488 passed,
44 skipped (`logs/pytest_series_order_20261026.log`).

**Deployed 2026-10-26 ~10:00 UTC** (owner's request): biomon `2b6ef88` and
myproject `8557c37` (shared-ct bump, its pytest 231 passed) pulled, both HUPed;
biomon 200, myproject 302. Prod check: `/api/next-observation-for-identification
?start_obs_id=115525` as admin returns `I_00271a, b, c, I_00272a, b, c…`
(before: `a, c, b`). Renumber applied: 103,990 photos updated, recheck 0.
Server log: `/var/www/biomon/logs/deploy_renumber_series_photos_<ts>.log`.

**Incident right after deploy (~10:04-10:07 UTC), myproject only.** /identify on
myproject showed `Unexpected token '<', "<!DOCTYPE"...`: the API returned an HTML
500, `AttributeError: 'Institution' object has no attribute 'label'` in shared-ct's
`photo_rights_holder`. That call came with shared-ct 24a7505 (2026-09-18) and was
already in the pointer pulled on 2026-10-20, but myproject's gunicorn evidently
never reloaded after that pull (first traceback ever at 10:04 today, right after
our HUP). myproject's own Institution model had no `label`. Fixed in myproject
`bce12df` (copy of biomon's `label` + contract test that every `inst.<m>()` the
submodule calls exists on myproject's model), deployed and HUPed; the endpoint
returns JSON with the institution name for default, date_desc and start_obs_id.
biomon was never affected.

## 2026-10-20: Docs / manual module (`app/docs`, submodule shared-docs, private repo)

Branch `feature/docs-module`. Code NOT deployed yet (owner deploys: needs sudo).

**Production DB migrated** (owner's request, 2026-10-20 11:16 local) through the
tunnel: read-only precheck (alembic b93e7d21c604, no `doc_*` tables, 10 public
tables), offline SQL preview reviewed (only CREATE TABLE/INDEX of new tables,
3 topic INSERTs, alembic version UPDATE; every "DELETE" in it is an `ON DELETE`
FK rule of the new tables), then `flask db upgrade d0c5a1b2c3e4`. Postcheck:
version d0c5a1b2c3e4, 16 tables, row counts of user/role/institutions/
user_institutions unchanged (78/10/31/563). Logs:
`logs/docs_migration_{precheck,sql_preview,apply,postcheck}_20261020_*`; script
`scripts/docs_migration_precheck.py`. The running old code ignores the new
tables, and update.sh's own `flask db upgrade` is now a no-op for this step.

**Menu and search engines (owner's request).** The "ІНСТРУКЦІЇ" menu item sits
right after SDM and, like SDM, is shown to admins only while content is being
written. The pages themselves are public and meant to be found on the web:
- published, non-members-only pages are `index, follow` and listed in
  `/sitemap.xml` (via `app/docs/seo.py::sitemap_entries`), with `lastmod` from
  the last edit and an hreflang cluster only for languages that really exist;
- an English URL showing the Ukrainian fallback is `noindex, follow`;
- `base.html` got a `{% block hreflang %}` so the docs layout can emit only the
  real languages (the stock block needs `lang_code` in view_args, which the docs
  blueprint pops into `g`, so docs pages had no hreflang at all);
- robots.txt disallows only the editor/history/admin/preview/upload URLs
  (`DOCS_ROBOTS_DISALLOW`); drafts return 404, members-only pages redirect to
  sign-in and are not in the sitemap.
Consequence to keep in mind: once a guide is published it can be found in
Google even though the menu link is hidden. Keep unfinished pages as drafts.

**Goal (owner).** A manual/wiki for guides and methods (camera traps, acoustic
recorders, using the site) that several people edit in a simple web form, with
"who changed it and when", pictures/diagrams in the text, per-topic editing
rights granted in the admin, and admin-only protection of important pages
(licence). Built as an independent module like shared-ct / shared-pam.

**Decisions.** See `app/docs/WORKLOG.md` and `app/docs/README.md`. In short:
DB-backed pages edited with EasyMDE (reused from myproject articles), topics
table (ct, pam, general), `doc_editor` per-topic rights, `locked` per page,
full-text `doc_revision` log with diff/restore, safe Markdown (no raw HTML),
images re-encoded with EXIF/GPS stripped. Rejected: git-Markdown as source
(editors are field staff), copying myproject `articles` as is (host-bound, no
rights/history/images).

**Host changes in biomon.**
- `app/__init__.py`: register `docs_bp` at `/<lang_code>/docs`.
- `migrations/versions/d0c5a1b2c3e4_add_docs_module_tables.py` (head was
  b93e7d21c604): 6 new tables + 3 seeded topics. Only new tables.
- `base.html`: nav item "ІНСТРУКЦІЇ"; `admin_home.html`: card "Інструкції:
  редактори" (admins). Translations updated with the 4-step babel cycle.
- `babel.cfg`: comment that app/docs has its own uk->en table.
- `tests/test_docs.py`: 20 tests (rights, locks, drafts, concurrent edit, sitemap/robots/meta, admin-only menu,
  restore, renderer safety, EXIF stripping, upload rejection, i18n coverage).
  Note: `db_session` keeps one app context per test, so Flask-Login caches the
  first user in `g`; `_login()` there drops `g._login_user` on every switch.
  Full suite (`logs/pytest_docs_module_20261020_1102.log`): 2452 passed,
  44 skipped, 1 failed: `test_registration.py::test_duplicate_username_is_rejected`
  ("no such table: user"), green alone and together with test_docs.py. Same
  kind of order-dependent flake as noted 2026-08-28 and later; the suite's
  isolation problem is still open.
- `scripts/docs_demo_server.py`: local demo on a throw-away SQLite DB
  (`.claude/launch.json` entry `biomon-docs-demo`, port 5055).

**Agent path (later the same day).** `flask docs list/import/export` and page
bundles (uk.md + en.md + images/) so an AI agent can publish a guide it wrote
from any source; the editorial rules live in `app/docs/AGENTS.md` (pointer added
to CLAUDE.md), people's guide in `app/docs/USER_GUIDE.md`. Writing imports run
on the server only. `tests/test_docs.py` now 26 tests (bundles, example page).
`update.sh`: comment that the private submodule uses the server's stored GitHub
credentials; checked: the server can `git ls-remote` shared-docs.

**Flaky test follow-up.** Two more full runs after the failure: run 1 green
(2457 passed, `logs/pytest_flaky_hunt_1_*`), `test_registration` also green
with all `test_p*` files before it (3 runs). Not reproduced. Likely mechanism
(not proven): the in-memory SQLite engine uses StaticPool, i.e. ONE connection
shared by every thread, and the app starts fire-and-forget daemon threads
(`app/utils/emails.py`, `app/utils/notifications.py`, CT/PAM background jobs)
that open their own app context; a thread finishing during the next test can
touch that shared connection between that test's `create_all` and its first
insert. Candidate fix for a separate change: a per-test file-backed SQLite DB
or patching `threading.Thread` for app-level fire-and-forget calls in tests.

**Next.** Push shared-docs (private repo; the server reaches GitHub as
yurastrus via its stored https token and SSH key, so `git submodule update
--init` in update.sh can fetch it), merge to master, owner runs `./update.sh`.
Then: add `instance/docs_uploads` to backups, grant editors, write first pages,
submit the sitemap in Search Console once pages exist.

## 2026-10-19..20 — CT verification: anonymous verifiers, step-back, CLEANUP_DAYS=1

Deployed 2026-10-20 07:49 UTC (biomon 72e3e40, myproject db55097, shared-ct 7d756b2).

**1. Anonymous verifiers in the photo viewer** (`/observation/<id>/photo/<i>`).
The right panel showed usernames of everyone who identified the photo, which
breaks blind verification. `view_photo` no longer loads User rows; each
identification gets `verifier_label` = "Верифікатор N", numbered by the
earliest identification id across the whole observation, so the same person
keeps the same number on every photo of a series. Tests:
`tests/test_ct_photo_viewer_anonymity.py`. Other pages that may still show
names (identify review mode, export) were not audited.

**2. Step back on /identify to correct a submitted series.** Motivation (user):
on long runs of empty series the hand clicks "Надіслати" by habit and the
species is wrong; before this the only fix was editing the DB.
- Narrow grey `<` button (34 px like 🚩, `#back-btn` in `camera_traps.css`)
  before "Надіслати"; history of the last **3** submitted series, in page
  memory only (lost on reload, a skipped re-opened series drops out).
- Re-opening uses the existing `start_obs_id` path; it now returns
  `my_identification` (species, quantity, comment, behavior_ids) and the form
  is pre-filled over the AI suggestion.
- `submit-identification` accepts `replace: true`: deletes the caller's own
  rows on that series, decrements `photo.identification_count`, and if the
  series was `completed` calls new `utils.reopen_observation` (series+photos
  back to `pending`, `ai_predictions.was_correct` cleared), then inserts and
  re-runs consensus. Without the flag the route stays insert-only, so a double
  click never rewrites a vote. A correction never clears `is_favorite`
  (shared flag, form doesn't know which photo was starred).
- Verified on prod by the user (Козуля → Пусто on obs 92896: id 756588 gone,
  replaced by 756589, identification_count stays 2).
- Tests: `tests/test_ct_identify_step_back.py` (13). Gotcha found: the `app`
  fixture keeps one app context for the whole test, so Flask-Login caches the
  first client's user in `g._login_user`; multi-client tests must pop it
  before each request.
- Decided against: an "N same answers in a row" warning (user: not needed).
- Considered, not done: delaying consensus closure by 5 min
  (`consensus_due_at` column + cron sweeper). Not needed while step-back works.

**3. `CLEANUP_DAYS` 0 → 1** (both `config.py` here and `myproject/app/config.py`).
The nightly `flask cleanup-photos` (cron 20:45 UTC, runs from
`/var/www/myproject`, so *its* config governs) archives completed series whose
newest identification is older than `CLEANUP_DAYS`. The old comment said
"0 = disabled"; in fact 0 archived everything closed that same day (706 series
/ 761 photos on 2026-10-19). With 0 a corrected vote on a series closed
earlier in the day pointed at deleted files. 1 keeps a day for corrections;
a correction also refreshes the newest identification time, so it restarts
the clock. Not in `.env`, code only.

**Next:** stage 2, "Мої ідентифікації" page (deeper history, filter by
species, uses the same `replace` path; hide/flag edit for `archived` series).

## 2026-10-21 — Vynnyky project: VL5_SOSNSHYL

New PAM location VL5_SOSNSHYL (49.82427, 24.12048), institution 2 (VYNLIS),
`state_province='Lviv Oblast'`, plus installation visit 2026-10-21 12:00
("around noon"): NiMH 2500, 64 GB, 24 h/day, purpose 2, is_operational NULL.
Institution inferred from the nearest locations (151 m from Vynnyky Forest p. 6).
Script: `scripts/add_vynnyky_vl5_2026_10_21.py`.

## 2026-10-19 — Vynnyky project: 5 locations + installation visits

From the user's GPS export (installed 2026-10-09): VL2_MIXED, VL3_YAR,
VL4_SVITLYI, VL1_BEECH, VF1_VERBA, institution 2 (VYNLIS, Vynnyky project),
`state_province='Lviv Oblast'`, name_en = name. One `service_visits` row each:
installation (purpose 2), NiMH 2500, 64 GB, 24 h/day (round-the-clock, confirmed by user;
was first assumed), local times as typed (seconds dropped, alt/acc not stored: no column).
Script: `scripts/add_vynnyky_locations_2026_10_09.py`.

## 2026-10-19 — Installation visits for OBROSHYNE-1..5

`service_visits` for locations 409-413: purpose 2 (installation), 2026-10-18
12:00 (user said "around noon"), NiMH 2000 (id 2, lower bound of 2000-2800),
64 GB card (id 3, guess), 24 h/day (round-the-clock, corrected by user), is_operational NULL; the approximations are
noted in `comments`. Script: `scripts/add_service_visits_obroshyne.py`.

## 2026-10-19 — Service visits of 2026-07-21 (5 PAM locations)

Back-filled from the user's chat notes (none of 21-22 July was in the DB; no
visits at all between 2026-07-04 and 2026-09-17). Inserted `service_visits`
ids 88-92: 121 Chorni ozera (12:45), 389 near centroid (13:16), 400 Yavorivskyi 2
(13:34), 401 Yavorivskyi 3 (13:56), 399 border with YNPP (14:21). 64 GB card
(id 3) everywhere; NiMH 2500 (id 1) except 399 = NiMH 2000 (id 2). Same
defaults as the 09-17 batch (purpose 1, 6 h/day, is_operational NULL).
The 22 July coordinates (locations 404, 405) are location creation only, no
visit data given, so no visits were added. Script:
`scripts/add_service_visits_2026_07_21.py`.

## 2026-10-19 — Service visits of 2026-09-17 (3 PAM locations)

Matched the user's three WhatsApp-style notes to locations by exact coordinates
(distance 0 m): 9 (Verechytsi ponds st. 2_3), 393 (Horbky pine plantation),
394 (Horbky wolf place). Inserted `service_visits` ids 85-87 via tunnel 5433:
purpose 1 (routine maintenance), 6 h/day (the value in all earlier rows),
`is_operational` NULL (unknown), user_id 1, no comments. Battery: black = NiMH
2500 (id 1), lithium = id 4; card 64 GB = id 3, 256 GB = id 5. Times stored as
typed (app stores datetime-local as-is; DB tz is UTC). Script:
`scripts/add_service_visits_2026_09_17.py`.

## 2026-10-19 — Five OBROSHYNE PAM locations added

Added OBROSHYNE-1..5 (location_id 409-413) directly to `pam_db` through the
SSH tunnel (5433), mirroring `api_create_pam_location` in `app/pam/routes.py`:
`locations` row (name = name_en, lat/lon + `geom` SRID 4326, visibility 0,
`state_province='Lviv Oblast'`) plus one `location_institutions` row for
institution 31 (Obroshyne project, code OBROSHYNE). No biotopes assigned
(not specified; can be set on /pam/manage-locations or via the landcover
auto-assign). Script: `scripts/add_obroshyne_locations.py` (idempotent guard).
Next: set biotopes if wanted.

## 2026-10-16 — GBIF on the CT gap analysis page

Question: where is a mammal known to be present but the cameras missed it,
and where does nobody know anything? GBIF is an independent presence source;
the camera-only species pool cannot contain species no camera ever recorded.

Decisions (user, 2026-10-16): species = all mammals a camera trap can record,
not only those already on cameras; no citation/DOI needed, so the plain search
API (reliable, no GBIF account); window = last N years with N = 20, easy to
change.

### Files (shared-ct)
- `gbif_cache.py`: fetch (occurrence/search, 300 per page, year-split past
  the 100k offset limit, 3 retries), filters, aggregation to 1 km EEA cells,
  cache read (`load_gbif`, never raises), background refresh with status in
  `calculation_log` (`source_name='gbif_cache'`), same pattern as
  `biotope_autoassign.py`.
- `models.py`: `GbifTaxon` (`gbif_taxa`), `GbifCellCount` (`gbif_cell_counts`:
  taxon × 1 km cell × year × uncertainty bucket → records).
- `gap_analysis.py`: `build_grid(..., gbif=)` adds `gbif_records`,
  `gbif_species`, `gbif_missed` (in GBIF, not recorded by the camera in that
  cell) and `knowledge` (both / camera / gbif / none) to every cell, empty
  ones included; `summary.gbif` lists species GBIF knows in the shown cells
  that no camera recorded anywhere.
- `gap_routes.py`: GBIF only for taxon mammals/all; grid cache key carries the
  GBIF update stamp; `POST /api/gap-analysis/gbif/refresh` (admin, 202/409),
  `GET /api/gap-analysis/gbif/status`.
- Template: layers "GBIF: видів у клітинці" and "Прогалина знань"
  (categorical), GBIF line in tooltips, "Є в GBIF, камерою не зафіксовані" in
  the cell panel, a panel listing mammals never recorded by cameras, admin
  refresh button with polling, GBIF count in KML descriptions.
- Scripts: `scripts/init_gbif_cache.py` (DDL, `--refresh` to fill in the
  foreground), `scripts/probe_gbif_cache.py` (read-only: fetches GBIF and
  builds the grid in memory, writes nothing).

### Filters and why
- Taxa: orders Carnivora, Artiodactyla, Perissodactyla, Lagomorpha; families
  Erinaceidae, Castoridae, Sciuridae, Myocastoridae, Hystricidae; plus any
  camera species outside them. Seals and domestic forms excluded (the record's
  own taxonKey is checked: GBIF folds dogs into Canis lupus at species rank).
- **Own data excluded**: dataset b587c2e3 (Roztochya camera traps). On the real
  area it was 4692 of 15387 fetched records (30%); without it the cameras would
  confirm themselves. More keys via `CAMERA_TRAP_CONFIG['GBIF_EXCLUDED_DATASETS']`.
- Uncertainty buckets 1/5/10 km, coarser dropped; a record counts on a grid
  only if its bucket fits the cell; no stated uncertainty counts from 5 km.
- Query area: bounding boxes of the study-area parts (all valid locations,
  same buffer + closing as the page), points then tested against the exact
  area (3508 records were inside the boxes but outside the area).
- Window: `gbif_year_window()` is the one place for the rule
  (`GBIF_YEARS_BACK = 20`); the cache holds `FETCH_YEARS_BACK = 40` so N can
  grow to 40 without a refetch.
- Vernacular names: GBIF lists them unordered ("кролик свійський декоративний"
  first for the rabbit); `pick_vernacular` takes the preferred flag, then the
  name most sources share, then the shortest. Camera species keep CT names.

### Real data (read-only probe, 2026-10-16)
Refresh ~2 min (90 queries over 10 boxes). Window 2007-2026: 6945 records, 34
species, 22 of them on cameras. Not on cameras: Equus przewalskii 144, stoat
51, European mink 44, least weasel 12, American mink 8, rabbit 8, stone marten
5, coypu 3, sika 2, muntjac 2, white-tailed deer 1, Atelerix algirus 1.
5 km grid: both 139, camera only 73, GBIF only 104, nothing 411 cells. Most
frequent "in GBIF, missed by camera": fox, red squirrel, roe deer, wolf.

### Deploy
1. `venv/bin/python -m scripts.init_gbif_cache` on prod (creates two tables).
2. Code: shared-ct → biomon (and myproject pointer).
3. Press "Оновити дані GBIF" on the page as admin (or
   `scripts.init_gbif_cache --refresh`). Server needs outbound HTTPS to
   api.gbif.org. Until then the page says GBIF is not loaded; nothing breaks.

### Deployed 2026-10-16 (by the agent, on request)
- biomon: pulled 145bcc2 (shared-ct f85b653, shared-pam f5bd0a2), ran
  `scripts.init_gbif_cache` (tables created), HUP reload; smoke 200/302 as expected.
- GBIF cache filled on prod with `scripts.init_gbif_cache --refresh`: 7005
  records kept of 15387, 35 species (22 linked to camera species), years
  1991-2026; same numbers as the local read-only probe.
- myproject: submodules bumped to the same tips (1fcf77b, its tests 231 passed),
  pulled on the server, HUP; pages 200/302.
- Checked as admin on the server (test_request_context, read-only): CT grid
  200 in 1.5 s with GBIF (6940 records in the window, 14 species not on
  cameras at 5 km), PAM grid 200 in 7.4 s.
- Logs: `/var/www/biomon/logs/deploy_gbif_init_*.log`, `deploy_gbif_refresh_*.log`.

### Open
- PAM (birds) would need GBIF SQL/async downloads: eBird volume is far beyond
  the search API; also exclude the Roztochya PAM datasets (790244fc, af2b5fb0).
- Periodic refresh (cron) not set up; the button is enough for now.

## 2026-10-15 — Map tools on both gap analysis pages

Purpose: the gap pages are used to choose where to put new cameras and
recorders, so the map now lets you plan points and take them to the field.

- **Planned points** (CT and PAM): "Додати точку" mode, click the map to add,
  drag to move, rename/delete/zoom in the side list. Export to **KML** (asked
  for; Google Earth, OsmAnd, Locus) and **GPX** (Garmin handhelds do not read
  KML). Each exported point carries a description: the grid cell under it and
  its composite, effort, species and pool sensitivity (PAM: hours and diel
  coverage, plus the buffer radius). Points live in the browser's localStorage
  only (per-viewer convenience, nothing sent to the server); every storage call
  is guarded so a private window just does not persist.
- **Ruler** (CT and PAM): click vertices, live distance to the cursor,
  double-click or Esc finishes; the last measurement stays until cleared or a
  new one starts. Uses Leaflet `map.distance` (great-circle).
- **Buffer ring** (PAM only): slider 50 to 2000 m, default 500, step 10. Dashed
  rings around recorder locations when "Локації реєстраторів" is on, and around
  every planned point immediately. Slider moves all rings live.
- While a tool is active, clicks on grid cells do not open the cell panel.
- Code: `static/js/gap_map_tools.js`, one copy per submodule. Duplication is
  deliberate (user, 2026-10-15: submodules must stay independent), so the
  copies may evolve separately; no parity test for them.
- Planned points and their rings use their own pane (z 660) with
  `pointer-events: none` and an SVG renderer: a canvas there would swallow the
  clicks meant for the grid, the same trap as the location points.
- Layout feedback the same day: site-wide `.btn` styles stretched the buttons
  to full width and the side panel outgrew the map. Tool buttons became icons
  (📍 📏 🧽) in a horizontal Leaflet control on the map (top left); the side
  panel keeps a one-line buffer slider (PAM), a one-row-per-point list and small
  KML/GPX/🗑 chips (own `.gap-chip` class, not `.btn`); long hints moved to
  `title` tooltips.
- No JS runtime locally (no Node), so the JS is checked statically
  (`tests/test_gap_map_tools.py`) and by reading; the UI needs a manual check
  after deploy.

## 2026-10-15 — PAM gap analysis page (Beta)

The acoustic twin of the CT gap analysis page below:
`GET /<lang>/pam/gap-analysis`, hub card "Прогалини в даних" in the PAM hub,
APIs `/<lang>/api/pam/gap-analysis/{grid,cell/<code>,kernel,biotopes}`. Same
three dimensions on the same EEA grid with the same estimators; the differences
are what acoustics needs.

### Files (submodule shared-pam)
- `app/pam/gap_metrics.py`: a **copy** of the CT `gap_metrics.py`, not an
  import. shared-pam and shared-ct are separate packages and must stay
  importable alone. The copies may evolve separately (a first parity test
  was replaced the same day by standalone hand-computed checks, after the user
  confirmed duplication is fine). Acoustic additions:
  `EFFORT_TARGET_HOURS` (300/600/1200 h for 1/5/10 km), `diel_coverage`
  (clock hours with at least 60 recording minutes; night = 21:00-04:59).
- `app/pam/gap_analysis.py`: reads pam_db into `GapData`, `apply_threshold`,
  map layers.
- `app/pam/gap_routes.py`: page + API, cache, access. Registered from
  `app/pam/__init__.py`.
- `templates/pam_gap_analysis.html`; styles in `static/css/pam_style.css`
  (PAM forbids inline `<style>`, a smoke test enforces it; cache-buster v=31).

### Decisions
- **The confidence threshold is the main filter.** Slider 0.70 to 1.00, default
  0.95, step 0.01. Scores are fetched once down to 0.70 as the best score per
  (location, local day, species); the slider re-filters that in memory. First
  load ~9 s on the full DB (26M detections), every slider move ~0.1 s.
- Verification refines the threshold where it exists: consensus-rejected
  detections never count, consensus-confirmed ones count at any threshold. Only
  ~8.7k of 26M detections are verified, so this barely moves the numbers.
- Scores are rounded to 4 decimals in SQL so that a 0.95 threshold includes a
  stored REAL 0.95 (0.94999998). Other PAM pages compare the raw REAL and
  exclude it; the difference is a handful of detections at exact boundaries.
- Effort = recording minutes (`recordings.duration_minutes`). Only 189 of 586k
  recordings have no detection at all, so the recordings table is a fair record
  of effort (empty files are not systematically missing).
- Unit default = recorder-week. Autocorrelation is stronger than in camera
  traps: at 0.95, P(detected tomorrow | today) = 0.56 vs mean daily p 0.11.
- Local day and hour in Europe/Kyiv.
- New diel layer and per-cell 24-hour bar chart: a dawn-only schedule says
  nothing about owls or nocturnal migrants. Not part of the composite (kept at
  the CT definition: effort × pool sensitivity × seasons).
- Taxon groups by `species.class`: birds (default), amphibians, bats, all.
- Model picker (reference / other models / any) reuses
  `_confidence_value_sql` / `_confidence_filter_sql`.
- Kernel bandwidths 0.5/1/2.5/5 km (default 1 km), smaller than CT.
- No "unverified cells" layer: there is no verification backlog notion here.

### Access
Same as the CT page now: page, card and API for every signed-in user
(`GAP_ANALYSIS_MIN_ROLE = None`). Locations: public + the user's PAM
institutions (`pam_access.allowed_institution_ids`), admin sees all. Species:
`required_role` filter as on other PAM pages (bats are admin-only); the cache
key carries institutions and roles.

### Real data (Oct 2026, admin, birds, 0.95)
84 locations with recordings, 7.4k recorder-days, 48.7k h; 225 species kept of
279 at 0.70. 13 cells at 5 km, 7 estimable; coverage ~0.99 everywhere, so
again pool sensitivity carries the composite. The "hardest to detect" table at
0.95 is topped by oystercatcher, herring gull, bean goose: most likely BirdNET
false positives in a forest region. That is the threshold trade-off made
visible; the methods section says so.

### Tests
`tests/test_pam_gap_metrics.py` (hand-computed estimators + diel/effort), `test_pam_gap_analysis.py`
(threshold, verification, grid, fetch via mocked connection),
`test_pam_gap_routes.py` (access, role filter, threshold clamp, model SQL,
cache, translations). `conftest.mock_pam_conn` now also patches
`app.pam.gap_routes`. Full suite: 2377 passed, 44 skipped.
Probe on a real DB (read-only): `venv/Scripts/python -m scripts.probe_pam_gap_analysis [taxon]`.

### Open
- Per-species thresholds from the evaluation page (P(correct) ≥ 0.95 by
  logistic regression) would be more defensible than one global slider: a
  natural next option for the threshold control.
- The pool keeps false positives that pass the threshold in ≥3 units; a
  minimum number of locations per pool species could be tried.

## 2026-10-14 — CT gap analysis page (Beta)

New page `GET /<lang>/camera-traps/analysis/gap-analysis` (hub card "Прогалини
в даних"). The question it answers: *where does a non-detection mean
something, and where did we simply not look enough?* Three dimensions are kept
separate instead of being collapsed into one number by default.

### What was built, in five stages
1. **`gap_metrics.py`** (pure, no Flask/DB): EEA grid on EPSG:3035 with the SDM
   module's cell-code convention; incidence-based Chao2, sample coverage
   (Chao & Jost 2012), rarefaction/extrapolation curve (Chao et al. 2014, what
   iNEXT does for `incidence_freq`), units needed for 95% coverage / 90% of
   Chao2; per-species detection probability; pool sensitivity; temporal
   coverage; log effort score; geometric-mean composite; Gaussian kernel
   effort surface.
2. **`gap_analysis.py`**: one read of ct_db (5 queries, 2.4 s on prod data for
   912 locations / 46.5k camera-days) into `GapData`, then pure builders for the
   grid, kernel, biotope table and cell detail.
3. **`gap_routes.py`**: page + 4 JSON endpoints (`grid`, `cell/<code>`,
   `kernel`, `biotopes`) with a 10-minute per-process cache keyed on the
   caller's access rights. Kept out of `routes.py` (7.8k lines).
4. **`templates/gap_analysis.html`**: Leaflet map with 8 layers, 1/5/10 km
   grids, red→green ramp, grey for "no cameras", dashed outline for "too little
   data to estimate"; click a cell for its accumulation curve (Chart.js), the
   species recorded and the species most likely missed; detectability table;
   biotope table; plain-language methods.
5. CT-domain i18n, tests, docs.

### Decisions and why
- **Camera-day definition** = the coverage-calendar rule (deployment days ∪
  series days with gaps ≤ `COVERAGE_MAX_GAP_DAYS` filled) plus two guards:
  days whose series are all unverified are not effort (nothing on them can be a
  record yet), and a deployment counts only if it holds at least one verified
  series day. Without the second guard, deployments whose photos never reached
  the DB would read as long, empty, "well-surveyed" periods.
- **Sample coverage turned out too optimistic on real data**: median 1.0 at
  every scale, because roe deer / red deer / wild boar dominate the incidences
  and coverage weights species by commonness. Added **pool sensitivity**: the
  mean, over the species pool, of P(recorded | present) given the cell's
  effort, recorded species counting as 1. Rare species weigh the same as common
  ones. The composite uses this, not coverage. Coverage and Chao2 stay as their
  own layers.
- **The pool is local** (species recorded within 50 km, ≥3 units). A scope-wide
  pool faulted Carpathian cells for missing kulan and steppe marmot.
- **Detection probability** = units with a record / units at locations where
  the species was ever recorded. Biased upward (conditioned on known presence);
  documented on the page as fine for ranking cells, not a substitute for an
  occupancy model. Real values: lynx 0.016/camera-day (~180 days for 95%),
  forest polecat 0.007 (~430 days), roe deer 0.12 (~24 days).
- **IDW rejected** in favour of a kernel density of effort: IDW interpolates a
  value and would paint a "well-surveyed" band between two distant cameras.
  The kernel bandwidth is read as home-range scale (1 / 2.5 / 5 / 10 km).
- **Study area** = 5 km buffer around cameras, morphologically closed by 10 km,
  so holes between clusters up to 20 km apart show as grey cells. 1 km grid on
  the whole DB: 13.2k empty cells, 3.5 MB JSON; capped at 20k empty cells.
- Taxon group default **mammals**; domestic species (`DOMESTIC_SPECIES_IDS`)
  and negative-id higher-rank placeholders are excluded from richness.

### Tests
`tests/test_ct_gap_metrics.py` (27), `tests/test_ct_gap_analysis.py` (22),
`tests/test_ct_gap_routes.py` (15). Hand-checked estimator values; SQL replayed
through a mocked session (BOOL_OR / ANY are Postgres-only).
`scripts/probe_gap_analysis.py` runs the whole pipeline read-only against a real
ct_db and prints timings and distributions.

### Access (follow-up, same day)
Testing phase: the **page and its hub card are admin-only**
(`GAP_ANALYSIS_ADMIN_ONLY = True` in `gap_routes.py` + `{% if is_admin %}` in
`overview.html`). The **JSON API requires login only**, no role, so opening the
page later means flipping the flag and dropping the template guard; the page then
needs login like the API. The API applies institution access to every query.

Found on the way: `role_required` redirects anonymous users to `auth.login`,
which does not exist (`main.login` does), so it raises `BuildError`. Every
existing use stacks `@login_required` first and never reaches that branch; the
gap page does the same. The decorator itself is left untouched.

### Feedback round 1 (same day)
- **Camera points stayed under the grid** after a layer switch: one shared canvas
  draws in insertion order. Points now sit in their own pane (z-index 650) with
  an SVG renderer; the pane has `pointer-events: none`, so clicks still reach
  the cells and only the points catch hover. (A second canvas would have
  swallowed every click on the grid.)
- **Managers see the tool too**: `GAP_ANALYSIS_ADMIN_ONLY` became
  `GAP_ANALYSIS_MIN_ROLE = 'manager'` (role hierarchy lets admins through), card
  guarded by `can_manage`. `None` opens the page to every signed-in user.
- **Institution visibility** was already the module rule (`get_institution_filter`:
  public locations + the user's institutions; admin sees all); now pinned by a
  test for a one-park manager.

### Scientific audit (same day, on request)
Formulas re-derived against the iNEXT source (`incidence_freq`): f0, the
coverage A term (both the Q2>0 and Q2=0 branches), rarefaction and both
extrapolations match. R is installed but iNEXT is not, so no numeric
cross-check was run. The problems were in the assumptions, checked on prod data
with `scripts/audit_gap_analysis.py` (read-only):

1. **Half the effort is unverified.** 73.5k pending vs 57.5k verified series;
   25.4k of 53.8k location-days hold only unverified series; 45 locations have
   nothing else. Excluding them from effort is right (nothing on them can be a
   record yet), but they used to vanish: cells with cameras showed as grey
   "no cameras". Now kept as `pending_days`, cells with only pending days get
   status `unverified` (purple), a new **Верифіковано** layer shows the
   verified share, tooltips/popup/stats show pending days. The gap map now
   separates "no fieldwork" from "verification backlog".
2. **Day units are autocorrelated.** P(record tomorrow | record today) = 0.235
   vs mean daily p 0.080 (×3). Chao2 and 1-(1-p)^T assume independent units, so
   day units overstate both. **Default unit is now the camera-week**
   (`DEFAULT_UNIT`); day stays selectable.
3. **Partial weeks** (introduced by 2): 10 scattered days in 10 weeks counted
   as 10 full weeks of exposure (lynx: 59% "would have been detected" instead
   of ~15%). Detection side now uses a rate per full-unit equivalent: p = hit
   units / (camera-days / L), exposure = camera-days / L (`UNIT_LENGTH_DAYS`).
   Incidence statistics keep counting units as occasions. Effect on prod:
   weekly estimates are now slightly *more* conservative than daily (forest
   polecat 469 vs 434 camera-days for 95%), as autocorrelation predicts.
4. **Coverage 1.0 from a single singleton.** With Q1=1, Q2=0 the
   bias-corrected f0 = Q1(Q1-1)/2 = 0, so one species seen once gives
   coverage 1 and Chao2 = S_obs (iNEXT does the same). 45 of the 107 cells with
   coverage 1.0 (5 km, day units) were this case. Kept, but flagged
   `unstable` (Q1>0, Q2=0) and drawn with a dotted outline.
5. **Composite with no species pool** returned 0 (red). Now None ("cannot
   say"). Also documented: effort and pool sensitivity both grow with units, so
   the composite leans on effort.
6. **Kernel bandwidth** now shows the home range it implies: 95% contour of a
   bivariate normal = 2πσ²ln20 ≈ 18.8σ² (σ 1 km ≈ 19 km², 2.5 ≈ 118, 5 ≈ 471,
   10 ≈ 1882 km²).
7. Documented, not changed: deployment intervals with unusable/non-functional/
   stolen flags never count, but verified series days inside them do unless the
   user ticks QC (module-wide opt-in rule); the species pool ignores habitat
   (otter/beaver show as "likely missed" in dry cells); p is conditioned on
   known presence (upper bound).

### Opened to all signed-in users (same day)
`GAP_ANALYSIS_MIN_ROLE = None`: page, card and API for every signed-in user.
Data stay limited by institution access (public locations + the user's
institutions; admin sees all). Anonymous users get the login redirect and no
card. Setting a role in the constant restricts the page again.

### Not done / next
- Browser check by the user (no JS runtime on this machine for a syntax check;
  JS was reviewed by hand).
- Environmental gaps beyond biotopes (elevation / WorldCover share of the study
  area vs of the cameras) need DEM/landcover per cell, i.e. the SDM module.
- An occupancy-model detection probability would replace the naive one.
- Effort targets per scale (365/730/1460 camera-days) are conventions to tune
  after feedback.

## 2026-09-15 — CT analytics, the two loose ends

### 1. Map markers had the same fan-out as the dashboard

`/api/stats/locations` filtered biotopes with `JOIN location_biotopes` and
counted with a plain `count(Photo.id)`. Measured on prod with three biotopes
selected: **194 of 575 markers were 2–3x too high**, and the map totalled
1,504,083 photos against 808,460 in the database. Same membership-test fix as
the dashboard.

Worth noting for anyone touching these two endpoints: they read the same filter
in different shapes on purpose. The dashboard form posts one `biotopes`
parameter per selection (`getlist`), while the map JS sends one comma-separated
value (`split(',')`). A test written for the wrong shape passes without ever
applying the filter — which already caught us once.

### 2. Contributors moved out of the page request

Nothing about the query got faster; the page stopped waiting for it. It is now
`/api/stats/top-contributors`, fetched after render, and it carries the page's
filters so the panel cannot disagree with the cards beside it.

| Window | Dashboard before the whole series | now | contributors panel |
|---|---|---|---|
| 30 days | 783 ms | 398 ms | 112 ms, async |
| 1 year | 2326 ms | 1005 ms | 590 ms, async |
| all time | 2766 ms | 1170 ms | 730 ms, async |

The panel builds its DOM with `textContent`, not `innerHTML` — usernames are
user-supplied and now travel through JSON instead of Jinja's autoescaping.

`scripts/bench_ct_analytics.py` reports the panel separately and excludes it
from the dashboard total, so the number tracks what a user actually waits for.

### i18n note

`pybabel` guessed both new strings wrong — it rendered "Завантаження…" as
"Upload" (matching the upload page, not this one) and the error string as
"Failed to load data.". Fixed by hand, and the loading string was changed to
the existing "Завантаження..." so the catalogue keeps one entry instead of two
near-identical ones. Always read a fuzzy msgstr before clearing the flag.

Full suite 2058 passed, 44 skipped.

## 2026-09-15 — CT analytics, follow-up: top contributors

The most expensive counter left after step 3. The interesting part is not the
15 % it gained but the cliff it was heading for.

### What the plan was actually doing

`count(DISTINCT observation_id)` grouped by user. Postgres cannot hash-aggregate
a DISTINCT aggregate, so it sorted every joined row first:

    Sort (rows=423862) Sort Method: quicksort Memory: 25534kB
      -> GroupAggregate (rows=33)

25.5 MB of sort against a `work_mem` of 32 MB on prod — and 33 groups out of
423,862 rows. The next ~25 % of data growth pushes that sort to an external
merge on disk, at which point the query does not degrade, it falls off a cliff.

De-duplicating the (user, observation) pairs in a subquery and counting over the
result lets the planner hash both steps. Confirmed:

    HashAggregate (rows=33)
      -> HashAggregate (rows=55287)

The only sort left is a top-N heapsort over 33 rows, 25 kB.

### Also: one scan less per counter

Every query in the dashboard's `_scope()` already joins Location, so
`valid_location_id_subquery()` was re-scanning the table a second time for the
validity rule. Reading `Location.is_valid` off the joined row is the same rule
without the extra scan. The helper stays as it is for the query sites that do
not join Location.

### Measured

| Window | Contributors before | after | Dashboard total |
|---|---|---|---|
| 30 days | 110 ms | 98 ms | 757 → 484 ms |
| 1 year | 649 ms | 608 ms | 2325 → 1594 ms |
| all time | 866 ms | 725 ms | 2735 → 1876 ms |

Results verified identical to the previous implementation on all three windows,
and the six stat cards render the same numbers as before.

### Why the gain is only 15 %, and what would actually fix it

The remaining time is the join itself, not the aggregation: 619,588
identifications sequentially scanned and hashed against 648,656 photos in the
window, ~600 ms of the ~650 ms. No index changes that — every row in the window
genuinely participates. The cost is linear in the data and will keep growing.

The structural fix is to stop computing it inside the page request: either load
the contributors panel asynchronously after the page renders (the module already
does this for other analytics), or precompute it. Filed as a separate task
rather than bolted on here, because it changes how the page loads, not what it
computes.

Full suite 2049 passed, 44 skipped.

## 2026-09-15 — CT analytics, step 3 of 3: the dashboard's seven counters

### Grouping followed the measurements, not tidiness

The seven aggregates do not share one base, so "make it one query" was never the
goal. Measured on prod before touching the route:

* 1/2/6 (photos ⋈ observations ⋈ locations) merged into one pass: −47 % … −67 %
* 3/4 (the same plus identifications), merged the obvious way — two
  `count(DISTINCT)` over the join — was **60 % slower** on the wide windows.
  Two distinct sorts over the full join cost more than two separate plans. A
  subquery that de-duplicates once and counts over the result wins instead:
  −45 % … −48 %
* 5 (anti-join over observations alone) and 7 (grouped, limited) share nothing
  with the others and were left as they are

Seven statements became four. Dashboard total: 837 → 470 ms on 30 days,
2251 → 1700 ms on a year, 2748 → 1927 ms on all time.

The first merge attempt for 3/4 is worth remembering: batching is not free, and
`count(DISTINCT)` is where it stops paying.

### A counting bug, again from the biotope filter

`.join(Location.biotopes)` fans out exactly as it did in top-species, and worse
here: with three biotopes selected the photo counter read **1,504,083 against a
database holding 808,460 photos**. 314 of 914 locations carry more than one
biotope, up to six.

This is not the legitimate case where one observation belongs to several
biotopes and a per-biotope breakdown counts it in each. The dashboard has no
breakdown — `biotopes` is a filter control ("Біотоп:", a multi-select) and the
cards are totals. A filtered total that exceeds the unfiltered total is wrong
under any reading. No `group_by(Biotope)` exists anywhere in the module, so
nothing depended on the duplication.

Replaced with a membership test against `location_biotopes`, which cannot fan
out. Verified counter by counter against the old implementation: every value
identical except the photo count under a biotope filter. Only `count(Photo.id)`
moved — the others were already `COUNT(DISTINCT ...)` and therefore immune,
which is why the bug survived this long.

### Still affected, filed separately

`/api/stats/locations` (the map markers) uses the same fan-out join with a plain
`func.count(Photo.id)`, so marker counts inflate the same way.
`query_contributor_stats` and `/api/behavior/data` also join that way but count
DISTINCT, so they are correct.

### A trap in testing this

The first version of the regression test passed against the buggy code. The
dashboard reads the filter with `request.args.getlist('biotopes')`, so the page's
multi-select submits one parameter per biotope; a comma-joined value parses to
nothing and the filter is silently skipped. The test was asserting on an
unfiltered page. Fixed to use repeated parameters, then confirmed the tests fail
against the old join and pass against the fix.

Tests: `tests/test_ct_dashboard_biotope_fanout.py`. Full suite 2049 passed,
44 skipped.

### Where the time goes now

Top contributors is the single most expensive item left (650–850 ms of the
~1.9 s total) — a group-by over the whole photo ⋈ identification join with a
`count(DISTINCT observation_id)`. That is the obvious next target if the page
needs to get faster.

## 2026-09-15 — CT analytics, step 2 of 3: top-species, filter before aggregate

Nothing was changed until the rewrite had been prototyped against the live
database and proved both faster and equivalent. The prototype run is what turned
up the two correctness bugs below, which matter more than the speed.

### The change

`stats_top_species` built `ObservationConsensus` over the entire
identifications ⋈ photos table (619k × 814k rows), ranked every observation with
`ROW_NUMBER()`, and only then let the outer query filter by date, status,
location and institution. An `EligibleObservations` CTE now applies those
filters first and the consensus is computed over its output.

The date predicate also stopped being `DATE(o.series_start_time) BETWEEN ...`,
which wrapped the column in a function and made the index added in step 1
unusable. It is now a half-open range, so the end date stays inclusive of the
whole day and `idx_observations_series_start` is actually chosen — confirmed:
the plan shows a Bitmap Heap Scan on observations where it used to seq-scan.

### Measured on prod, before changing anything

| Window | Old | New | |
|---|---|---|---|
| 1 day | 700 ms | 49 ms | −93 % |
| 30 days | 721 ms | 116 ms | −84 % |
| 1 year | 804 ms | 316 ms | −61 % |
| all time | 802 ms | 351 ms | −56 % |

Also measured for a non-admin scoped to one institution (the correlated EXISTS
path), in case moving the filter earlier hurt it: −53 % to −93 % there too, so
no regression at either end.

The shape of those numbers is the point, more than their size. The old query
cost the same for one day as for six years, so every future row of
`identifications` slowed down every chart regardless of what the user asked
for. The new one costs roughly what the window contains.

### Two bugs the prototype exposed

**The biotope filter double-counted.** `JOIN location_biotopes lb ON l.id =
lb.location_id` fans out: 314 of 914 locations carry more than one biotope, up
to six. With a three-biotope filter, `COUNT(o.id)` counted an observation once
per matching biotope — Capreolus capreolus showed 7347 instead of 5810, ~26 %
too high, and the fifth bar of the chart changed species (Alces alces instead of
Meles meles). Replaced with `EXISTS`, which cannot multiply rows.

**The consensus tie-break was undefined.** When two species tie on vote count
and quantity, `ROW_NUMBER()` picked arbitrarily, so the chart could change
between runs or plans without any data changing — 11 such observations in the
2025 window alone. A third sort key (`species_id DESC`) makes it deterministic.

`DESC` is deliberate but arbitrary in one respect worth flagging: it means a
real species outranks the negative pseudo-rows ('empty', 'not identifiable'),
so an observation where two verifiers said "hare" and two said "not
identifiable" now counts as a hare instead of vanishing from the chart. Between
two real species the winner is simply the higher id, which is stable but has no
meaning. Whether a tie should count at all is a question about the data, not
about SQL, and is filed separately.

### What is still slow, and what that means as data grows

The remaining cost in the new plan is a parallel sequential scan of `photos`
when joining identifications to the eligible observations (~32 ms of ~116 ms on
the 30-day window). `idx_photos_observation_id` exists, but the planner prefers
a hash join at this table size. As `photos` grows relative to a typical window,
a nested loop over that index becomes the better plan and the planner should
switch on its own. Worth re-measuring rather than forcing now.

Tests: `tests/test_ct_top_species_query_shape.py` asserts the three load-bearing
properties against the SQL the endpoint actually emits, since none of them are
visible in the response body. Full suite 2046 passed, 44 skipped.

`scripts/bench_ct_analytics.py` now times both the old and the new statement in
one run, so the comparison stays reproducible and old logs stay readable.

## 2026-09-15 — CT analytics, step 1 of 3: the missing indexes

Acting on an external review of the camera-trap analytics queries. Every claim
was re-checked against the live ct_db before anything was changed; three of the
eleven did not survive that check (recorded in the Notion tasks, not here).

### Baseline

`scripts/bench_ct_analytics.py` (new) times the seven dashboard aggregates plus
the top-species chart over three date windows, median of three runs. It exists
so that each optimisation step is judged on the same measurement instead of on
a plan reading. Baseline and result are in `logs/20260915-ct-analytics-*.txt`.

Prod sizes: photos 814,572 rows / 480 MB, observations 129,028 / 16 MB,
identifications 619,516 / 112 MB, locations 914 / 416 kB. Whole DB 893 MB.

### What was missing

Verified through `pg_indexes`, not through the models:

* `photos.captured_at` — only the composite `(upload_batch_id, captured_at, id)`
  existed, which cannot serve a bare date-window filter;
* `observations.series_start_time` — nothing;
* `observations.location_id` — nothing (Postgres creates no index for a foreign
  key, so "FK only" was never true);
* `identifications.species_id` — nothing.

Built on prod with `CREATE INDEX CONCURRENTLY`, sub-second each, 22 MB total.
Declared in `models.py` `__table_args__` and added to
`scripts/init_query_indexes.py` so fresh installs get them too (ct_db is not
under Alembic).

### Result: the plans improved, the wall clock barely did

`EXPLAIN` on the 30-day photo count changed from `Parallel Seq Scan on photos`
(265,764 rows discarded per worker) to `Bitmap Index Scan on
idx_photos_captured_at`, and that node went from ~30 ms to ~10 ms.

End to end, though:

| Window | Dashboard before | after | top-species before | after |
|---|---|---|---|---|
| 30 days | 943 ms | 828 ms | 663 ms | 658 ms |
| 1 year | 2331 ms | 2294 ms | 775 ms | 720 ms |
| all time | 2853 ms | 2845 ms | 799 ms | 846 ms |

About 12 % on the narrow window and nothing on the wide ones. The reason is
visible in the same plan: with the photo scan gone, the remaining cost is the
hash join against a full scan of `observations` plus the per-query round trip,
and the entire database fits in RAM, so a sequential scan of 480 MB was never
as expensive as its row counts suggest. Measurements were taken through an SSH
tunnel from Windows, which inflates every number by a constant.

So this step is insurance against growth rather than a speed-up: the plans are
now correct in shape, and they stay correct as the tables grow past cache.
The real wins have to come from steps 2 and 3 (fewer round trips, and not
aggregating the whole identifications table before filtering it).

### Deliberately not done

No index on `observations.status`. The analytics filter is
`status IN ('completed','archived')`, which is 39,705 of 129,028 rows — at 31 %
selectivity the planner will keep choosing a sequential scan, and the existing
partial index (predicate `status IN ('pending','completed')`) is unusable for
these queries anyway. Adding either variant would cost write throughput and buy
nothing measurable.

No index on `locations.is_valid` (914 rows, 416 kB, 0.1–0.2 ms per scan) and no
change to the correlated `EXISTS` in `get_institution_filter()`, which
correlates over those same 914 location rows and not, as the review supposed,
row by row over photos.

## 2026-09-15 — Second storage gate, xeno-canto cross-check, PAM test fixture

Three small items from the September–December backlog, plus a pre-existing test
failure found on the way.

### 1. Second storage gate: no full-size originals below 20 GB free

**Problem.** The only storage guard was `MIN_UPLOAD_FREE_MB = 500`, which
refuses to *start* a batch. That is a cliff: intake works normally until half a
gigabyte is left, then stops dead. The 2026-07-08 disk-full incident is what
that looks like in practice.

**Change.** `MIN_ORIGINALS_FREE_GB = 20` in `app/camera_traps/routes.py`. While
free space is under it, uploads keep running but only the thumbnail is stored;
full-size originals are refused. Originals are what fills the volume (a raw
frame is roughly 100x a thumbnail), so dropping them buys weeks of intake
instead of stopping data collection.

**Where it is enforced.** Server-side in `process_single_upload`, per photo,
because the disk can fill mid-batch — the client's `save_original=true` is
downgraded to `false` there. The upload page additionally disables the
"keep originals" checkbox and says why, so the browser compresses before
sending instead of pushing full frames the server will not keep. Same
degradation rule as the existing gate: if free space cannot be measured, allow,
never false-block.

**Log noise.** One warning per batch, not per photo (`_originals_blocked_batches`,
bounded, per worker), so a 10k-photo upload writes one line.

Threshold was set at 20 GB on the user's call (proposed 50).

Tests: `tests/test_ct_upload_originals_gate.py` (9) — thresholds including the
inclusive boundary and the unmeasurable-disk case, the server-side downgrade,
and the page-side hint.

### 2. xeno-canto link on the PAM verify page

A verifier judging a BirdNET segment often needs a reference recording. That
meant leaving the queue and searching by hand. The page now carries a link
filtered to the current segment's species.

`api_get_next_segment` gained a `scientific_name` field. It is sent separately
rather than parsed out of `species_display_name`, which is
`"Common name (Scientific name)"` and not safely parseable. The link is hidden
when a segment carries no scientific name, so it can never open an empty search.

Tests: `tests/test_pam_verify_xenocanto_link.py` (4).

### 3. Pre-existing failure: `mock_pam_conn` patched only half the call sites

`tests/test_pam_cooccurrence.py` had 4 failures, present before this session's
changes (verified by stashing them). The `mock_pam_conn` fixture patched
`app.pam.utils.get_pam_db_connection` only, but route handlers import the helper
into their own namespace. They therefore talked to the real database, failed and
redirected, and the tests saw a 302 instead of the page. Fixed by also patching
`app.pam.routes.get_pam_db_connection`.

Full suite after: 2040 passed, 44 skipped.

### Note on repository boundaries

Items 1 and 2 land inside the public submodules `shared-ct` and `shared-pam`,
which `myproject` also consumes. Neither is pushed from here.

## 2026-08-20 — Opt-out for the weekly identification reminder

### Request
`flask send-id-reminders` (cron, Mondays 09:00) mails every `ct_verifier` with an
email address and 10+ pending series. There was no way to stop receiving it short
of an admin deleting the address. Wanted: a checkbox in the personal profile,
on by default, editable by the account owner and by an admin only; the mail
itself should explain where the checkbox is; and the design should anticipate a
future PAM notification that does not exist yet.

### Mechanism as found
`app/commands.py` → `flask send-id-reminders` → `app.camera_traps.notifications.
send_identification_reminders()`. It walks the `ct_verifier` role, counts pending
series per user with the same logic as `/api/identification-stats`, and sends to
anyone at 10 or more. No preference storage of any kind; cron is on the server
(`0 9 * * 1`, logged to `/var/log/biomon_reminders.log`), not in this repo.

### Design
**A registry, not a bare column check.** `app/utils/notification_prefs.py` holds
`NOTIFICATION_PREFS` — key, `User` column, label, hint — and the profile page,
the admin user form and both POST handlers iterate it. Adding the PAM digest is
then a migration plus one tuple, with no template or route edits. The module
docstring spells out the three steps.

**Only CT is listed.** A checkbox that unsubscribes from something nobody sends
is worse than no checkbox, so the PAM entry is a comment, not a disabled row.
The column for it lands with the digest.

**Opt-OUT, not opt-in.** `notify_ct_pending` is `default=True` /
`server_default=true` (migration `e5c31b8a7d94`), so the migration cannot
silently unsubscribe the existing verifiers.

**Absence means off.** An unchecked HTML checkbox sends nothing, so
`apply_form()` reads absence as False. That is only safe where the whole section
is rendered — hence the manager case below.

### Permissions
The owner edits their own on `/uk/profile`. `/uk/admin/users/edit/<id>` is open
to admin **and** manager, but the request was admin-only, so the block is gated
on `current_user.has_role('admin')` in both the route and the template. A
manager's POST carries no `notify_*` fields, and had the route applied the form
unconditionally that absence would have unsubscribed the user on every unrelated
edit — so the route skips `apply_form()` entirely for them. There is a test for
exactly that.

### The email
No one-click unsubscribe link: that needs a signed token and a public route, and
the letter goes to a handful of verifiers. Instead the body now spells out the
three clicks (log in → Мій профіль → «Сповіщення» → зняти галочку → зберегти),
links `/uk/profile`, and says the opt-out does not touch access or rights. The
letter stays Ukrainian-only, as it already was — localising it by `user.locale`
is a separate job and was not part of this request.

Opted-out users are filtered out *before* the pending-series count, so an
unsubscribe holds no matter how large the backlog is; the count is the expensive
part anyway.

### shared-ct coupling
`notifications.py` lives in the shared-ct submodule, which other host apps may
use. The import of the registry is soft — `try/except ImportError` with a
`getattr(user, 'notify_<key>', True)` fallback — so a host without the registry
keeps working and treats "no preference" as subscribed.

### Verification
`tests/test_notification_prefs.py` (11 tests): default is on; the registry keys
map to real columns; the profile round-trips both directions; an unrelated
username change does not unsubscribe; admin sees and can clear the box; manager
sees nothing and their POST is a no-op; the sender skips opted-out users without
even counting their series; a subscribed user still gets the mail; the body names
the profile URL, the section and the checkbox. Full suite: 1538 passed, 36
skipped. Migration applied to a copy of `app.db` — column lands as
`BOOLEAN DEFAULT 1 NOT NULL`.

### Migration applied to production ahead of the code (2026-08-20)
`DATABASE_URL` in `.env` reaches the production Postgres through the SSH tunnel
on `localhost:5433` — worth knowing before running anything from a workstation.
Production was at `d41a7c9e5b02`, exactly this migration's `down_revision`, so
`flask db upgrade` ran a single step. Offline preview (`--sql`) confirmed one
statement, `ALTER TABLE "user" ADD COLUMN notify_ct_pending BOOLEAN DEFAULT true
NOT NULL` — additive, no data rewrite, and the deployed code never references the
column, so the schema stayed compatible with the running build. After: 67 users,
all 67 subscribed, none opted out. Log in `logs/db_upgrade_notification_prefs_20260820.log`.

Generating that preview exposed a defect in the migration: the
already-applied guard called `sa.inspect(op.get_bind())`, which has no live
connection in offline mode and raised `NoInspectionAvailable`. Guarded with
`context.is_offline_mode()` — offline runs now just emit the ADD COLUMN.

Nine new UI strings extracted and translated into English; `pybabel update`
fuzzy-matched three of them onto unrelated entries ("Сповіщення" → "Message",
"Зберегти налаштування сповіщень" → "Role settings"), which were corrected by
hand. `.mo` files recompiled — `update.sh` does not run `pybabel compile`, so
they must be committed.

## 2026-08-20 — AI prediction badge on /camera-traps/identify

### Request
Three tweaks to the AI badge above the species list: drop the robot pictogram,
show the species in the interface language instead of the raw model label
(`bear`) and with no Latin name, and put confidence and individual count on one
line separated by a semicolon.

### Changes
- `ai_runner.get_observation_ai_prediction()` now takes `lang_code` and, when the
  prediction is mapped to a `species` row, returns `common_name_ua` /
  `common_name_en` (by locale) as `species_label`. Scientific name is used only
  as a last resort if both common names are empty; the raw model label stays the
  fallback for predictions with no `prediction_species_id`. Deliberately unlike
  `get_species_with_ai_predictions()`, which appends `(Scientific name)` — the
  badge was asked to carry no Latin.
- Both callers in `routes.py` (`/identify` page load and the next-observation
  JSON) pass `lang_code=g.lang_code`.
- `identification.html`: removed the `.ai-pred-icon` span; the badge text is now
  two block spans — `.ai-pred-species` ("AI пропонує: <name>") and
  `.ai-pred-meta` ("впевненість: 99%; особин: 1"). Still built with jQuery
  `.text()`, so the species name cannot inject markup.
- `camera_traps.css`: dropped the now-unused `.ai-pred-icon` rule, added the
  block display for the two spans, `flex: 1 1 auto` on `.ai-pred-text` so it
  fills the badge now that nothing sits beside it.

No new translatable strings — "AI пропонує" / "впевненість" / "особин" already
exist in the uk and en catalogues, so no `.po` regeneration was needed.

## 2026-08-19 — Ecoregion editable in the institutions admin

### Request
`/uk/admin/institutions` could rename and add institutions but not assign them a
natural region, so a newly added one (Рівненський ПЗ) had `ecoregion_uk = NULL`
while the camera-trap and PAM "Institution / Ecoregion" filters read exactly that
column. Wanted: a dropdown with the ability to add a value that is not in the list.

### Data fix
Set `ecoregion_uk = 'Полісся'`, `ecoregion_en = 'Polissia'` for `code = 'RVSNR'`
(id 29) directly in production. Still without a region afterwards: id 28
"Північні торфовища проект" — left alone, it was not part of the request and its
region is a judgement call.

### What the table actually holds
`institutions` has exactly six columns — id, name_uk, name_en, code,
ecoregion_uk, ecoregion_en — matching the model. So the ecoregion pair was the
only thing missing from the form; nothing else hangs off an institution (the
user link lives in `user_institutions`, with `can_export`, edited on the user
form).

### Design
There is no ecoregions table, so **the vocabulary is the set of values already in
use**: `InstitutionService.get_ecoregions()` returns the distinct (uk, en) pairs,
the `<select>` offers them plus "+ Додати новий регіон…", and a new value becomes
part of the vocabulary simply by being saved once.

The pair is kept together on purpose: picking "Полісся" also stores "Polissia",
resolved from the DB rather than retyped. Two independent free-text fields would
let the uk and en names drift apart, and the CT/PAM filters group by
`ecoregion_uk` while displaying `ecoregion_en` — a mismatch would show up as
duplicate or unlabelled groups. The free-text pair is only reachable through the
"new region" option, and `resolve_ecoregion()` rejects both an empty Ukrainian
name and a selected value that is not a known region (crafted POST).

### Files
* `app/admin/services.py` — `ECOREGION_NEW`, `get_ecoregions()`,
  `resolve_ecoregion()`; `create()` / `update()` take the ecoregion pair.
* `app/admin/forms.py` — optional `ecoregion_uk` / `ecoregion_en` (length only);
  the `<select>` stays out of WTForms because its options come from the DB, same
  pattern as the institution/role checkbox lists.
* `app/admin/routes.py` — resolves the choice, re-renders with the error instead
  of saving when it is invalid.
* `admin_institution_form.html` — dropdown + a collapsed free-text block toggled
  by a five-line inline script.
* `admin_institutions_list.html` — new column; institutions without a region are
  flagged in red so this cannot silently happen again.

### Tests
`tests/test_admin_institution_ecoregion.py` — 15 cases: the vocabulary (including
the same region entered once with and once without an English name), all four
resolve paths, the rejected ones, preselection on the edit page, saving an
existing / brand-new region, clearing it, "nothing is saved on a rejected submit",
and that renaming an institution keeps its region.

Full suite: 1527 passed, 36 skipped. No migration needed — the columns already
existed.

One pre-existing flake surfaced during this run:
`test_registration.py::test_registering_while_logged_in_redirects_to_profile`
failed once in a full-suite run and passed everywhere in isolation. Cause is the
Flask-Login identity cache on `g`: an earlier test that leaves an app context
pushed lets an AnonymousUser cached by an anonymous request survive into the next
test, so the authenticated GET saw an anonymous user. Fixed by dropping the cache
in that test, like the others that switch identity.

## 2026-08-19 — Incident: 500 after deploying self-service registration

### Symptom
Every page returned "Internal Server Error" right after `update_all.sh`.

### Cause
The production main database had **never been under Alembic**: no
`alembic_version` table at all — the schema had been built with `create_all()`
plus ad-hoc changes. So:

* `update.sh` never ran `flask db upgrade` (only the SDM migrations), and
* even if it had, the upgrade would have tried to replay the whole chain from the
  root revision and failed on already-existing tables.

The deployed code therefore expected `user.is_active` / `email_confirmed_at` /
`self_registered` / `locale` and `verification_requests`, none of which existed →
every request that loaded a user raised.

### Fix applied on the server
```bash
venv/bin/flask db stamp b7d2e1a9c4f0   # declare the existing schema as the previous head
venv/bin/flask db upgrade              # applies only d41a7c9e5b02
```
No gunicorn restart was needed: the code was already the new one, and the columns
appeared underneath it. Verified afterwards: the four columns and the new table
exist, `uq_user_email` is in place, 49 users are active, and `/uk/`, `/uk/pam`,
`/uk/camera-traps/`, `/uk/login`, `/uk/register` (uk + en),
`/uk/resend-confirmation`, `/robots.txt`, `/sitemap.xml` all return 200.

Also smoke-tested the registration POST against production with a valid CSRF
token but no captcha response: it re-renders the form with the captcha error and
creates nothing (`user WHERE username LIKE 'smoketest%'` → 0,
`verification_requests` → 0). reCAPTCHA renders with a real site key.

### Note on the stamp
`flask db stamp b7d2e1a9c4f0` also marks revision `1e9c5f810461` (the chain root:
`issue` / `tag` / `journal_article*` tables) as applied. Those tables do not exist
in production and have no models in this codebase any more — legacy from an
earlier project. Stamping is the intended behaviour here: we do not want them
created. Production tables are exactly: contact_submissions, institutions, role,
site_text_content, user, user_institutions, user_roles, verification_requests.

### Prevention
`update.sh` now runs `venv/bin/flask db upgrade` (step 4) **before** the restart,
without a `|| echo` fallback: with `set -e` a failed migration aborts the deploy
instead of restarting gunicorn against a mismatched schema.

## 2026-08-19 — Self-service registration for verifiers

### Request
Let people register themselves at biomon.app instead of being created by hand:
confirm the address by email (anti-bot), tick what they want to verify (photos /
sounds / both). Registration automatic; verification rights approved by an admin
(managers later). Approval must apply to public locations immediately; other
territories stay a manual grant.

### Design — two independent gates
* **Can this account log in?** `user.is_active`, flipped by the emailed
  confirmation link. `is_active` deliberately overrides `UserMixin.is_active`, so
  Flask-Login refuses the login itself, and `load_user()` now drops the session of
  an account disabled mid-session (Flask-Login only checks at login time).
* **What may it do?** One `verification_requests` row per (user, module), decided
  by an admin. A table rather than flags on the user: "photos + sounds" is two
  independently decidable requests, and each decision keeps who/when/why.

Approval adds `ct_verifier` / `pam_verifier` and **no institution** — which is
what makes the existing access model resolve to public locations only. That
turned out to be the load-bearing part; see the security section below.

### Files
* `app/models/__init__.py` — `User.is_active` / `email_confirmed_at` /
  `self_registered` / `locale`, `VerificationRequest`, guarded `load_user`.
* `migrations/versions/d41a7c9e5b02_add_self_registration.py` — new columns,
  UNIQUE index on `user.email`, the new table.
* `app/utils/registration.py` — account creation, confirmation, purge of stale
  signups, `get_or_create_role`.
* `app/utils/tokens.py` — signed, salted, expiring confirmation tokens (no token
  is stored in the DB; the payload is the address, so a token cannot be replayed
  after an email change).
* `app/utils/emails.py` — confirmation / decision / admin-notification mail, in
  the user's `locale`, delivered in a background thread (Flask-Mail 0.10 has no
  SMTP timeout — sending inline could hold a gunicorn worker).
* `app/utils/forms.py` — `RegistrationForm` (honeypot + reCAPTCHA + consent +
  "at least one module"), `ResendConfirmationForm`; password rules deduplicated
  into `_PASSWORD_VALIDATORS`.
* `app/routes/main.py` — `/register`, `/confirm/<token>`, `/resend-confirmation`,
  login gate, profile context.
* `app/admin/{routes,services}.py` — `VerificationRequestService` + the queue and
  decide endpoints (admin-only; the manager step is documented in
  `can_decide()`).
* Templates: `register.html`, `resend_confirmation.html`,
  `admin/admin_verification_requests.html`; login/nav/profile/admin-home updates.
* `app/commands.py` — `flask purge-unconfirmed [--days N] [--dry-run]`.
* `app/seo.py` — `/register` is indexable on purpose (it is a public call for
  volunteers, and QR posters will point at it); `/*/confirm/` and
  `/*/resend-confirmation` are disallowed.

### Security consequences (the real work)
Opening registration changes what `@login_required` means: it used to imply a
hand-created account and now means "anybody who confirmed an address". Audit of
every login-only endpoint found four real holes, fixed in the submodules:

* `shared-ct` `get_location_details` — returned name/coordinates/description for
  ANY location id. Now enforces visibility (404, not 403, so restricted locations
  stay undiscoverable). New shared helper `utils.can_access_location`.
* `shared-ct` `submit_identification` — accepted a client-supplied
  `observation_id` with no scope check: a verifier could write identifications
  for series they may not even view. Now guarded by `_can_access_observation`,
  which also replaced an inline copy of the same rule in the queue endpoint.
* `shared-ct` `api/next-observation-for-identification` — login-only; now
  `role_required('ct_verifier')`.
* `shared-ct` `api/stats/daily-activity/download` — with `scope_type=global` and
  no institutions it aggregated over EVERY location. Now public locations only
  for such accounts (users with institutions keep their previous numbers).
* `shared-pam` `api/verification/segments` — login-only and completely unscoped:
  it listed every segment's filename, location name and date. Now
  `role_required('pam_verifier')` plus the access baseline applied to all four
  queries in the endpoint (rows, total, per-status counts, average confidence),
  so the counters cannot advertise segments the user cannot open.
* `shared-pam` `api/verification/stats`, `api/top-verifiers`,
  `api/get-taxonomic-filters` — gated to `pam_verifier`.

**Deliberate semantic change:** `_segment_access_sql` used to return `FALSE` for
a user with no institutions. It now returns the public-locations branch
(`locations.visibility_level = 0`), OR-ed with the institution branch when there
are institutions. Without this an approved self-registered verifier would see an
empty queue — the public pool is exactly what their approval grants. This
supersedes the "fail closed to nothing" rule pinned in
`tests/test_pam_verification_unknown.py`, whose test and docstring were updated
rather than deleted. Checked against production pam_db (read-only): 20 903 of
29 724 segments are pending on public locations, so a new verifier has work; 1 256
segments remain outside the public pool.

### Migration notes
* The chain up to `b7d2e1a9c4f0` creates `user` WITHOUT `email` / `phone` /
  `created_at` / `created_by_id` — production acquired them outside Alembic, so
  `flask db upgrade` from scratch produced a schema that did not match the model.
  This migration backfills the two columns it needs (`email`, `created_at`) when
  absent; the rest of that historical gap is still open.
* `user.email` becomes UNIQUE. The upgrade aborts with the offending addresses
  listed if duplicates exist, rather than mangling data. Production checked
  (read-only): 47 users, 24 with an address, no duplicates — it will apply cleanly.
* Verified upgrade → downgrade → upgrade on a throwaway SQLite DB, including that
  the unique index rejects a duplicate and still allows several NULLs.

### Tests
* `tests/test_registration.py` — 46 cases: the flow end to end, both gates,
  idempotent confirmation, tampered / expired / wrong-salt tokens, confirmation
  for a deleted account, honeypot, per-IP rate limit, duplicate username/email
  (case-insensitive), enumeration-safe resend, admin approve/reject/re-decide,
  role gates on the queue, profile status, purge, `get_or_create_role`.
* `tests/test_public_scope_access.py` — 17 cases pinning "no institutions ⇒
  public only" for `can_access_location`, location details, identification
  writes, the daily-activity CSV, and the PAM access baseline + segment listing.
* `tests/conftest.py` — the CT in-memory fixture now creates `location_biotopes`
  (missing table made location-detail tests fail for the wrong reason).
* `tests/test_ct_identification_comment.py` — now builds its photo on a PUBLIC
  location: `Location.visibility_level` defaults to 1, so those four tests were
  relying on the missing scope check.
* Full suite: **1512 passed, 36 skipped** (63 new cases on top of the 1449 baseline).

### Not done / next steps
* Managers cannot decide requests yet (`assignable_by` is ready; the open
  question is what "their" applicant means when no institution is attached).
* A privacy-policy page and account deletion on request — we now collect personal
  data from the general public.
* SPF/DKIM/DMARC for biomon.app should be verified before announcing the feature,
  or confirmation mail will land in spam.
* Deploy needs `bash ~/update_all.sh` (interactive sudo) plus `flask db upgrade`
  and a cron entry for `flask purge-unconfirmed`.

## 2026-08-19 — PAM top-5 species on the profile page

### Request
`/en/profile` showed a top-species list for camera traps only. The PAM block
listed verifications / confirmations / unique species but no top species.

### Change
- `app/pam/utils.py::get_user_pam_stats` (submodule `shared-pam`) now takes
  `lang='uk'` and returns `top_species` — top-5 `[{name, count}]`. Species names
  come from `species.common_name_uk` / `common_name_en` with a
  `scientific_name` fallback. NOTE the column naming differs from ct_db, which
  uses `common_name_ua`.
- Counting rule: only CONFIRMED verifications (`verification_result = 1`), i.e.
  "species this person confirmed". A rejection is not a statement of interest in
  a taxon, unlike a camera-trap identification, where every row is positive —
  hence the two blocks carry different labels in the UI.
- `app/routes/main.py` passes `lang=lang_code` (the function previously had no
  language parameter at all, so PAM names could not be localised).
- `app/templates/profile.html` renders the PAM top-species list with the same
  markup as the CT one; new string "Топ види (за підтвердженими сегментами)" →
  "Top species (by confirmed segments)". pybabel rejected a fuzzy match to the
  CT string ("by series") — corrected manually before compiling.

The signature stays backward compatible (`lang` defaults to `uk`, existing keys
untouched) because `shared-pam` is also checked out by `myproject`.

### Tests
`tests/test_profile.py` — two new cases: both modules render their top-species
list, and `/en/profile` passes `lang='en'` into the PAM stats call. File: 10
passed. Full suite: 1449 passed, 36 skipped.

Read-only smoke test against the real pam_db confirmed both languages return
sensible data (e.g. Деркач / Corn Crake).

## 2026-08-14 — CT gallery opens on "all species" and loads immediately

### Symptom
`/uk/camera-traps/gallery` opened empty: the species select had no value,
the "Show photos" button was disabled, and the user had to pick a species
(or the "-- Всі види --" entry) and click before any photo appeared.

### Fix
- `app/camera_traps/templates/gallery.html` — the "all species" option
  (`id == 0`) is now rendered with `selected`, and the page calls
  `loadGalleryPhotos(speciesSelect.val())` once on init instead of waiting
  for a click. The button state is synced at init so it stays enabled.
- No backend change: `get_gallery_photos` already treats `species_id == 0`
  as "all species" (`routes.py`), and `gallery()` already puts that entry
  first in `available_species`.

Clearing the select (select2 `allowClear`) still disables the button, so the
manual path is unchanged.

### Tests
`tests/test_ct_pages_access.py::TestGalleryAccess` gained two cases: the
`value="0" selected` option is present in the rendered HTML, and the auto-load
call is emitted. Full file: 59 passed.

Committed in submodule `shared-ct` as `d3b8515`.

## 2026-08-14 — PAM export authorisation aligned with the rest of the system

### Symptom
User `vasylyna` (roles `analyst, ct_verifier, pam_verifier`, `can_export=true`
on 6 institutions) could not see the data-export card on `/uk/pam`, while the
same account exports camera-traps data fine.

### Root cause
PAM was the only module gating export on the `manager` role:
- `pam_home` computed `can_export = has_role('manager', 'roztochya_user')`.
  `has_role` expands the hierarchy downward only, so `analyst` never reaches
  `manager` → card hidden.
- `roztochya_user` does not exist in the `role` table at all → dead branch, so
  the gate was effectively manager-only (6 users) + admin.
- `pam_data_export` and `api_data_preview` carried `@role_required('manager')`.

This contradicted `EXPORT_ROLES = {analyst, manager, admin}`
(`app/admin/services.py:13`) — the set the admin panel uses to decide who may
be given `can_export` — and `ct_data_export`, which uses
`@role_required('analyst')` + `current_user.export_institutions`.

Two further defects found while tracing it:
- **`api_data_download` had no decorators at all** — no `@login_required`, no
  `@role_required`. Any authenticated user of any role could pull the CSV for
  their institutions by hitting the URL directly; anonymous callers got
  public-visibility rows (`get_occurrence_data` falls back to
  `visibility_level = 0`). This is why vasylyna could technically already
  download PAM data — the UI just offered no path to it.
- Export scoping used `current_user.institutions` (plain membership, 28 rows for
  vasylyna) and ignored the `can_export` flag entirely.

### Change (submodule `shared-pam`)
- New `has_pam_export_access()` helper in `routes.py`: `analyst` privilege level
  AND at least one `can_export` institution; admin unrestricted. Single source
  of truth for the three endpoints and the hub card.
- `pam_home`: `can_export=has_pam_export_access()`; dead `roztochya_user` gone.
- `pam_data_export`: `@role_required('analyst')` + access guard (flash+redirect),
  institution dropdown now built from `export_institutions`, not `institutions`.
- `api_data_preview`: `@role_required('analyst')` + guard → 403.
- `api_data_download`: `@login_required` + `@role_required('analyst')` + guard.
- `utils.get_occurrence_data`: access baseline switched from `institutions` to
  `export_institutions`; non-admin with an empty export scope now returns
  `{'data': [], 'total_count': 0}` instead of silently falling back to public
  locations.

### Decision
Per-institution `can_export` is authoritative for **everyone** except admin,
managers included. A manager who is a member of an institution without the flag
no longer sees or exports its data — deliberate, confirmed with the user; it
narrows what the 6 existing managers see.

### Tests
`tests/test_pam_data_export.py`: 34 → 51. Seed gained an analyst with
`can_export` on one of two institutions (the vasylyna case), an analyst with the
role but no flag, a `pam_verifier`, and a manager membership with
`can_export=False`. New coverage: hub card visibility per role, page/preview/
download authorisation (incl. anonymous and viewer on `data-download` — the
regression for the missing decorators), and `get_occurrence_data` baseline
using export institutions and short-circuiting on an empty scope.

Full suite: 1402 passed, 3 failed, 36 skipped. The 3 failures are in
`tests/test_pam_verification_priority.py` (`next verification segment: tuple
index out of range`, HTTP 500) and **pre-exist this change** — verified by
stashing the submodule edits and re-running. Not touched here.

### Next step
Deploy: commit `shared-pam` → bump the pointer in `biomon` → `git pull` +
reload gunicorn on prod. No migration, no data change. Separately: the
`test_pam_verification_priority` 500 needs its own fix.

## 2026-07-24 — Автопризначення біотопів у PAM (порт із CT)

Порт CT-фічі автопризначення біотопів у модуль PAM (сабмодуль `shared-pam`,
окрема `pam_db`). PAM структурно дзеркалить CT (locations lat/lon + geom,
biotopes, location_biotopes M2M), тож логіка перенесена майже 1:1.

- **`app/pam/biotope_autoassign.py`** — самодостатній порт (через `get_pam_engine`,
  колонки `location_id/lat/lon`; свій GEE-init на `GEE_SERVICE_ACCOUNT_KEY`;
  `frequencyHistogram` над `Point.buffer`; аддитивний `ON CONFLICT`;
  `start_async_assign` threading). tz-aware статус, stuck-cutoff рахується в SQL.
- **Адмін-хаб**: новий `GET /<lang>/pam/admin` + `pam_admin.html` (лише біотопна
  секція; старі адмін-дії PAM не чіпав — на потім). Посилання-картка додана в
  «Управління» на `pam_home.html` (admin-only). Роути: `POST .../auto-assign`
  (202/409/503), `GET .../status`. Повідомлення роуту — хардкод-українська
  (стиль PAM), рядки шаблону — через `_()` (домен pam).
- **Таблиці в pam_db**: `biotope_landcover_map` + generic `pam_calculation_log`
  (для статусу/polling). Створюються `ensure_schema()` ідемпотентно —
  **без committed init-скрипта** (на прохання користувача); DDL у докстрінгу модуля.
- **Сід (одноразово, напряму в pam_db)**: PAM має 16 біотопів, тож додано лише
  загальний **«Ліс»** (id 17); решта класів змаплено на наявні (20→Кущі, 30→Лука,
  40→C/г поля, 50→Населені пункти, 60→Скелі та урвища, 80→Озера та водосховища,
  90→Очерети). Мапінг керується лише в БД.
- **Верифікація**: 14 тестів (топ-N, gating, 503, admin-only) — pass; повний набір
  — pass. Наскрізь на pam_db: `gee_landcover_available()=True`, гістограми Розточчя
  логічні (ліс/стави), write-path `unnest`+`ON CONFLICT` (rollback-тест, 2 нові
  звʼязки). Масовий прогін по 42 точках без біотопів — НЕ запускав (кнопкою).



## 2026-07-15 — Автопризначення біотопів з лендковеру (Beta)

### Задача
894 з 926 локацій CT не мали біотопів (заповнюються вручну, треба знати, що на
точці). Через це ламались біотопні фільтри дашбордів. Потрібна кнопка в адмінці,
що автоматично призначає біотопи за аналізом лендковеру навколо точки.

### Рішення
- **Джерело:** ESA WorldCover v200 2021 (10 м) через GEE — той самий датасет, що
  й у модулі SDM, але SDM рахує частку класу; тут потрібна гістограма → дописав
  `frequencyHistogram` над `Point.buffer(radius)`.
- **Портативність:** модуль `biotope_autoassign.py` самодостатній (НЕ імпортує
  `app.sdm`, бо `camera_traps` — публічний сабмодуль shared-ct, що крутиться і в
  myproject). Ледачий `import ee`, свій singleton-init, читає той самий
  `GEE_SERVICE_ACCOUNT_KEY`.
- **Мапінг клас→біотоп:** окрема таблиця `biotope_landcover_map` (обрано замість
  колонки/хардкоду — редаговане, реюзабельне) + міні-редактор у адмінці.
- **Аддитивність:** `ON CONFLICT DO NOTHING` на `location_biotopes` — наявні
  біотопи не стираються.
- **Топ-N по біотопах, не класах:** unmapped-класи (забудова/рілля) пропускаються
  → стійкість до шуму. Логіка винесена в чисту `select_biotopes_from_histogram`.
- **Фон:** `threading.Thread` + статус у `calculation_log`
  (`source_name='biotope_autoassign'`) — копія патерну аналітики; точка заміни на Celery.
- **Graceful degradation (3 рівні):** нема пакета `ee` / нема ключа →
  `gee_landcover_available()` false → секція вимкнена, роут 503; помилка прогону →
  статус `failed`. Сайт не падає.

### Дефолти (засіяно на ct_db)
По `name_ua`, консервативно: 10 (Tree)→Мішаний ліс, 30 (Grass)→Лука,
80 (Water)→Стави, 90 (Wetland)→Торфовище. WorldCover не розрізняє
хвойний/листяний/мішаний ліс → клас 10 узагальнено в «Мішаний ліс». «Берег річки»
та підтипи лісу лишені на ручне уточнення в UI.

### Верифікація
- 14 нових unit/route-тестів (топ-N, dedupe, шумостійкість, gating, 503, 400) — pass.
- Повний набір тестів — pass (exit 0).
- Наскрізь на реальній ct_db: `gee_landcover_available()=True`; гістограми
  коректні (Карпатський НПП → Tree cover домінує); топ-N loc 1082 → [Мішаний ліс,
  Лука]; `unnest`+`ON CONFLICT` insert rowcount=2 (перевірено в транзакції з rollback).
- Таблиця створена + 4 дефолти засіяно (`scripts/init_biotope_autoassign.py`).

### Доповнення (2026-07-15, того ж дня)
За запитом додав до `ct_db.biotopes` загальні категорії під класи WorldCover,
яких бракувало (ids 8–14): Ліс, Чагарники, Рілля, Забудова, Оголений ґрунт,
Водойми, Водно-болотне угіддя. Мапінг переведено на загальні (10→Ліс, 20→Чагарники,
30→Лука, 40→Рілля, 50→Забудова, 60→Оголений ґрунт, 80→Водойми, 90→Водно-болотне).
Специфічні (підтипи лісу, Стави, Торфовище, Берег річки) лишились для ручного
тегування. Код синхронізовано: `DEFAULT_LANDCOVER_BIOTOPES` + оновлений
`DEFAULT_SEED_BY_NAME_UA` у `biotope_autoassign.py`; init-скрипт тепер створює ці
біотопи (ідемпотентно, ON CONFLICT (name_ua)) перед сідом мапінгу. +2 тести (16 разом).

### Доповнення 2 (2026-07-15) — прибрано редактор мапінгу з UI
За запитом: відповідність клас→біотоп задається лише в БД (`biotope_landcover_map`),
не в адмінці. Прибрано сітку-редактор із `admin.html`, її JS, роут
`POST /admin/biotopes/mapping` і збір `biotope_list`/`biotope_landcover_rows` у
`admin_panel`. В адмінці лишились кнопка + поля радіус/top_n + polling. Тест на
видалений роут прибрано (15 тестів). `set_biotope_mapping`/`get_biotope_mapping`
лишились у модулі як програмні хелпери для керування мапінгом з БД/шелу.

### Стан / наступний крок
- Код готовий, задокументований у CLAUDE.md. Масовий прогін по 894 локаціях **не
  запускався** — це робить адмін кнопкою (можливо, після уточнення мапінгу
  лісів/берега в UI).
- Деплой: коміт shared-ct → оновити посилання в biomon і myproject → на проді
  запустити `init_biotope_autoassign` (створить таблицю + засіє).
- Далі (опційно): Celery замість threading; уточнити відповідності лісів вручну.


## 2026-08-17 — SEO: crawl control for CT/PAM/SDM + canonical host

*(Note: this WORKLOG is historically in Ukrainian; per the current global
convention new entries are written in English.)*

### Context
Google Search Console coverage export for biomon.app (2026-08-17) showed 21
pages indexed against 43 not indexed, with the not-indexed count climbing
steadily since the property was added (13 on 30.06 → 43 on 14.08). The reason
breakdown was mild (30 "excluded by noindex" — all `/login?next=…` variants,
5 "Google chose a different canonical", 4 redirects), but the *shape* matched
the sibling property yurastrus.dev before its June rework, which had reached
102 000 "crawled – currently not indexed".

Full audit (both properties): `C:/Temp/seo-coverage-audit-2026-08-17.md`.

### Findings acted on

**F6 — no crawl control at all.** biomon serves the same shared camera_traps /
pam submodules as yurastrus.dev, with the same query-parameterised dashboards,
but none of the countermeasures. Verified live: `/uk/camera-traps/dashboard?…`,
`/uk/camera-traps/gallery?page=2`, `/uk/pam/trends` and even
`/uk/camera-traps/api/stats/top-species` all returned `200` + `index, follow`.
That is an effectively infinite URL space offered to Googlebot.

**F1 — `www.` served a full second copy.** `https://www.biomon.app/uk/`
returned 200 with `canonical="https://www.biomon.app/uk/"` — every page existed
twice, each canonicalising to itself. This is what produced "Google chose a
different canonical", and it doubled the crawl budget.

### Changes

- `app/seo.py`: added `INDEXABLE_ENDPOINTS`, derived from `PUBLIC_ENDPOINTS`, so
  the sitemap and the noindex allowlist cannot drift apart. (On the sibling site
  those two lists *had* drifted and silently hid a whole new section.)
- `app/seo.py::robots_txt`: `Disallow` for the JSON API trees, the media/static
  trees (`/thumbnails/`, `/photos/raw/`, `/ct-static/`, `/*/pam-static/`,
  `/*/audio/`), the auth-walled trees that 302 to sign-in, and `/*?`.
- `app/__init__.py`: new `_register_seo_hooks()`, holding
  - `before_request` → 301 `www.*` to the apex host;
  - `after_request` → `X-Robots-Tag: noindex, follow` for every
    camera_traps / pam / sdm response except the clean landing hubs.
- `tests/test_seo.py`: +16 tests (landings indexable, dashboards noindex,
  own pages untouched, robots rules present, stage-2 rules *absent*, www→apex).

### Decision: why a header and not a `<meta>` tag
`app/camera_traps` and `app/pam` are public git submodules shared with
myproject/yurastrus.dev. Editing a template there would leak into the other site
and require pushing to a public repo we do not own the release cadence of.
`X-Robots-Tag` is equivalent to meta robots for Google, lives entirely in this
repo, and additionally covers JSON endpoints where a meta tag does nothing.
`git submodule status` is clean and stays clean.

### Decision: robots stage 2 deliberately NOT enabled
The clean dashboard URLs (`/uk/camera-traps/dashboard`, `/uk/pam/pam_overview`,
…) are still *in* the index. A `Disallow` would stop Googlebot from reading the
new `noindex` header and freeze them there. They stay crawlable until Search
Console shows them dropping; the stage-2 lines sit commented in `robots_txt`
with a test asserting they remain off. `/*?` is safe to block now because the
query variants were never indexed.

### State / next step
- Tests: 1440 passed, 3 failed — the three failures are pre-existing and
  order-dependent (`test_pam_verification_priority`), reproduced identically on
  a clean checkout before these changes.
- Not done here: the nginx-level `www` → apex 301. The Flask redirect above
  covers it, but a server-level `return 301` is cheaper and should replace it.
- After deploy: resubmit `sitemap.xml` in Search Console, then re-export
  coverage in ~3 weeks and decide on stage 2.
- Open question for the owner (audit F7): the sitemap declares only the five
  landing hubs while 21 pages are indexed. If any biomon page is *content*
  rather than tooling, it belongs in `PUBLIC_ENDPOINTS`.

## 2026-08-17 (later) — fixed the three long-standing PAM test failures

### What was actually broken
`tests/test_pam_verification_priority.py` had been failing on all three tests
since the bilingual-location change to `api_next_verification_segment`. The
route reads its row positionally; the SELECT list grew from 10 to 12 columns
(`l.location_name`, `l.location_name_en` from the locations registry) but the
test's `FAKE_ROW` mock stayed at 10:

```
IndexError: tuple index out of range
  app/pam/routes.py:1613   loc_name_uk = result[10]
```

So the route was fine and the mock was stale — the tests reported a 500 with no
hint at the cause.

### Changes
- `FAKE_ROW` extended to the full 12 columns, annotated index-by-index against
  the SELECT list.
- `test_fake_row_arity_matches_route_positional_reads` — parses the route source
  (read-only; `app/pam` is a shared public submodule) for `result[N]` reads and
  asserts the mock is long enough. The next drift fails with a message that says
  what happened, instead of a mystery IndexError.
- `test_next_segment_prefers_registry_location_over_filename` — exercises the two
  columns that were missing, so they are covered rather than merely present.

### Also: the flaky fourth test, and why it was a real defect
`test_next_segment_no_institution_filter_when_absent` asserted
`'location_institutions' not in sql`. Two different things join that table:

- the **optional** UI filter (`?institution_ids=…`, alias `li`, param
  `:institution_ids`) — which this test legitimately wants absent;
- the **mandatory** ACCESS baseline (`_segment_access_sql`, alias `li_acc`,
  param `:access_inst_ids`) — which restricts a verifier to their own
  institutions and must **always** be there.

The assertion conflated them, so it only held while that particular verifier
happened to have no institution link (in which case the baseline degrades to
`FALSE`). Any state that gave the user an institution flipped the test — that is
the flakiness, and the assertion was also forbidding the security-relevant
clause. Retargeted it to the optional filter's own markers, and added the two
tests that pin the invariant instead:

- verifier **with** an institution → `li_acc.institution_id` present and
  `:access_inst_ids` bound to exactly that user's institutions, no UI filter;
- verifier **without** one → `FALSE`, i.e. fails closed and matches nothing.

No submodule files touched; `git submodule status` clean.

### State
Full suite: **1447 passed, 36 skipped, 0 failed**. The suite is green for the
first time in this checkout's history.


## 2026-08-28 — Admin panel made usable on a phone

### Problem
Reported from the field: the admin pages are unusable on a phone — "неможливо
нічого редагувати". The site itself has been responsive for a while (viewport
meta, collapsible header nav, dashboard grids collapsing at 992px), but nothing
below that had ever been applied to `/admin`. Those pages are five data tables
plus three dense forms, and at ~375px:

- a `<table>` either overflowed the viewport or crushed every column to one word
  per line. The overflow was not even scrollable: `.container` sets
  `overflow: hidden`, so anything past the right edge was clipped and gone.
- `main .container:not(.maplistcontainer)` is a **centred flex column**, so the
  admin blocks shrank to their content width — 234px of a 356px viewport.
- the action buttons were 12px links about 24px tall, well under a usable tap
  target, and the row of filter controls kept its desktop `flex` basis.

### Approach
Same shape as the camera-traps module (`app/camera_traps/static/css/camera_traps.css`,
section 21): one documented block of overrides at the bottom of the stylesheet
rather than inline styles scattered across templates. Where a template carried
an inline `style="display:flex; …"` that the media query would have to fight,
the inline blob was replaced by a class hook (`.admin-toolbar`,
`.admin-filter-bar`, `.admin-form-actions`, `.admin-cell-actions`,
`.inst-access-scroll`) defined next to the other admin rules.

Below 768px each table becomes a stack of cards: one card per row, one labelled
line per cell. The label is `content: attr(data-label)` on `td::before`, so every
`<td>` in the five list templates gained a `data-label`. `<thead>` is visually
hidden (clip rect, not `display:none`) so it stays in the accessibility tree.
Cells without a `data-label` — the "nothing found" `colspan` rows — render plain.

### Changes
- `app/static/css/style.css`
  - `.button-small` / `.button-danger` were only defined as `.admin-table td a.…`,
    so every `<button class="button-small">` in an action cell and every status
    filter pill outside a table (verification requests, contact submissions) fell
    back to the browser default. Added element-agnostic definitions; the in-table
    anchor rules stay as the more specific override.
  - New admin layout helpers (the class hooks listed above) + `.admin-filter-label`
    / `.admin-filter-input` lifted out of the users-list template.
  - New `@media (max-width: 768px)` admin section: tables → labelled cards,
    action cells as a wrapping flex row of ≥42px targets, filter bar stacked,
    form footers `column-reverse` (primary action first, under the thumb),
    inputs at 16px so iOS Safari does not zoom on focus, and the admin blocks
    `align-self: stretch` to undo the centred-flex shrink.
- The nine `app/templates/admin/*.html`: `data-label` on every data cell, class
  hooks in place of the inline flex blobs, `.admin-form-card` on the three form
  containers.
- `app/templates/base.html`: stylesheet cache-buster `v=2` → `v=3`.

### Decisions
- **Cards, not horizontal scroll.** The camera-traps precedent for a wide table
  is `.table-scroll` (`overflow-x: auto`). That suits a read-only analytics
  table, but the complaint here is about *editing*: side-scrolling to reach the
  action column on every row is exactly what made it unusable. Cards keep each
  record's actions on screen.
- **Scoped, not global.** `.dashboard-section` is shared with the CT and PAM
  dashboards, so the mobile padding override is keyed to `.admin-form-card`
  instead. Likewise the `align-self: stretch` fix lists the admin blocks by
  class rather than touching `main .container`, whose centring the rest of the
  site depends on.
- Two buttons inside one `<form>` (approve / reject on a verification request)
  are left stacked full-width rather than squeezed side by side — the extra row
  is cheap and mis-tapping "Відхилити" is not.

### Verification
Rendered all seven admin pages through the test client into static dumps and
measured them in a headless browser at 375×812 and at 1280px:

- 375px: no horizontal overflow on any page (`scrollWidth == innerWidth == 375`),
  blocks full-width (336px of 375), rows as cards with the right labels, action
  controls 149×43 / 307×42, inputs 42px tall at 16px.
- 1280px: `display` still `table-row` / `table-cell`, `thead` visible, labels
  suppressed, filter bar back in a row — desktop untouched.

Two bugs surfaced while measuring and were fixed: a direct-child `<button>` in an
action cell took `width: 100%` and so claimed a whole row (it is a flex item —
it must flex), and `.site-input` is redefined in a per-template `<style>` block
that comes after the stylesheet, so the mobile rule had to match on
element+class to outrank it.

Also fixed in passing: the empty state in `admin_institutions_list.html` spanned
five columns in a six-column table.

### State
Full suite: **1569 passed, 36 skipped**. Deployed 2026-08-28 and confirmed
working on a phone by Iurii.


## 2026-08-28 (later) — Telling the user when verification rights are granted

### What was actually missing
Reported as "no letter arrives after a verification request is approved". The
queue path already sends one and has since 2026-08-19:
`admin.decide_verification_request` → `send_decision_email()`. Exercised it
through the test client with the mail boundary patched, and the letter is
produced correctly (uk/en, approve/reject, with the admin's note).

The gap is the *other* way rights are granted. `admin.edit_user` — ticking
`ct_verifier` / `pam_verifier` in Користувачі → Редагувати — changed the roles
and sent nothing. That is how a queue applicant is often approved in practice,
and in that case:

- the person gets the rights but is never told, which is the reported symptom;
- their `verification_requests` row stays `pending` forever, so the queue keeps
  showing work that is already done — and approving it there later would send a
  second letter for the same grant.

Neither path had a single test, so a regression in either was invisible.

### Changes
- `send_rights_granted_email(user, modules)` in `app/utils/emails.py`. Kept
  separate from `send_decision_email` because the events differ: that one
  answers a request the person filed ("your request was approved"), this one
  announces rights an admin granted directly, which the recipient may never have
  asked for. One letter lists every module granted in the same save.
- `VerificationRequestService.resolve_pending_for_roles()` marks the matching
  pending requests approved against the same decider, so the queue stays truthful
  and no duplicate letter can follow.
- `admin.edit_user` diffs the role names around `UserService.update_user()`,
  resolves the pending rows before the commit, and emails after it.
- `tests/test_verification_decision_email.py` — 11 tests covering both paths:
  approve/reject wording, the admin's note, the English letter, no second letter
  on a re-decide or a re-save, unrelated roles sending nothing, both modules in
  one letter, and a user without an address neither crashing nor blocking the
  grant.

### Decisions
- **Two letters, not one reused.** Reusing "Ваш запит підтверджено" for someone
  who never filed a request reads as a reply to nothing.
- **Closing the pending row is part of this, not scope creep.** Without it the
  admin who granted by hand still sees the request in the queue and approving it
  there sends the applicant a second letter about rights they already have.
- **No opt-out preference.** These are transactional letters about the
  recipient's own access, not a digest; `NOTIFICATION_PREFS` stays for the
  weekly reminders.
- The email is sent after the commit, so a failed save cannot announce a grant
  that did not happen. Delivery is already fire-and-forget in a thread and never
  raises into the request.

### Verification
Mutation-checked the new tests: stubbing out the `send_rights_granted_email`
call makes exactly the three letter-asserting manual-path tests fail, so they
are not passing vacuously.

Full suite run twice: **1580 passed, 36 skipped**.

⚠️ The first of those two runs also had one failure,
`tests/test_pam_verification_unknown.py::test_submit_unknown_no_discard_if_meaningful_votes_exist`,
which passed on its own and passed on the second full run. Order-dependent flake
in PAM vote handling, unrelated to anything here (this change touches only the
admin blueprint) — but it is real and worth chasing separately, since the suite
is otherwise expected to be reliably green.

### State
Committed and pushed. Deployed 2026-08-28 and confirmed working by Iurii.


## 2026-08-28 (later still) — chasing the flaky PAM unknown-vote test

`test_pam_verification_unknown.py::test_submit_unknown_no_discard_if_meaningful_votes_exist`
failed once during a full-suite run earlier today, then passed on its own and on
the next full run. **Not reproduced, not fixed.** What follows is the evidence,
so the next person does not repeat it.

### What was ruled out
- **Not intrinsic to the route or the mock.** Driving the exact request 400
  times inside one process — same fixtures, same mock connection — produced 400
  correct responses.
- **Not a pairwise interaction.** Ran every other test file followed by this
  single test (≈90 combinations). No file breaks it.
- **Not ordering or hash-seed dependent.** 9 full-suite runs: 5 on an idle
  machine, 4 under saturating CPU load (13 busy cores) with PYTHONHASHSEED
  1–4. All 1580 passed. Load was worth trying because the one failing run took
  6:39 while an idle run takes ~3:00 — the failure happened on a busy box.
- **Not the "role silently dropped" theory.** `make_user` triggers a SQLAlchemy
  autoflush warning ("Object of type <User> not in session, add operation along
  'Role.users' won't proceed"), which reads exactly like a dropped role — and a
  user without the admin role would 403 on this endpoint. Tested it directly:
  the roles do persist, before and after a reload. Red herring.
- **Not stray-thread contamination of the mock.** The assertion
  `not any('discarded' in s for s in sqls)` is a substring match over every SQL
  executed on the mock, so a leaked background thread calling the patched
  `get_pam_db_connection` could in principle poison it. But the only PAM SQL
  containing the word is the discard UPDATE inside this very route
  (`app/pam/routes.py:1776`), and no test exercises the one route that spawns a
  PAM thread.

### What changed
Nothing that pretends to fix the flake. Three things found on the way:

1. **The test now says what went wrong.** It went straight from the response to
   `body['discarded']`, so any non-200 (403 from the access check, 500 from the
   route's broad `except Exception`) failed with a bare `KeyError: 'discarded'`
   that named no cause — which is why the one occurrence taught us nothing. It
   now asserts `resp.status_code == 200` with the body in the message, as its
   three sibling tests already did. The assertions themselves are unchanged.
2. **`MAIL_SUPPRESS_SEND` / `MAIL_SERVER = None` in `TestingConfig`.** Real
   hazard: `config.py` `load_dotenv()`s the actual `.env`, so the suite ran with
   the production mail server configured and nothing suppressing delivery. Any
   unpatched path reaching `send_email()` would spawn its delivery thread and
   talk to that server, possibly mailing whatever address a fixture invented.
   Nothing exercises such a path today, but the `edit_user` change earlier
   today added one more way to reach it.
3. **`make_user` adds the user before appending roles**, silencing the
   misleading autoflush warning above (12+ per run).

### If it comes back
The status assertion will name the cause. A 403 means the admin role was not in
effect for that request; a 500 means the route raised and the traceback is in
the captured log.

### State
Full suite: **1580 passed, 36 skipped**. Note this leaves a known, unexplained
one-in-many flake in the suite — it is not an accepted baseline failure, just an
unresolved one.

## 2026-09-02 — Second-tier backup: per-institution CSV export of camera-trap data

### Why
The nightly `full_backup.sh` produces `.sql.gz` dumps of every database plus a
GeoServer archive. That is a restore path, not a readable copy: it helps only
someone who can rebuild a running biomon. Requested second layer — export the
camera-trap data as CSV, one file per institution, so the numbers survive in a
form a person can open, and each park effectively holds its own copy.

### What was built
- `app/backup/storage.py` — storage backends behind one four-method interface
  (`put`, `read_manifest`, `write_manifest`, `rotate`). `LocalStorage` writes a
  directory; `RcloneStorage` drives the rclone binary already installed for the
  dump sync. Adding Nextcloud later is one class plus one config line.
- `app/backup/ct_csv.py` — the exporter. Rows come from
  `app.camera_traps.data_export.get_ct_occurrence_data`, the same function
  behind `/api/data-download`, so the backup columns cannot drift from the UI.
- `config.py` → `CT_CSV_BACKUP`; `app/commands.py` → `flask ct-csv-backup`;
  `deploy/ct_csv_backup.sh` — cron/full_backup.sh wrapper.
- `tests/test_ct_csv_backup.py` — 29 tests.

### Decisions and why
**Reuse the query, not the endpoint.** Calling the HTTP route from cron would
need a session, a user with export rights, and CSRF handling, all to reach a
function that is importable. The exporter calls `get_ct_occurrence_data`
directly and passes `institution_ids=[id]`, which is exactly what the route's
`_get_export_institution_ids()` resolves to for a single-institution download.

**Change detection by content hash, not by a database timestamp.** The
alternative was `max(updated_at)` over the source tables, which is cheaper but
wrong in both directions: ct_db has no reliable update timestamp on every table
the export touches (identifications, ai_predictions, deployments all feed the
result), and a change that does not alter the exported columns would still
force a write. Hashing the rendered CSV asks the only question that matters —
"is the output different?" Cost is one query per institution per night, which
the existing dump job dwarfs.

**Rotation counts versions; it does not reuse `RETENTION_DAYS`.** The request
was to reuse the dump script's retention variable. That variable is age-based
(`find -mtime +$RETENTION_DAYS`) and currently `0`, i.e. "delete anything older
than a day". Combined with the change check that is actively harmful: a park
with no new data would not get a fresh CSV, and the day-old one would be
deleted, leaving nothing. So `KEEP_VERSIONS` (default 2) counts files instead.
`keep=0` is clamped to 1 — "no backup at all" is not a state this module will
enter on a config typo.

**Google Drive comes free.** `phototraps_data/` is created inside
`$BACKUP_ROOT`, which `full_backup.sh` already mirrors with
`rclone sync … gdrive_backup:backups/my_server`. No second upload, no extra
credentials, and the local rotation propagates to Drive because `sync` mirrors
deletions. The `rclone` backend stays in the code for a genuinely different
destination and is enabled only when `CT_CSV_BACKUP_REMOTE` is set.

**Backup filters, not page defaults.** Answered by the user: `human_ai` +
`filter_type='all'` + whole history. So the CSV carries consensus rows, every
competing identification of an unresolved series, AI-only series, and non-animal
records. The export page defaults (consensus / animals only / current year) are
right for a person preparing an analysis and wrong for a backup.

**Per-backend manifests.** Each destination stores its own `manifest.json`, so a
remote that was unreachable yesterday catches up on the next run even though the
local copy is already current. A shared manifest would have marked the data
"unchanged" and left the remote permanently a version behind.

**Failure isolation.** A backend error is logged and the remaining backends
still write; an institution whose query raises is recorded in the report and the
remaining institutions still get their backup. The command exits 1 if anything
failed, but nothing already written is rolled back.

### Folder and file naming
`Institution.name_en` → ASCII slug for the directory (`Roztochya_Nature_Reserve`),
`Institution.code` → filename prefix (`RSNR_ct_occurrence_2026-09-02.csv`). Both
read from the database. An institution without an English name falls back to
`institution_<id>` rather than to the Ukrainian name, because the folder is
created on the server, in Google Drive and possibly on Nextcloud, and non-ASCII
directory names behave differently on each.

### Testing
`tests/test_ct_csv_backup.py` — 29 tests: slug edge cases, CSV rendering,
manifest round-trip and corrupt-manifest tolerance, rotation (including that it
leaves unrelated files alone and never empties a folder), the rclone command
contract, the backup-specific filters, unchanged-vs-changed behaviour, dry run,
failing-backend isolation, per-backend manifests, and per-institution isolation.
`TestingConfig` now ships an empty `CT_CSV_BACKUP` so a test that forgets to
patch cannot write into the real server backup root.

Full suite after the change: **1609 passed, 36 skipped**.

### Not done — needs sudo, left to the user
Deployment. Two manual steps on the server:
1. `install -m 755 /var/www/biomon/deploy/ct_csv_backup.sh /usr/local/bin/`
2. Insert the `4b` block (text is in the header of `deploy/ct_csv_backup.sh`)
   into `/usr/local/bin/full_backup.sh` before section 5, the rclone sync.
Then verify with `/usr/local/bin/ct_csv_backup.sh --dry-run`.

### Worth watching
The volume is at 96% (6.7 GB free). The CSVs are small next to a 906 MB
`geodata` dump, and the change check keeps quiet parks from writing at all, but
this layer does add files to a disk that has little headroom.

## 2026-09-02 (later) — CSV backup: wrong filter caught on real data, deployed, verified

### What went wrong with the first version
It shipped with `filter_type='all'`. That was chosen deliberately — "a backup
should lose nothing" — and confirmed with the user before implementation. On
real data it was simply the wrong call.

`ct_db` carries 28 pseudo-species with negative ids: `empty`, `vehicle`,
`motobike`, `quadbike`, `Homo sapiens`, `not identifiable`, and so on. They are
machine labels for frames with no animal in them. For Roztochya alone, the
AI-only branch produced 2 023 animal rows against **9 189** non-animal ones.

Result: 22 349 rows instead of 6 090, and a query that ran **2 min 25 s** for a
single institution — inside the nightly pipeline, multiplied by 24 parks.

The cost was not only row count. `s.id > 0` prunes before the window functions
sort, so `AIPick` no longer drags all 760 205 AI predictions through a sort.
Dropping the pseudo-species took the run from 2 min 25 s to **23 s**.

The lesson is about how the question was asked, not about the code. The options
presented "maximum completeness" as recommended and mentioned empty frames in a
parenthesis, without a number next to it. Counting the pseudo-species first and
showing "9 189 junk rows per park" would have made the answer obvious.

### The fix
- `DEFAULT_FILTER_TYPE = 'species_only'`, `DEFAULT_EXPORT_MODE = 'human_ai'`.
- Both moved into `CT_CSV_BACKUP['EXPORT_MODE'/'FILTER_TYPE']` and env vars, so
  changing the policy no longer means editing code.
- `resolve_filters()` validates them. Not cosmetic: `get_ct_occurrence_data`
  silently coerces an unrecognised `export_mode` to `'consensus'`, so one typo
  in the config would quietly shrink every backup to consensus-only rows with
  nothing in the log to say so.
- The manifest now records which filters produced the file, so an old copy can
  be told apart from one made under different rules.

### Verification against a real download
The user downloaded the RSNR table by hand from the export page as a reference.

| | Manual download | `ct-csv-backup` |
|---|---|---|
| Rows | 6 090 | 6 090 |
| Localities | 28 | (RSNR owns 30 locations) |
| Size | 2 515 503 B | 2 509 412 B |

The 6 091-byte gap is exactly one byte per line: the browser download uses CRLF,
this exporter writes LF. Converting line endings makes the two files identical —
same sha256, `ab871f26…`. LF was kept (the file lives on a Linux server) and the
docstring claim of "byte-comparable" was corrected instead.

### Deployment (done)
- `/usr/local/bin/ct_csv_backup.sh` installed (by the user).
- Block `4b` inserted into `/usr/local/bin/full_backup.sh` before section 5.
  The patched file was prepared in `/tmp`, syntax-checked with `bash -n` and
  diffed before the user applied it with one `sudo install`; the original was
  copied to `full_backup.sh.bak-<timestamp>` first. Root-owned file and
  password-gated sudo meant this step could not be automated.
- The block deliberately leaves `BACKUP_SUCCESS` untouched. That flag gates the
  Google Drive sync and exists to stop a corrupt dump from overwriting a good
  cloud copy. Letting the secondary CSV layer clear it would mean a minor
  failure cancelling the upload of perfectly good database dumps.
- End-to-end check on the server: real run wrote
  `phototraps_data/Roztochya_SNR/RSNR_ct_occurrence_2026-09-02.csv` (2.4 MiB)
  plus `manifest.json`, and `rclone sync --dry-run` confirms both would be
  uploaded to `gdrive_backup:backups/my_server/phototraps_data/`.

### Operational note
Interrupting an `ssh` command locally does not kill the remote process. The
first full dry-run kept running on the server after the local Ctrl+C and had to
be killed by PID. Worth remembering for any long remote job started this way.

### Still open
A full dry-run across all 24 institutions has not been done yet — only RSNR.

## 2026-09-02 (later still) — Export query: scope before aggregating, and make it deterministic

Triggered by the first full backup run: nine parks finished in 47 s, then one
park hung for over nine minutes. The user pushed back on the obvious reading
("Roztochya has the most data, why is a small park slower?"), which was right —
both of my first two explanations were wrong, and each was abandoned only after
a measurement contradicted it.

### Two wrong guesses, for the record
1. **"Too many locations in the EXISTS."** Carpathian BR has 108 locations, the
   most of any institution. It finished in 3 s. Dead.
2. **"Fixed cost of the shared CTEs dominates."** Timed standalone: 375 ms and
   101 ms. Nowhere near the observed minutes. Dead.

What settled it was per-park timing taken from file mtimes (free, no extra load)
plus `pg_stat_activity`: nine parks at 3–11 s each, then the tenth — Tarutynskyi
Step, **two locations** — stuck, CPU-bound, `wait_event` empty, cache hit ratio
excellent. Smallest park, slowest query.

### The actual cause
`EXPLAIN` showed the order of operations. ObservationConsensus and
WinningIdentifiers each aggregate the full `identifications x photos` join
(≈500k x 750k) and AIPick windows over ≈760k `ai_predictions`. Only *after* all
of that was the institution filter applied, as a trailing `Nested Loop Semi
Join` on `location_institutions` estimated at `rows=1` — an estimate that pushed
the planner into nested loops throughout.

So every park paid for aggregating the entire archive, and the more selective
the filter, the worse the plan.

### Fix 1 — ScopedObs
Everything depending only on the observation (date window, location validity,
institution, QC exclusion) moved into a `ScopedObs` CTE evaluated once; the
heavy CTEs join it. Species predicates stayed in the producers — `species` is
not joined at that level.

Measured on production ct_db:

| | before | after |
|---|---|---|
| Tarutynskyi Step (2 locations) | 9+ min | **84 ms** |
| Roztochya (22 383 series) | 23 s | **399 ms** |
| all 24 institutions | never finished | **18 s** |

Note the 23 s figure for Roztochya was itself measured on a warm cache right
after a 2.5-minute scan of the same data — a bad benchmark that flattered the
old code.

### Fix 2 — determinism (found by A/B diffing the output)
Re-running the export produced files that differed from the previous run.
Row-level analysis across ten parks: **zero rows added or removed, and the only
changed field anywhere was `individualCount`**, always on `unverified (AI)` rows
— 147 in Hutsulshchyna, 77 in Roztochya, 73 in Carpathian BR.

The user raised the obvious alternative: the site is live, someone may have been
classifying. Checked rather than assumed — 94 new identifications had indeed
arrived in that window, so the concern was well founded. But `ai_predictions`
had not been written since 7 August, and a new human identification moves a
series out of the AI branch entirely, changing `identifiedBy` and status. Those
fields were untouched. So the AI-row differences could not be new data.

The cause: none of the orderings was total.
- **AIPick** picks one prediction per series, but a series has many photos and
  therefore many predictions. Equal `accuracy_rank` and `prediction_score` left
  the winner — and its `animal_count` — to the plan. Added `ap.id`.
- **RankedConsensus** — equal votes and quantity, arbitrary species. Added
  `species_id`.
- **RankedAggregatedData** (both aggregation modes) — added `observation_id`.
- **Final `ORDER BY series_start_time`** is not a total order. Added
  `observation_id, species_id`.

This matters beyond tidiness: the backup decides "nothing changed" by hashing
the CSV. A non-deterministic query would rewrite every file every night and
rotate the previous version away, defeating both the change check and the
retention.

Verified after the fix: two consecutive full runs, second reports
`0 written, 23 unchanged, 0 failed`, and all 23 files compare byte-identical.

### Validation
- All **72** generated SQL variants (3 export modes x 2 filter types x 3
  aggregations x with/without institution filter, QC flags on) pass `EXPLAIN`
  against the real schema with zero errors.
- Row-level equivalence checked against files produced by the old code and
  against the user's own manual download: 674, 1253, 6090 rows — exact.
- `tests/test_ct_export_scoping.py` — 25 tests reading the generated SQL: the
  scope CTE exists in every mode, each heavy CTE joins it, the institution
  filter appears exactly once, species predicates stay put, and every ordering
  has a tie-break.
- Full suite: **1634 passed, 36 skipped**.

### End-to-end result
23 institutions exported in 18 s, 8.3 MB total, synced to
`gdrive_backup:backups/my_server/phototraps_data/` — 23 park folders next to the
existing `postgres/` and `geoserver/`. One institution (YSSNR) has no occurrence
rows and is correctly skipped.

### Open
- **myproject still points at the old shared-ct commit.** It uses the same
  export code and would benefit identically. Bumping it is a separate change in
  a separate repo.
- The nightly `full_backup.sh` run has not yet exercised block `4b` in place;
  check `full_backup.log` after 02:30 UTC.

### Two operational lessons
- Interrupting `ssh` locally does not kill the remote process; a stray full
  export kept running and had to be killed by PID.
- A waiter written as `while pgrep -f "flask ct-csv-backup"` matches **its own
  command line** and never exits. It looked like the export was hanging when it
  had finished minutes earlier.

## 2026-09-02 — Backup verification and notifications (and a real gap found)

Asked for: a Telegram/Discord message when the nightly backup succeeds, listing
what was backed up and how big it is — but only when everything is genuinely
fine — and, more importantly, a message when it is not.

### `deploy/backup_report.sh`
Verifies artefacts rather than exit codes, which matters because exit codes are
exactly what failed here (see below). Checks, all cheap:

* every non-template database has a dump dated today, plus `globals_roles`;
* archives up to 50 MiB get a real `gzip -t` — CRC32 over the whole stream;
* bigger ones are checked structurally: gzip magic plus a non-zero trailer,
  which is written only when the stream is closed properly. This keeps the
  nightly job from spending minutes unpacking the 900 MB `geodata` dump;
* nothing is 0 bytes, nothing has an mtime younger than 60 s (still being written);
* every camera-trap CSV is re-hashed and compared with the sha256 in its own
  `manifest.json` — ~8 MB total, so this is both cheap and conclusive.

Whole run: **3.5 s**.

`--watchdog` mode covers what the report cannot: `full_backup.sh` never starting,
or dying before it reaches the report. It writes a date stamp on success and
alerts if today's stamp is missing. Cron entry runs 05:00 UTC.

No credentials in the file — the repository is public. They come from
`/etc/alert-webhook.conf`, falling back to `/var/www/biomon/.env`.

### A false positive of my own, worth recording
The first version compared the gzip trailer's ISIZE against the compressed size
and flagged `geodata` as corrupt. ISIZE is the uncompressed size **modulo 2^32**;
geodata unpacks to more than 4 GiB, so the counter wraps. A plausible-looking
check that quietly calls a good backup broken is worse than no check, hence the
size-threshold split above and an explicit comment against reinstating it.

### The real finding: PostgreSQL roles were never being backed up
`globals_roles_20260902_023001.sql.gz` is **20 bytes — zero after
decompression**. Roles, users and passwords are not in any backup.

Chain of causes, each individually reasonable:
1. `sudoers` grants `NOPASSWD` for `/usr/bin/psql` and `/usr/bin/pg_dump` — but
   **not** `pg_dumpall`.
2. In cron there is no tty, so `sudo -u postgres pg_dumpall --globals-only`
   fails immediately.
3. `full_backup.sh` runs it as `pg_dumpall | gzip > file`, and a pipeline's exit
   status is that of the **last** command. `gzip` succeeded, so the `if` branch
   reported success.
4. The follow-up guard is `[ -s "$file" ]` — "not empty". An empty gzip stream is
   20 bytes, so it passed that too.

Fix needs root: add `pg_dumpall` to the NOPASSWD list. The prepared
`full_backup.sh` patch also adds `set -o pipefail`, so a future failure of this
shape reports itself instead of hiding.

### Prepared, waiting on the user (root required)
`/tmp/full_backup.sh.new` on the server — syntax-checked, diffed — adds the
`pipefail` line and a section 6 that calls the report after the rclone sync.
Section 6 deliberately does not touch `BACKUP_SUCCESS`: the backup is already
made by then, and the report only says what came of it.

## 2026-09-02 — Silencing the daily false "GeoServer не відповідає" alert

`disk-alert.sh` runs every five minutes and checks GeoServer over HTTP.
`geoserver_backup_helper.sh` stops the service to tar its data directory, so one
of those runs lands inside the backup window every single night. The alert was
correct about the symptom and useless as a signal.

### Approach: maintenance flag, with an expiry
`full_backup.sh` raises `/home/yura/.backup-state/geoserver-maintenance` around
the helper call and clears it as soon as the service is confirmed back up (plus a
`trap ... EXIT` in case the script dies in between). `disk-alert.sh` skips the
HTTP check while that flag is fresh.

The expiry is the part that matters. A flag with no age limit would mean a backup
that died between raising and clearing it silences GeoServer monitoring
permanently — trading a daily false positive for an indefinite false negative,
which is strictly worse. A flag older than 30 minutes is therefore reported as
its own problem and then removed, restoring the check.

Rejected alternative: skipping the check between 02:25 and 02:45. It couples the
monitor to the backup's schedule, and says nothing if the backup runs long.

### Verified offline before touching the real files
Patched copies in a mode-700 directory (`disk-alert.sh` carries the Telegram
token inline, so it must not be copied anywhere world-readable), with
`send_alert` stubbed to `echo` and the health URL pointed at a dead port:

| flag | result |
|---|---|
| absent | 🔴 GeoServer не відповідає — as before |
| fresh | nothing — check skipped |
| 2 hours old | ⚠️ stale-flag alert **and** the GeoServer alert; flag removed |

Both files pass `bash -n`, and the patcher is idempotent.

### Side finding: operational state was being backed up
`.last_verified_backup` (the report's success stamp) lived inside `$BACKUP_ROOT`,
which `rclone sync` mirrors wholesale — so it had already been uploaded to Drive,
and the maintenance flag would have followed. Operational state is not a backup
artefact. Both moved to `/home/yura/.backup-state/`, outside the mirrored tree;
`BACKUP_STATE_DIR` overrides it. The next sync removes the stray file from Drive
on its own, because `sync` mirrors deletions.


## 2026-09-02 — Registration asks for institutions; managers decide their own

### What the signup form gained
Two fields on `/{lang}/register`:

* **Institutions** (`<select multiple>`, grouped by ecoregion, optional) — the
  territories the applicant wants to work with.
* **Motivation and experience** (free text, optional, max 2000 chars) — the
  question a decider actually needs answered before granting anything.

Neither grants access. The institutions are stored as *requests*, so an
applicant who names two parks still sees public locations only until somebody
approves.

### Data model
New table `verification_request_institutions` (migration `f2a8c31d47b6`): one row
per (verification request, institution), each with its own
`status` / `decided_at` / `decided_by_id`. A row per institution — rather than a
list on the request — is what allows two parks to answer independently and keeps
the audit trail of who granted what.

Same migration adds `verification_requests.applicant_note` (the motivation text,
copied onto every module request of one signup — it is the person speaking, not
a per-module answer).

### Who may decide what
`/admin/verification-requests` is now open to managers as well as admins:

| | admin | manager |
|---|---|---|
| requests visible | all | those naming an institution they have access to |
| institutions actionable | all rows | only their own institutions |
| status filter applies to | the request | *their* row on the request |

`VerificationRequestService.scope_rows()` is the single place that answers "which
rows may this person touch"; `_visible_query()` mirrors it for listings. A
manager POST naming another park's institution id changes nothing for that park
(test: `test_manager_cannot_grant_a_park_that_is_not_theirs`).

The status filter deliberately follows the manager's own row, not the request:
once the Uzhanskyi manager has answered, the applicant leaves *their* pending
list even though the request is still pending for Skole Beskids.

### What approval does now
`decide()` works institution by institution. Ticked institutions are approved
and attached to the user (`user_institutions`, `can_export=False`); unticked ones
in the decider's scope are recorded `rejected`, which is how "remove this
institution from the request" is expressed in the UI. Rows outside the scope are
never touched, so the request stays pending for the other managers. The request
closes (approved if anything was approved, else rejected) only when no row is
left undecided.

The module role (`ct_verifier` / `pam_verifier`) is granted as soon as anything
is approved: a person cleared for one park must not wait for the others. A
request naming no institution behaves exactly as before — one yes/no, role only.

Checkboxes live in the institutions cell and submit with the decide form in the
actions cell via the HTML5 `form` attribute (a `<form>` cannot span table cells).

### Notifications
`send_decision_email` names the institutions this decision opened and stays
silent about those still deciding. `notify_admin_new_requests` now also emails
the managers of the named institutions (`_managers_to_notify`) — otherwise nobody
but the admin would ever learn a request is waiting in their queue.

### Choices worth remembering
* Both new fields are optional. A public form must not refuse an account over an
  unfilled essay, and an applicant who names no institution is simply asking for
  public locations. Making motivation mandatory is one validator in
  `RegistrationForm` if that turns out to be wanted.
* Institution choices are validated against the DB in
  `create_self_registered_user`, not only by the form, so a hand-crafted POST
  cannot create rows pointing at nothing.
* `_build_inst_groups` moved to `app/utils/utils.build_institution_groups`; the
  admin user form and the public registration form now share one grouping.

### Verification
`venv/Scripts/python -m pytest` — 1691 passed, 36 skipped. New file
`tests/test_verification_institutions.py` (21 tests) covers the two-parks
scenario end to end, manager scoping, removal by unticking, and the motivation
field. `tests/test_registration.py` gained a manager case in place of the old
"admin only" parametrisation.

i18n cycle run in full (extract / update / translate en / compile -f). Only the
root catalogs are involved; nothing in the `shared-ct` / `shared-pam` submodules
was touched, and their translation catalogs stay isolated.

### Deploy
1. `flask db upgrade` (creates the table and the column, idempotent).
2. No submodule commits needed — the change is entirely in the biomon root.


## 2026-09-02 (later) — Who gets the "new request" letter

`ADMIN_EMAIL` holds at most one address and is unset in production, so the
letter announcing a confirmed registration reached nobody but the Telegram
channel. Recipients now come from the database instead:

* every active account with the `admin` role, plus
* managers of the institutions named in the request.

`ADMIN_EMAIL` still works as an extra mailbox without an account when set.
An account with no email address is skipped — there is nothing to send to, and
that person sees the request in the queue anyway (this is deliberate: two of the
production managers have no address on file). Deactivated accounts are skipped.
One message per recipient, not one with many To: addresses — the people involved
work for different institutions and need not see each other's addresses. The
recipient list is logged.

### Verified on production
A real test request (`test.zayavka.claude`, Yavorivskyi NNP, photos + sounds)
produced three letters, all accepted by Resend:
`yurastrus@gmail.com` (the only admin account with an address),
`ira.shpakovska@fzs.org` and `despob@outlook.com` (managers holding YNNP).
`admin_ynnp` and `daria.svidzinska` were skipped for having no address.

The queue then showed the request to all four of those deciders, with only YNNP
actionable for `admin_ynnp` and both parks actionable for the wide-access
managers; `volodia.dovhanych` (KBR only) and `Prylutskaa` saw nothing.

### Trap worth remembering
`send_email` hands delivery to a **daemon** thread. That is fine under gunicorn,
which keeps running, but a one-off `venv/bin/python -c …` script exits
immediately and its daemon threads are killed mid-SMTP — the first run of the
prod test queued three letters and delivered none. Any script that sends mail
outside the web process must join the delivery threads before exiting.


## 2026-09-02 (fix) — An all-unchecked checkbox group sends nothing

Reported from production: photos were approved with the park left ticked and
sounds submitted with it unticked, yet both came out `approved`.

Cause was in the route, not the data model. A checkbox group with every box
unchecked sends **no field at all**, and `decide_verification_request` read a
missing `institutions` as "no selection given, approve everything in my scope".
So the sounds request, submitted with nothing ticked, was approved in full.

The form now carries a hidden `institutions_present` marker, rendered only when
the decider actually has actionable institution rows. With the marker, the
(possibly empty) list is the answer; without it — a request naming no
institution, or an older cached page — the previous fallback still applies.
"Approve" with nothing ticked is also reported as a decline now, because that is
what it does.

Verified on production by resetting the test account and redoing both decisions
through the real form: `ct` → approved + YNNP granted, `pam` → rejected, and no
`pam_verifier` role. Tests: 4 new cases, and every decide POST in the suite now
sends the marker so the tests match the real page.

### Known limit of the access model (not a bug, a design boundary)
`user_institutions` has no module column: one row means "this person may see
this institution's data", in both camera traps and PAM. Both modules read
`user.institutions` (86 call sites: 63 in shared-ct, 19 in shared-pam, plus the
digest). What *is* per module is the role — `ct_verifier` / `pam_verifier`.

So "photos in Yavorivskyi, but not sounds in Yavorivskyi" is expressible only
while the person has no `pam_verifier` role at all. Once some other park grants
them PAM rights, the shared institution row lets them verify sounds in
Yavorivskyi too. Making that precise needs a module dimension on the grant
(a `can_ct` / `can_pam` pair on `user_institutions`, or a row per module) and a
matching filter change in both submodules — see the report to the user.


## 2026-09-02 (phase 1) — Per-module institution access: columns and backfill

Decision: go with module-scoped grants (the "variant Б" of the report), rolled
out in phases because the site is live. **This phase changes no behaviour**:
every read path still uses the legacy columns.

### What exists now
`user_institutions` gained four nullable Booleans (migration `a7413fc85d21`):
`can_view_ct`, `can_export_ct`, `can_view_pam`, `can_export_pam`. `can_export`
and the row-means-access rule are untouched and still authoritative.

Nullable is the point: NULL = "never decided". That is what lets the backfill be
re-run later to fill rows written by code that predates the columns, without
overwriting a real choice made in the admin form.
`UserInstitution.module_flags(user)` reads a row with that fallback (camera traps
on, export per `can_export`; PAM only for somebody holding `pam_verifier`, and
conservatively off when the caller cannot say whose row it is).

### The backfill rule (as agreed)
`scripts/backfill_module_access.py`, pure rule in `target_flags()`:

| | camera traps | PAM |
|---|---|---|
| access | on for every existing row | on only if the person holds `pam_verifier` (managers/admins do, through the hierarchy) |
| export | copies `can_export` | `can_export` **and** PAM access — nobody gains an export right they lacked |

`--dry-run` reports, the default fills only undecided flags, `--recompute` also
overwrites decided ones (for undoing a bad manual edit, never routine). Every run
writes a report to `logs/`.

### Applied to production
Migration and backfill were run against the DB **without reloading the app** —
gunicorn kept serving the previous code, which is safe because the new columns
are nullable and nothing reads them yet.

    rows total=506  view_ct=506  export_ct=188  view_pam=436  export_pam=156
    nulls=0  legacy can_export=188

70 rows got no PAM access; they belong to `analyst,ct_verifier` accounts, exactly
as intended. A second dry run reports `changed=0`, so the script is idempotent.
Site checked after the change: all pages 200, workers untouched.

### Next phases (not started)
2. Admin user form: four checkboxes per institution in two groups (access +
   export for camera traps, access + export for PAM), writing the new columns
   and keeping `can_export` in sync for the still-legacy readers.
3. Switch the reads: one helper "institutions allowed for module X", replacing 86
   direct uses of `user.institutions` (63 in shared-ct, 19 in shared-pam, plus
   the digest). Submodule commits go in separately, then the pointer is updated
   in `biomon` and `/var/www/myproject`.
4. Approving a verification request grants the module's flags only, not the
   institution wholesale.


## 2026-09-02 (phase 2) — The user form grants per module

Committed, **not deployed** (owner's call: phase 3 changes the read paths, and
the form should land together with them or after a look at it).

### The form
`admin_user_form.html` now has four checkbox columns in two labelled groups,
camera traps and PAM, each with access and export. One row per institution as
before; the old single "Доступ" / "Експорт" pair is gone. Field names:
`view_ct`, `export_ct`, `view_pam`, `export_pam`, each carrying institution ids.

The JS was per-institution and is now per (institution, module): an export box
follows the access box of its own module plus the export-role gate, and the
ecoregion header counts every access box in the group, both modules.

### The writer
`UserService._write_institution_links()` is the one place that turns a selection
into rows, shared by create and update. Invariants it enforces (a crafted POST
cannot bypass them, the template is not a security boundary):

* export implies access **in the same module** — a lone export tick is dropped;
* a row is written only when it grants access; a park with nothing ticked leaves
  no row, which is the "no access" state the sparse table already used;
* `can_export` (legacy, still read by the live export paths) is kept in sync as
  "may export in either module";
* without an export-capable role the export flags are not read from the form
  (its boxes are disabled) — the stored ones are preserved, as before.

`UserService.module_access_from_legacy()` keeps the old "institutions +
can_export" input working through the same writer, and the routes seed the form
from `UserInstitution.module_flags()`, so a row written before phase 1 (all four
NULL) renders as the access it actually grants instead of an empty line the next
save would clear.

### Verified
Full suite 1723 passed / 36 skipped. New form tests cover PAM-only access, row
removal, legacy-column sync, export-without-access, the rendered columns and the
NULL-row seeding. The page was rendered read-only against production data for a
real user (29 parks, both access columns ticked, all 58 export boxes disabled
because that account has no export role) and screenshotted; nothing was written
and the site was not touched. i18n cycle run (root catalogs only).

### Still to do (phase 3)
Switch the reads to the new flags, then approving a verification request should
grant its module only. Re-run the backfill first: rows created between phases by
code that predates the columns still have NULLs.


## 2026-09-02 (phase 3) — The read paths ask per module

Committed in all three repositories, **not deployed**.

### One helper per module, asked by duck typing
`app/camera_traps/access.py` and `app/pam/access.py` are now the only places
that answer "which institutions may this person work with here":
`allowed_institution_ids`, `allowed_institutions`, `export_institution_ids`,
`export_institutions`, `has_module_access`.

They ask the host's `User` through `getattr`, not an import, because shared-ct
also runs in `/var/www/myproject`, whose `User` has no per-module methods. There
the fallback is exactly the old meaning (`user.institutions` /
`user.export_institutions`), so that host is unaffected by any of this.

On the biomon side the answers come from `User.module_institutions`,
`allowed_institution_ids`, `export_institutions_for`, `export_institution_ids`,
all resolving each row through `UserInstitution.module_flags` — so a row written
before phase 1 still means what it always meant.

### What was replaced
All 60 direct uses of `current_user.institutions` in `camera_traps/routes.py`,
the one in `camera_traps/notifications.py` (the Monday digest no longer nags
somebody who only has sounds about photo series), 19 in `pam/routes.py` and 10
in `pam/utils.py`, including the export baseline. `grep current_user.institutions`
over both submodules now returns nothing outside the two access modules.

`User.export_institutions` (no module) is kept for callers that are not
module-aware; it still means what the legacy `can_export` column says.

### Approval grants one module
`VerificationRequestService._grant_institution(user, institution_id, module)`
switches on the approved module's view flag only, extending an existing row
rather than replacing it — so photos and sounds for the same park can be
approved by different people at different times. Export is never granted by an
approval; it stays an explicit decision in the user form. NULLs on a legacy row
are resolved at that moment so the other module keeps exactly the access it had.

A manager now decides only within the module they themselves hold for that park
(`_decider_institution_ids(decider, module)`): opening the sounds of a park you
only have photos for is not a decision that should be available.

### Verified
Full suite 1739 passed / 36 skipped. New `tests/test_module_access_reads.py`
(15) covers the model helpers, both submodule helpers, the anonymous and
old-host fallbacks, PAM-only access having no camera-trap access, approval
granting one module, a second approval extending the same row, and the manager
module scope. `tests/test_export_filter.py`'s stub user became module-aware and
gained a case proving a sounds-only park never appears in a camera-trap export.

### Deploy order (when you decide to)
1. `git pull` in biomon (brings both submodule pointers).
2. Re-run `venv/bin/python -m scripts.backfill_module_access --dry-run`, then
   without the flag: rows created between the phases by the old code still have
   NULLs, and after the reads switch a NULL is resolved by role rather than by
   an explicit grant.
3. Reload gunicorn.
4. `/var/www/myproject` keeps its current submodule pointer, or takes the new
   one safely — the fallback covers it either way.

Not touched, deliberately: `admin_users_list.html` still lists a person's parks
without module badges, and `UserService.get_available_institutions` (which parks
a manager may hand out) is still module-blind. Both are administration views,
not data access.


## 2026-09-02 (verification) — Did anybody's access change, page by page?

Two levels, both read-only against the production database.

### 1. Every user, old rule vs new
`scratchpad/access_diff.py` compared, for all 72 accounts, what the OLD rule
allowed (a row = access in both modules, `can_export` = export in both) against
what the NEW one does.

* 35 accounts answer differently, **all in the same direction**: they lose PAM
  visibility for parks where they never had the right to verify sounds. 24 of
  them also lose PAM export.
* Nobody lost camera-trap access and nobody gained anything.
* Largest: `tonya.tarasova` (18 parks) and `marichkamartsiv` (17), both
  `analyst,ct_verifier`.
* The admin is unaffected (their access comes from the role, not from rows).

Worth stating plainly: before this change those 35 people could open the PAM
data of their parks (and 24 could export it) although they could not verify
sounds. Now they cannot. One tick in the new form gives it back.

### 2. Every page, old code vs new
A git worktree at the pre-phase-3 commit ran the same probe as the current tree,
against the same database: 73 institution-sensitive GET pages (all PAM pages
plus the camera-trap views that statically reference the access helpers) for
three identities that bracket the change — somebody who loses PAM, somebody who
keeps both modules, and an anonymous visitor.

**213 of 219 fingerprints identical.** All six differences belong to
`tonya.tarasova`, all on PAM endpoints:

| page | before | after |
|---|---|---|
| `/uk/pam/data-export` | 200, four institutions in the filter | 302 (no rights) |
| `/uk/api/pam/get-filters-data` | 6 institutions, 79 locations | 4 / 54 |
| `/uk/api/pam/get-trends-filters` | 6 / 79 | 4 / 54 |
| `/uk/api/pam/get-locations-map` | 37 points | 34 |
| `/uk/api/pam/locations-with-status` | 83 rows | empty list |
| `/uk/api/pam/data-preview` | **500** | 403 |

Zero render errors, zero differences for the user who keeps both modules, zero
for anonymous visitors.

### Side finding, fixed: a 500 that predated all of this
`/uk/api/pam/data-preview` (and `data-download`) answered 500 when called
without dates, for everybody including admins: the bounds are interpolated into
SQL, so a missing date reached PostgreSQL as `"None 00:00:00"`. Fixed in
shared-pam `4fe44ff` — `_require_export_date` validates and normalises, an
inverted range is refused too, and both endpoints answer 400 with the field
name. Verified against production data: admin and manager now get
`400 start_date is required (YYYY-MM-DD)`, a valid range still returns 200.
Tests: `tests/test_pam_export_date_validation.py` (16).

Full suite after everything: 1755 passed, 36 skipped.


## 2026-09-03 (phase 4) — The crutches are gone

Ends the migration begun on 02.09. **No behaviour changes**: this only deletes
the compatibility path that the earlier phases needed while both schemas were
live.

### What was removed
* `user_institutions.can_export` — dropped. The four per-module flags are the
  only truth, and nothing had read the legacy column since phase 3.
* The NULL fallback in `UserInstitution.module_flags()`. The four flags are
  `NOT NULL DEFAULT false` now, so "undecided" is no longer a state; the method
  answers straight from the columns. It still accepts (and ignores) `user`, so
  the callers in shared-ct / shared-pam needed no coordinated change.
* `UserService.module_access_from_legacy()` and the `selected_inst_ids` /
  `can_export_ids` parameters of `create_user` / `update_user`.
* `scripts/backfill_module_access.py` — it read `can_export` to compute the
  flags, so with that column gone it could only mislead. Its rule is preserved
  in this WORKLOG (phase 1) and in migration `a7413fc85d21`.

`User.export_institutions` (module-blind) stays: shared-ct and shared-pam ask
hosts for it when the host has no per-module methods, which is still the case
for `/var/www/myproject`. That fallback is the submodule's contract with older
hosts, not a leftover, and it now computes from `can_export_ct OR can_export_pam`.

### Migration `b93e7d21c604`
Two steps in one revision: `NOT NULL DEFAULT false` on the four flags, then
`DROP COLUMN can_export`. It refuses to run if any flag is still NULL, naming
the backfill in the error, so an unprepared database cannot be silently stripped
of access. The downgrade recreates `can_export` as
`can_export_ct OR can_export_pam`, which is exactly what it meant, so a rollback
is not lossy in any way the old code could notice.

**Deploy order is reversed here**: reload the app FIRST, then migrate. A worker
still holding the previous code SELECTs `can_export` on every user query, so
dropping the column under it would break that worker; the new code never
mentions the column.

### Tests
`tests/test_module_access_backfill.py` was split: the form cases moved to
`tests/test_module_access_form.py`, the backfill cases went with the script.
Every `UserInstitution(...)` construction across the suite lost the legacy
kwarg; a bare row now grants nothing, which is pinned by its own test.
Full suite: 1739 passed, 36 skipped.

### Side fix in shared-pam (`2d701c5`)
`get_occurrence_data` validated its dates *inside* the try, after opening the
connection, so a bad request took a database connection before being rejected,
and yesterday's 400 tests silently depended on a reachable `pam_db` (they failed
this morning with the SSH tunnel down). Validation moved to the top of the
function.


## 2026-09-03 (later) — Module badges in the user list

"Linked to a park" stopped being a useful sentence once access split per module,
so `/admin/users` now says what each grant actually covers. Every institution
badge carries a chip per granted module — `ФП` for camera traps, `ПАМ` for
sounds — and an arrow inside the chip when export is granted too. A legend line
above the table decodes them, because a chip nobody can read is noise.

The row now carries three institution lists: the module-blind one it always had
(`data-institution`) plus `data-inst-ct` and `data-inst-pam`. That is what lets
the new **Модуль** filter work honestly: with a module chosen, the institution
filter asks that module's list, so "Uzhanskyi + PAM" means "may work with its
sounds", not "is linked to it somehow". On production data: 70 users, 68 have
camera-trap access somewhere, 34 have PAM; picking one park narrows 21 users to
19 when PAM is also required.

Tests: `tests/test_admin_users_list_badges.py` (7) — one chip for a
camera-trap-only grant, the other for PAM-only, export marked on its own module,
both chips together, the per-module data attributes, the placeholder for a user
with no institutions, and the legend plus filter being present. Full suite: 1746
passed, 36 skipped.

### Reworked the same day, on the owner's suggestion
Two chips per park doubled the cell height for people with many parks. The colour
of the badge itself now carries the module set, which needs no extra elements:
**green** both modules, **blue** camera traps only, **orange** PAM only. Export
stays an arrow inside the badge, and when only one of two open modules exports
the arrow is labelled with that module, so the badge never overpromises. A user
with 29 parks went from 29 lines to 15 (two badges per line, 345 px cell).

Institution names in the badges and in the filter dropdown now follow the page
language, and so does their order: sorting by the Ukrainian name while showing
the English one reads as random. Jinja cannot sort by a method call, so
`user_list` prepares the per-user grant lists, the filter lists and an
`inst_label()` callable; the template's `namespace()` collector loop went away
with it. An institution with no English name falls back to Ukrainian.

Tests: `tests/test_admin_users_list_badges.py` grew to 15 — one colour per
module set, one badge per park, the bare and the labelled arrow, no arrow
without export, both languages for badges and for the filter, the fallback, the
display-order rule, the placeholder, the per-module data attributes and the
legend. Full suite: 1754 passed, 36 skipped.

### Legend split into two rows (same day, owner's observation)
On one line the export sample (`установа ↓`) read as a fourth colour in the
list. The legend is now two rows: the colour samples answer "which modules", the
arrow row answers "may they download". Pinned by a test that counts the rows and
checks the arrow is not in the colour row. The sentence lost its em dash while it
was being rewritten.

## 2026-09-03 (later) — Institution stats opened to every logged-in user

The camera-trap landing page linked the per-institution verification table only
for managers. The table itself was already access-scoped, so the role gate was
the only thing keeping ordinary users out of numbers about their own park.

`@role_required('manager')` is gone from `institution-stats`; `@login_required`
stays. Scoping got stricter in exchange. `get_institution_filter` returns
"public locations OR locations of my institutions", which for a one-park user
would have pulled in every public location in the system and, through the
many-to-many `location_institutions`, a row for each institution owning one.
A non-admin with institutions is now pinned to exactly those: the same ids are
passed as `selected_inst_id` (limiting the locations that feed the totals) and
as the new `restrict_inst_ids` argument of `query_institution_stats` /
`query_institution_series_counts` (limiting the rows of the table). Access to
one institution gives one row, ten give ten. An admin passes `None` and stays
unrestricted; a user with no institution keeps the public-only scope.

The card moved out of the manager-only "Work" section into "Analytics", where it
renders for `current_user.is_authenticated`, and a contributors card sits next to
it. Contributors is a public page, so its card has no gate. Both titles already
existed in the catalog, so the i18n cycle produced only line-reference churn.

Tests: `tests/test_ct_institution_stats_access.py`, 13 cases — anonymous
redirect, 200 for a plain verifier / an institution-less viewer / an admin, the
captured `restrict_inst_ids` per user kind, the filter count on the grouped query
with and without the pin, and the two cards on the hub (institution stats hidden
from anonymous, contributors visible, the two adjacent).

## 2026-09-03 (later still) — /identify on a phone: filter bar and action buttons

Two leftovers from yesterday's reading-order fix, both reported from a phone
screenshot.

**Ragged filter bar.** Three labelled selects of different widths wrapped
however they fitted: "Регіон / Установа:" sat above its field, "🤖 AI вид:"
beside the previous field, "Сортування:" above again. The labels were what made
the rows ragged, and the scope label bought little — the field said
"Всі доступні", which on its own says nothing. Below 992px the external labels
are hidden and each select takes a full row, so the three read as one column.
The meaning moves into the placeholder option: "Всі доступні установи",
"Будь-який AI вид". Sorting gets no placeholder text, its options name it.

Both wordings are rendered on the element as `data-mobile-placeholder` /
`data-desktop-placeholder`, and a `matchMedia('(max-width: 992px)')` swap writes
the right one into the empty-value option. Stateless on purpose: the AI select
is rebuilt from scratch by `refreshAiSpeciesList()` on every scope change, so
the swap has to be re-runnable, and it is called again at the end of that
rebuild. Desktop keeps the labels, as asked.

**Action buttons.** They were last in the stacked order, below tags and comment,
so submitting meant scrolling to the bottom of the page. They now come second,
directly under the photo and above the count / favourite panel. Because they are
now on the way to the species list, the mobile `flex-direction: column` on
`.main-buttons` was wrong — three full-width bars would push the lists off the
screen. One row instead: Надіслати and Пропустити share the width, 🚩 keeps its
icon width.

Not verified in a browser: /identify needs a login and the prod DB tunnel. The
checks are static — which `order` value each block gets, which mobile rules
exist, which attributes the template renders.

Tests: `tests/test_ct_identify_mobile_order.py` grew from 9 to 16 — the expected
order was updated for the buttons, plus label hiding, full-row selects, the
button row, both placeholder attributes, the breakpoint matching the CSS, the
re-apply after the AI rebuild, and the sort select having no placeholder.

## 2026-09-04 — PAM sample-upload: seasonal window and a confidence band

Step 3 of `/<lang>/pam/verification/sample-upload` ("Параметри вибірки та
нарізки") gained three filters. All in the `shared-pam` submodule
(`2c7c307`, README fix `8627047`).

**Max. confidence.** Completes the pair with the existing minimum, so a run can
target a band (0.3-0.6) rather than everything above a floor. A value of 1, or a
blank field, is sent as `null` and adds no clause at all.

**Month from / month to.** A date range was the first idea and was rejected mid-
task: the operator's actual need is phenological, "every February to April on
record", which no contiguous span can express. So the window is a month pair
that is deliberately year-agnostic, and the year is a separate filter. A `from`
month later than the `to` month (November, February) is not an error but a
season crossing New Year, and becomes `OR` in SQL rather than `BETWEEN`. A full
January-December window is dropped before it reaches SQL, since it filters
nothing.

**Year from / year to.** Inclusive, defaulting to the oldest recording in the
database through the current year. Written as timestamp comparisons
(`>= make_date(year_start,1,1)`, `< make_date(year_end,1,1) + 1 year`) rather
than `EXTRACT(YEAR ...)`, so the `datetime_start` index still applies. That
matters because it bounds the scan the month filter's unavoidable
`EXTRACT(MONTH ...)` runs over.

**Caching the floor.** `get_earliest_recording_year()` caches for 24 h in
process: a `MIN()` over every recording is not worth paying per page render, and
the floor only moves when someone imports older material. An empty table, a
nonsense timestamp (floor 1990) or a DB error all degrade to the current year
rather than a broken page.

`build_sampling_query()` takes the filters as *shape* switches
(`with_conf_max`, `month_mode`, `with_year_range`) rather than values — values
stay bound params, and a query carries no clause the caller did not ask for. The
`month_mode` decision (`range` vs `wrap`) is made in `run_stratified_sample()`
from the values it holds.

**Validation.** Half a range (one month bound, one year bound) answers 400
rather than being guessed at, an inverted year range or confidence band answers
400, and months outside 1-12 answer 400. An inverted *month* pair is explicitly
legal. The client checks the two orderings before the round trip.

**i18n gotcha worth remembering.** `pybabel update` fuzzy-matched the new month
names against the weather columns: "Квітень" came back as "Wind", "Листопад" as
"Precip.", "Макс. конфіденс" as "Min. confidence". Step 4 of the documented
cycle compiles with `-f`, so those would have shipped. All 15 fuzzy entries were
corrected by hand and the flags cleared; the submodule README now says to read
every guess before clearing it, and `extract` no longer carries the `-D pam`
that made step 1 of those instructions fail.

Tests: `tests/test_pam_sample_window_filters.py`, 42 new cases (SQL shape per
filter and combined, value-to-shape decisions, the year cache including
staleness and failure paths, the endpoint's validation matrix, and the English
page rendering "April" / "November" rather than the fuzzy guesses). Full suite
1816 passed, 36 skipped.

Not deployed, as asked.

## 2026-09-07 — SEO follow-up: the 17.08 crawl control worked; stage 2 stays off

Scheduled three-week re-check of the Search Console coverage export
(`biomon.app-Coverage-2026-09-07.xlsx`) against the fixes deployed 17.08
(`c2de6dd`). Analysis only — **no code changed**. Full write-up:
`C:/Temp/seo-coverage-check-2026-09-07.md`.

### Result
"Not indexed" went 43 → 55, but the whole increase sits in reasons we created
on purpose: excluded-by-noindex 30 → 38 (the new `X-Robots-Tag`) and
blocked-by-robots 0 → 3 (the new `Disallow` rules). The two Google-side
crawl-bloat reasons — "crawled/discovered – currently not indexed", the pair
that reached 55 847 on the sibling property — are flat at 1 and 3. The URL
space is no longer growing.

Indexed dropped 22 (18.08) → 19 (22.08) → 17 (29.08): the CT/PAM dashboards are
leaving the index, which is exactly what the `noindex` header was for.

Verified live today: `www.biomon.app/uk/` → 301; `robots.txt` carries all the
17.08 rules with the stage-2 block still commented; `sitemap.xml` lists 12
`<loc>` (6 endpoints × en/uk).

### Decision: robots stage 2 still NOT enabled
The gate was "enable once Search Console shows them dropping". They are
dropping, but the drop is unfinished — 17 indexed against 12 sitemap URLs means
5 dashboard URLs are still in the index, and a `Disallow` now would hide their
`noindex` from Googlebot and freeze precisely those 5. Enable when indexed
reaches ~12 (indexed == sitemap count); ~2–3 weeks at the current rate.

### Not fixed, no code available for it
"Google chose a different canonical" is still 5. The cause (www serving a
second copy) is gone, Google has not re-processed the URLs. Clears on its own
or via URL Inspection.

### The actual ceiling (audit F7, still open for the owner)
Impressions are unchanged at ~1–2/day. With 12 indexable URLs, half of them
short hubs (`/about`, `/contacts`, `/register`), that is the correct number, not
a defect. No further robots/meta/hreflang work moves it. The open question is
which biomon pages are *content* rather than tooling and so belong in
`PUBLIC_ENDPOINTS` — or, if the answer is "none, biomon is a tool", that the
coverage numbers are already at their ceiling.

---

## 2026-09-08 — Verifier expertise page (`/camera-traps/expertise`)

New admin-only page in the camera-trap module (code lives in the `shared-ct`
submodule): how often a verifier's call matched the final decision of a series.

### What it measures

Only series with `status IN ('completed','archived')`. The final species comes
from the canonical consensus rule already shared with analytics and export
(`_observation_consensus_species`, the `ObservationConsensus` CTE): most distinct
voters wins, ties broken by the largest reported quantity. No second rule was
invented — a page disagreeing with the export about what a series "is" would be
worse than no page.

Votes are read per series, not per photo. Identifications are stored per photo,
but both writers (`submit_identification`, `verification_import`) put one species
on every photo of a series, and the identification queue never re-shows a series
to someone who already voted, so `GROUP BY observation_id, user_id, species_id`
yields exactly one row per person per series. Verified on production: 0 series
where a user holds two different species.

### Why leave-one-out is the primary figure

Probed production before writing code (`scratchpad/expertise_probe.py`).
`MIN_IDENTIFICATIONS` is 2, and the distribution of voters per finished series is
1 → 848, **2 → 31884**, 3 → 1474, 4+ → 380; 32855 of 34586 series are unanimous.
So in ~92% of cases the person being graded is half of the decision they are
graded against, and plain agreement is inflated by construction (it read 98–100%
for nearly everyone).

LOO recomputes the decision without the evaluated person's vote. Series whose
remainder has no winner (a tie, or nobody else voted) leave that person's LOO
denominator rather than being guessed at. With two voters this reduces to "did
the other person independently say the same", which is the honest question.
Effect on real data: Шеверя 98.2 → 97.6, Дацко 94.0 → 94.0, and per species the
signal finally separates (Козуля 97.5, Сойка 65.1).

Only 25 finished series with 3+ voters have a top-count tie, so the
quantity tiebreak is nearly never load-bearing.

### Service categories — the bug the live probe caught

First implementation dropped `species_id < 0` votes outright. That silently
erased the commonest real disagreement ("one said roe, one said empty frame")
and pushed everyone back up to ~99.8%. Corrected semantics: service-category
votes still take part in deciding a series and still count as a miss on the
animal's row; what is excluded is a *series whose final answer is a service
category* (nobody should be graded on agreeing a frame is empty) and any
row keyed by such a category. `NULL` species ("Other") is always dropped.

### Date filters — two independent axes

The first version filtered on verification time only, and it read as a broken
control: `min`/`max` on the inputs made the browser refuse anything before
20.08.2025. That bound is real but it is the start of *verification activity on
the site*, while the photo record goes back to 2020 (and three series carry a
1900 EXIF date). Filtering an expertise page on one axis while the whole rest of
biomon — dashboard, trends, daily activity, heatmap, export — filters on capture
time is a trap: "2024" would silently mean two different things on two pages.

So the page now has both, independent, each defaulting to its own oldest entry
through today:

- **capture time** (`Observation.series_start_time`) selects which SERIES enter
  the sample — in or out as a whole, so the decision keeps every vote the series
  ever had. Answers "how reliable is the 2023 material I am about to analyse";
- **verification time** (`Identification.created_at`) selects which VOTES are
  graded. Answers "how was this person working last month".

Neither ever changes how a series was decided. The bounds of both come from one
cached query (`get_expertise_date_ranges`, 6-hour in-process cache) and are shown
as hints under the fields; the inputs themselves are uncapped.

### Two modes

`mode=users` (default) rows are verifiers, narrowed optionally by species;
`mode=species` rows are species, narrowed optionally by one verifier. Both are
marginals of one confusion matrix, produced in a single pass: recall keyed by the
series' final species, precision keyed by the species the vote named.

### Files

- `app/camera_traps/routes.py` — `get_expertise_date_range`, `fetch_expertise_votes`,
  `final_species`, `loo_species`, `wilson_interval`, `compute_expertise_stats`,
  `build_expertise_rows`, route `expertise`;
- `app/camera_traps/templates/expertise.html` — table, filters, mode switch,
  metric glossary (collapsible block plus `title` tooltips on the headers);
- `app/camera_traps/templates/overview.html` — hub card in the admin section;
- `tests/test_ct_expertise.py` — 58 tests (helpers, LOO edge cases, date window,
  service categories, both modes, Wilson, row building, access, hub card);
- CT translation catalogs updated (`pybabel update` fuzzy-matched several new
  strings to unrelated old ones — "Експертність верифікаторів" → "Choose a
  verifier"; the fill script now overwrites unconditionally and clears fuzzy).

Full suite: 1875 passed, 36 skipped.

### Two defects the unit tests could not have caught

Both surfaced only when the page was rendered against production data
(`scratchpad/render_check.py` — a test client with an admin session, GET only).

1. **timestamptz vs naive bounds.** `identifications.created_at` comes back
   timezone-aware; the window bounds are built from plain dates. The comparison
   raised TypeError, the route swallowed it, and every request produced an empty
   table with a flash. Fixed by normalising the vote timestamp; two tests added.
   The pre-code probe missed it because it bypassed the route.

2. **Ordering by the share put noise on top.** Six series at 100% outranked
   eleven thousand at 97.5%. Rows are now ordered by the LOWER bound of the LOO
   interval; the share stays the headline column and header clicks still sort by
   anything.

### Open

Not yet decided whether the 848 single-vote finished series should be excluded
from the raw column as well (they carry no LOO value at all).

## 2026-09-10 — Camera-trap series that never load a photo: full DB↔disk audit

### Report from the field
A verifier hit series on /identify whose images stay blank. Example payload:
observation 124468, location `2025_Summer_Drevlianskyi NR_0403`, six photos,
all `thumbnail_url`s returning nothing. The DB rows looked perfectly normal,
which is why the report read like "orphan records in the database".

### What was actually compared
Prod `ct_db` over the SSH tunnel against a full listing of the photo volume
(`find thumbnails -maxdepth 1 -type f -printf '%s %f\n'`, 632 963 files) —
every one of the 809 935 photo rows that has an observation.

- Observations with zero photo rows: **0**. Nothing is orphaned in the DB sense.
- Thumbnail files with no DB row: **0**. Nothing is orphaned on disk either.
- Photo rows whose file is missing or empty: **180 381**, split cleanly in two:

| group | rows | verdict |
|---|---|---|
| `status='archived'`, file gone | 176 954 | expected — `archive_old_observations` deletes files on purpose |
| `status='pending'`, no usable image | **3 427** | the bug |

### The 3 427
3 409 have a **zero-byte** thumbnail, 18 have none at all. File mtimes match
the upload minute exactly, so the files were born empty — not truncated later.
Every one of them was uploaded on **2026-07-02** (1 863) or **2026-07-08**
(1 564), across 14 batches, i.e. the disk-full incident window. The raw
originals were never written, and routine cleanup has long since removed the
raws that did exist (the raw directory now holds 64 files in total). No
duplicate upload of the same location+filename+timestamp exists anywhere in
the DB, so **the pixels are unrecoverable**.

Affected: **2 150 observations**, of which 2 143 have no viewable photo at all
and 7 keep some good frames. Attached to the broken photos: **1 444 human
identifications** (users 29 and 57; on the fully-broken series the labels are
mostly Пусто/Людина but also Козуля, Рись, Ведмідь — recorded on 2026-07-08,
the upload day) and **3 409 AI predictions**, all of them `empty` with score 1.0,
which is simply what the classifier returns for a 0-byte file. Both sets are
worthless and both currently feed the dashboards.

### Why the admin "Очистити невдалі завантаження та сироти" finds nothing
`cleanup._execute_cleanup` deletes photos matching `status='uploaded' AND
observation_id IS NULL`, plus files on disk absent from `photos`. These rows
are `status='pending'`, they *do* have an observation, and their filenames *are*
in the DB. Every criterion misses them by design. This is a different class of
damage and needs its own pass.

### Recurrence
The guard is in place: `_verify_files_on_disk()` in `utils.py:287` raises
before the Photo row is committed if a written file is missing or zero bytes
(added 2026-07-09, deployed — verified in `/var/www/biomon`). It covers the
fast-upload path too, since `fast_upload.py` only groups series and reuses the
same `process_single_photo`. The photo volume is at 94 % (11 GB free), so the
underlying pressure has not gone away.

### Tooling
`scripts/audit_broken_ct_photos.py` — report by default, `--delete` to repair.
Runs on the server against the real volume, or from a workstation with
`--manifest` (a `find -printf` listing copied over) plus the tunnel. `--delete`
removes identifications, their behaviours, AI predictions (photo- and
series-level), the photo rows, the empty files, and the fully-broken
observations; partially-broken observations survive with a corrected
`photo_count`.

### Open
Deletion not executed — it discards 1 444 human identifications and awaits the
user's go-ahead. CT analytics need recalculating afterwards.

## 2026-09-10 — Restoring the lost thumbnails from the parks' originals

The rows survived the 2026-07 disk-full incident intact; only the JPEGs died.
So the repair is file-level: keep every row, every `system_filename` and every
timestamp, and put the right pixels back under the name the DB already expects.
`scripts/restore_broken_ct_photos.py` matches and renders,
`deploy/install_restored_thumbs.py` installs on the server.

### Matching rule
A source frame is bound to a row only when its basename equals
`original_filename` AND its EXIF DateTimeOriginal — sub-seconds included, read
through the uploader's own `extract_datetime_from_exif` — equals `captured_at`
to the microsecond. Everything else can only reject:

- **folder ↔ location bijection.** `camera_folder()` collapses DCIM buckets
  (`100CUDDY`, bare `DCIM`) and dated dumps (`01_01_25`) onto the camera
  directory, so `Остріцьке ПНДВ/1904` stays distinct from `Колочавське ПНДВ/1901`.
  If one folder fed two locations, or one location two folders, every row
  involved is refused. This is the "не наплутати парки" guarantee.
- **whole series only.** A series is restored only if all of its broken photos
  matched; half a series silently changes what the verifier sees. `--partial`
  overrides.
- **no source file may serve two rows.**

### Thumbnail generation
PIL `thumbnail()` to `THUMBNAIL_SIZE` (960), JPEG quality 85, EXIF block copied
over. The fast-upload path normally stores the browser-compressed file, which
keeps EXIF, so this is what the healthy neighbours look like: a reference file
pulled from the server is 960×739, 141 812 B, 638 B of EXIF; the 701 rebuilt
files are 960×739/742, median 93 725 B, EXIF on all of them.

### Dry run, 2026-09-10 (download still in progress)
5 118 JPEGs available so far → **701 photos in 447 series matched, 0 ambiguous,
0 refused**. Three locations come back whole:

| location | restored | still broken |
|---|---|---|
| Cheremoskyi NNP 1601 | 273 | 0 |
| Cheremoskyi NNP 1604 | 218 | 0 |
| Karpatskyi NNP 1820 | 210 | 0 |

Independent confirmation that nothing is crossed: the coordinate prefix baked
into each `system_filename` matches the location's own lat/lon
(47_74847_24_98064 = 1601, 47_75466_24_96464 = 1604, 48_19905_24_58592 = 1820),
and the first restored frame is the setup shot with "1601" on the whiteboard,
"11.28.2024 15.54" written on it, and the camera's own stamp reading
`11/28/2024 3:53 PM 1601` — against a DB row saying location 1601,
`captured_at` 2024-11-28 15:53:48.

Synevyr's export so far holds cameras 1901/1902/1904/1908/1911, none of which
is 1907 or 1916, so its 596 broken photos have simply not arrived yet. Same for
Verkhovynskyi, Vyzhnytskyi and Drevlianskyi. Rerun as the download proceeds;
the script is idempotent and re-matches from scratch every time.

### What the restored series carry
699 stale AI predictions (all `empty`/1.0 — what the classifier returns for a
0-byte file). `--requeue-ai` deletes them, and since the worker picks
observations having no prediction, the series get classified against the real
image. The 321 blind human identifications on these photos (176 Пусто,
104 Людина, and notably 6 Рись, 3 Ведмідь бурий, 12 Олень) are deliberately
left in place: once the image is back they become checkable, which is better
than deleting them unseen.

### Safety of the install step
`install_restored_thumbs.py` refuses a file whose name is unknown to the DB,
refuses an empty source, and never overwrites a target that is already
non-empty. It copies to `<name>.incoming` and renames into place, so a failure
mid-copy cannot create the very 0-byte file this whole exercise is about.
Owner/mode are set to yura:www-data 0644.

### Open
Nothing installed on prod yet — dry run only, awaiting the user's go-ahead and
the rest of the download. The 2 726 photos with no original yet remain
candidates for `audit_broken_ct_photos.py --delete` if their originals never
turn up.

### Installed on production, 2026-09-10

The Nextcloud download had meanwhile reached 7 636 JPEGs, so the rerun matched
**1 297 photos in 1 006 series** — still 0 ambiguous, 0 refused, every touched
series fully covered. Five locations came back whole:

| location | restored | still broken |
|---|---|---|
| Cheremoskyi NNP 1601 | 273 | 0 |
| Cheremoskyi NNP 1604 | 218 | 0 |
| Karpatskyi NNP 1820 | 210 | 0 |
| Synevyr NNP 1907 | 514 | 0 |
| Synevyr NNP 1916 | 82 | 0 |

Coordinate prefixes in the `system_filename`s agree with the locations' lat/lon
for all five, count for count. 136 MB shipped as a tarball, installed with
`install_restored_thumbs.py --apply` (run from a throwaway copy under
`scripts/` so prod's git checkout, still at 16a96c5, was not disturbed;
removed afterwards). **1 297 installed, 0 failed.** Re-audit against a fresh
disk listing: zero-byte thumbnails 3 409 → 2 114, broken rows 3 427 → 2 130,
affected series 2 150 → 1 144. Free space unchanged at 11 GB.

One thing worth knowing for later matching: the camera unit's own ID stamp is
not authoritative. Synevyr 1916's pre-deployment test shot (indoors,
25.10.2024) is stamped `1907` because the ranger had not yet reset the unit
label; the same camera's field frames from February stamp `ID:1916`. The
folder name and the EXIF timestamp are the reliable keys, which is what the
matcher uses.

### Still open
2 130 photos in 1 144 series remain broken — Verkhovynskyi (6 locations),
Vyzhnytskyi (2), Drevlianskyi 0403. Their originals had not downloaded yet.
The 2 114 stale `empty`/1.0 AI predictions on the restored photos were NOT
deleted: `--requeue-ai` was left off, so the restored series still carry the
classifier's verdict on a 0-byte file until that is run.

## 2026-09-10 — PAM: simultaneous detections page (co-occurrence)

### Request
Port the desktop prototype `C:/Users/IuriiStrus/Desktop/Одночасні детекції` into
the PAM module as another analytics page: everything the CLI took as a flag
becomes a form control with a sensible default, the map becomes a web map, the
rest follows the other PAM analytics pages. Admin-only for now (page and hub
card), and nothing computes until a button is pressed.

### What the analysis says
If one species is detected at N sufficiently separated locations inside one
short time window, at least N individuals were calling in that window. That is
a LOWER BOUND on simultaneously calling individuals, not an abundance estimate,
and it says nothing about silent individuals. Two parameters decide the answer:
the minimum distance (pseudo-replication: one loud bird heard by two nearby
recorders looks like two) and the score threshold (a false positive at two
distant points in the same minute fabricates a "simultaneous pair").

### What was built
* `app/pam/cooccurrence.py` (submodule shared-pam) — the whole numeric core:
  window SQL via `date_bin`, UTM projection, the three spacing methods, the
  window-width sweep, pairwise minimum co-occurrence window. Flask-free apart
  from taking an open SQLAlchemy connection, so it unit-tests without an app
  context. `plots.py` from the prototype was not ported: Plotly and Leaflet
  replace matplotlib.
* `app/pam/templates/pam_cooccurrence.html` — filter panel, four KPI tiles,
  histogram, a two-mode Leaflet map, sweep panels.
* `routes.py` — `GET /<lang>/pam/cooccurrence` (login + admin) plus
  `POST /api/pam/cooccurrence/run`, `POST .../sweep`, `GET .../export`.
* Card in `pam_home.html` under `{% if is_admin %}`.
* `tests/test_pam_cooccurrence.py` — 32 tests.

### Decisions
**Raw score, not a precision target.** The prototype's best feature is inverting
the logistic precision fit stored in `evaluation` (`precision(c) =
sigmoid(b0 + b1*c)`, so the score for a wanted precision is
`(logit(p) - b0) / b1`), which makes thresholds comparable across species. On
request this page ships with a plain raw-score slider instead, and the
inversion, plus the prototype's width-against-precision curves, is left as the
next step. Fewer moving parts in the first version.

**Synchronous, no threading or Celery.** Measured on the dev database:
`Glaucidium passerinum` over the whole record (6 692 detections above 0.8644,
85 locations) takes about a second for the main pass and 1.1 s for a 60-width
sweep. Limits enforced server-side instead of a job queue: 30 s
`statement_timeout` (`SET LOCAL`, so the pooled connection goes back
unchanged), `MAX_DB_PASSES` 12, `SWEEP_MAX_EVENTS` 20 000, `SWEEP_MAX_WIDTHS`
120. The sweep limit is far below the prototype's 400 000 because its cost is
(events × widths) in Python and nobody waits on a script.

**Nothing computes on page load.** Opening the page runs only the species list,
the period bounds, and the shared `/api/pam/get-filters-data` cascade. Same
shape as the other PAM analytics pages.

**`--location-like` dropped.** In the prototype an ILIKE pattern was the escape
hatch for a region, because `pam_db` has no region attribute and
`locations.state_province` holds a single value (`Lviv Oblast`). In a UI that
would be a box where the user types SQL-ish text and cannot predict the result,
so institution, biotope and location multi-selects replace it.

**Half-distance circles kept on the map.** Each counted point carries a circle
of half the minimum spacing, so the rule holds exactly when no two circles
overlap. It is the one visual check that the method is being applied, and it
survived the move from matplotlib to Leaflet.

### Two bugs found while wiring it up
1. `text()` cannot carry a `:param::type` cast — it reads the `::` as another
   parameter and Postgres gets a literal `:biotope_ids`. Every cast is now
   `CAST(:x AS type)`, and the two optional location predicates are spliced in
   only when the filter is set, so no typed NULL is needed.
2. The two POST endpoints go through `CSRFProtect`, so the page's `fetch` calls
   needed `X-CSRFToken`. Without it every calculation returned a bare 400 whose
   body was not even JSON. Found by driving the endpoints through the test
   client with the token taken out of the rendered page, the way the browser
   does.

### Verification
* Cross-check against the prototype on the same parameters (whole record,
  1-minute windows, 1000 m, score ≥ 0.8644): 6 692 detections, peak window
  `2025-05-08 20:17:00 UTC`, maximum 3 well-separated locations, distribution
  1→1 671, 2→22, 3→1. Identical to the prototype's outputs.
* Sweep: the bound first reaches 2 at a 10 s width and 3 at 40 s; 43
  co-detecting pairs at least 1000 m apart within 600 s.
* Endpoints driven end-to-end as a logged-in admin: page 200, `/run` 200,
  `/sweep` 200, export a valid ZIP; bad species, non-whitelisted score column,
  reversed period and an over-long sweep all return 400 with a readable
  message.
* Full suite: 1930 passed, 44 skipped. Note `TestNoInlineStyles` forbids
  `<style>` blocks in PAM templates, so the page's CSS lives in
  `pam_style.css` (with dark-theme overrides).
* i18n: the full four-step cycle; 91 new English strings, no fuzzy left on this
  page, uk untouched (msgid is already Ukrainian).

### State and next steps
Working locally, not committed and not deployed at the user's request. Next, in
order of value: the threshold from the logistic precision fit (a precision
target instead of a raw score) with the width-against-precision curves; effort
normalisation (divide by the number of locations actually recording in each
window, derivable from `recordings`); a real region attribute in `pam_db` so
region is selectable without leaning on institution names.

## 2026-09-10 — Cleanup gains a fourth category: series with no images

The admin tool "Очистити невдалі завантаження та сироти" found nothing during
the whole investigation, and that was correct behaviour rather than a bug: its
three categories all describe rows with NO observation (stale batches,
stranded photos, orphan files). The 2026-07 damage is the opposite shape — the
row has a series, a batch, a timestamp, and no pixels. That is why it stayed
invisible for two months.

`cleanup.py` now reports **category D: broken photos** — a photo that belongs
to a series and whose thumbnail is missing or 0 bytes. Archived photos are
excluded (archiving deletes files on purpose, 176 954 of them), and photos
with no observation stay in category B, so nothing is double-counted.

### Reported, never deleted
Execute does not touch category D, and the UI gives it no button. The reason
is today's evidence: 1 297 of these rows were repairable from the parks'
originals, and deleting a row also discards the human identifications attached
to it. The report therefore states what would be lost — series count,
identifications, AI predictions — and leaves the decision to a person. The
repair is `scripts/restore_broken_ct_photos.py`; the deletion, when a location
is given up on, is `scripts/audit_broken_ct_photos.py --delete`.

### Cost
The analyze already walked raw/ and thumbnails/ and already read every
`system_filename`. Both were reworked to serve the two categories at once: one
`os.scandir` pass now fills both the orphan test and a name→size map, and the
`photos` pass is streamed with `yield_per(10000)` instead of `fetchall`, which
matters because the table is ~800k rows and this runs inside a gunicorn
worker. Measured on production: **5.4 s** for the whole analyze.

### Verified on production
Deployed (biomon 2cd7435, shared-ct f7d8028) and reloaded with `kill -HUP` on
the gunicorn master (the unit runs as yura; `systemctl reload` needs a
password). The in-process report agrees with the standalone audit exactly:

```
broken_photos_count            2130
broken_photos_zero_byte        2114
broken_photos_missing            16
broken_series_count            1144
broken_identifications_count   1075
broken_predictions_count       2114
```

with the nine remaining locations listed and the five restored ones correctly
absent. Tests: 27 in `test_camera_traps_cleanup.py`, 8 of them new for
category D, run against a throwaway schema in ct_db (`CT_TEST_DATABASE_URI`);
no schema left behind. i18n cycle run for the `camera_traps` domain — 11
strings translated, `-f` compile, checked by loading the compiled .mo.

Note for future deploys: prod had been one commit behind, so this pull also
shipped c3b2fb6 (two date filters on the expertise page).

### Second restore pass, 2026-09-10

The Nextcloud sync had reached 12 536 JPEGs, so Verkhovynskyi and Vyzhnytskyi
arrived. Matched **1 618 photos in 1 063 series**, again 0 ambiguous and 0
refused, and all eight of their locations came back whole:

| location | restored |
|---|---|
| Verkhovynskyi NNP PER3 | 356 |
| Verkhovynskyi NNP PER1 | 300 |
| Vyzhnytskyi NNP 2201 | 269 |
| Verkhovynskyi NNP 2108 | 246 |
| Verkhovynskyi NNP PRK2 | 203 |
| Verkhovynskyi NNP PER2 | 135 |
| Vyzhnytskyi NNP 22110 | 106 |
| Verkhovynskyi NNP PRK3 | 3 |

Verkhovynskyi is the case the coordinate cross-check was built for: its camera
folders carry forestry names, not camera codes ("Чивчинське 2" → 2108,
"Перкалабське 2" → PER1), so the folder tells you nothing you can eyeball.
The `system_filename` coordinate prefixes match the locations' lat/lon count
for count on all eight, and a spot-checked frame from "Чивчинське 2" carries
the camera stamp `21 08` with the timestamp `11/16/2024 12:06 PM`, against a
row saying location 2108 and `captured_at` 2024-11-16 12:06:04.

Installed with `--apply`: **1 618 of 1 618, 0 failed.** The in-app diagnostic
now reports:

```
broken_photos_count            512
broken_photos_zero_byte        506
broken_photos_missing            6
broken_series_count             81
broken_identifications_count   506
broken_predictions_count       506
```

Running total: 2 915 of the original 3 427 photos restored, 13 of 14 locations
clear. Only Drevlianskyi NR 0403 remains (512 photos, 81 series) — its export
lives under a separate `Ukraine - Polissia` branch that began downloading
during this pass, and its filenames (IMG_0003.JPG …) do line up with the DB,
so a further pass should finish it.

### Drevlianskyi 0403 is a different problem: a duplicate re-upload

The third pass, with 13 514 source JPEGs including the newly-arrived
`Ukraine - Polissia` branch, matched **nothing** for 0403 — every source file
was rejected on the name test. The reason turned out to be informative rather
than a defect.

The park's card holds zero-padded names (`IMG_0001.JPG` …). The 512 broken
rows carry unpadded ones (`IMG_6.JPG`, `IMG_54.JPG`, `IMG_380.JPG`), and they
all belong to a single batch, `02847c73`, from the disk-full evening of
2026-07-08. The location's real upload is batch `cca991a1`: 44 619 photos,
all healthy, padded names.

So 0403 was uploaded twice. `process_single_photo` keys its duplicate check on
(location, captured_at, original_filename), and a renamed file is not a
duplicate by that key, so the second pass created fresh rows and fresh series
for moments that already existed.

Checked frame by frame: the 512 broken photos fall on 198 distinct capture
seconds, and at **every one of those seconds the healthy batch already holds
at least as many frames** (548 healthy against 512 broken). Nothing visual is
missing from 0403 — the same moments are viewable in series 74xxx while the
broken series 124xxx are empty shells beside them.

Restoring these would therefore be the wrong move: it would resurrect 81
duplicate series and double-count 198 capture events in every dashboard that
counts series. The right move is deletion — the one case so far where
`audit_broken_ct_photos.py --delete` is clearly correct rather than merely
tempting. Not executed; waiting on the user.

### Running total
2 915 of 3 427 restored, 13 of 14 locations clear. The remaining 512 are the
0403 duplicates described above.

## 2026-09-10 — Reclassifying the restored series

The 2 915 restored photos carried 2 909 DeepFaune predictions produced from
0-byte files: 2 903 `empty` and 6 `human`, all at score 1.0. Deleting them is
the whole requeue, because `pick_pending_observations` takes pending
observations that have no prediction from the active model.

Deleted **per observation, not per photo** (2 069 series). DeepFaune is
sequence-aware, so a prediction derived from a partial sequence is not worth
keeping once the rest of the frames are back — that matters for the seven
series that had a mix of healthy and broken frames.

The worker needs no manual enqueue: cron runs `run-batch.sh` every 30 min
between 03:00 and 20:00 and every 20 min at night, 200 series per run, and it
had been idle ("SQL returned 0 candidate observations"). One batch was kicked
off by hand to confirm the path end to end.

First 16 series came back as `human` 20, `vehicle` 10, `undefined` 6,
`empty` 4 — against the uniform `empty`/1.0 they carried before. That is the
clearest possible confirmation that the classifier is now reading real pixels.
At 200 series per run the remaining ~2 050 need roughly half a day of cron.

### Drevlianskyi 0403 — do not expect the sync to fix it
Worth restating, because it looks like a sync-progress problem and is not.
The park's card carries zero-padded filenames; the 512 broken rows carry
unpadded ones from a renamed second upload. No amount of further downloading
will produce a file named `IMG_6.JPG`, because that name never existed on the
card. The frames themselves are already on the site, in the healthy batch
`cca991a1`. A further pass costs nothing and will be run when the download
completes, but the expected outcome is 0 matches again, and the correct fix
stays deletion.

## 2026-09-10 (later) — co-occurrence page: six requested refinements

All six on the first review of the page above. Still local, still not committed.

1. **Ecoregion filter.** Ecoregions are not in pam_db: they are
   `institutions.ecoregion_uk` in the host database, the same column the
   camera-traps scope picker reads. Rather than copy the CT combined
   `institution:/ecoregion:` select, the page keeps two controls and treats
   them as a **union**, which is what "as an institution, or a region" reads
   as. `_cooc_ecoregions` builds the options (admin sees all, others only
   their PAM institutions), `_cooc_institution_ids` expands the pick, and each
   `<option>` carries `data-institutions` so the biotope/location cascade
   narrows client-side exactly as the query will. Verified on the dev data:
   Розточчя 85 → 64 locations, Карпати → 19 locations and zero detections for
   *Glaucidium passerinum*.
2. **Human verification made visible.** The window query now joins
   `detection_verification_map` (keyed on the authoritative
   `segments.detection_id`; no filename or datetime heuristics) plus
   `segments.positive_verifications`, and `verification_level` grades each
   (window, location): 2 for consensus or two positive votes, 1 for a single
   positive vote, 0 for unlistened, -1 for people rejecting it. Map colours
   follow the module palette (`#1b7a1b` / `#8bd68b` / `#2c7fb8` / `#b30000`),
   so red now always means "a person said no" — a location suppressed by the
   spacing rule became dashed **grey**, freeing red for that meaning. New KPI
   tile and a sortable "Верифік." column; 205 of 1 694 windows carry human
   evidence on the reference run.

   The ranking change needed a correction on the first pass. Sorting purely
   verified-first pushed the three-location peak window off a top-50 list full
   of single-location verified windows, so the map opened on a one-location
   window. Fixed: the slice is the **union** of the verification-ranked head
   and the count-ranked head, presented verified-first, and `peak_window`
   remains a property of the bound (max `n_counted`), not of the list order.

   Counting itself is deliberately untouched: a rejected detection still
   occupies its window and is only labelled. Dropping consensus-rejected
   detections from the bound is a real improvement but a separate decision,
   now first in the README's next steps.
3. **Season window.** A (month, day) range that ignores the year, so the same
   calendar stretch pools across every year: 1 April to 20 May over the whole
   record isolates the breeding season. Compared as `month * 100 + day`, not
   day-of-year, because day-of-year shifts by one after 29 February and would
   silently move the window in leap years. A window that wraps the new year
   (1 Dec to 15 Feb) is the union of two ranges, written out separately.
   Measured: whole record 6 692 detections → 3 248 for 01.04–20.05, 90 for the
   wrapping 01.12–15.02.
4. **Window width is a number now**, default 60 s, clamped to 10 … 3600 s in
   the API as well as the field. Below 10 s recorder clock error stops being
   negligible; above an hour "simultaneous" has no biological meaning left.
   The fixed list of widths is gone.
5. **The explanation text was a narrow column** hugging the left edge of its
   panel: the global `style.css` sets `main p { max-width: 700px }`. Fixed with
   `max-width: 100%` on `.cooc-note p`, next to the same note that already
   documents this trap for `.no-segment-message`.
6. **Top-windows table sorts on every column** by header click, client-side
   over the rows already returned, with the same ▲/▼ affordance as the
   verifiers leaderboard. No request is repeated.

Tests 51 in the file, full suite green. i18n cycle re-run: 20 new English
strings, no fuzzy left on this page.

## 2026-09-10 — Drevlianskyi 0403: full duplicate analysis before deleting anything

Checked along independent axes so that agreement between them carries weight.
Scripts and the full output: `dnr_0403_report.txt` in the session scratchpad.

### The two uploads
Location 0403 (`id=1569`, 51.16686 / 29.23800) received two batches:

| batch | uploaded | rows | with a file | series | filenames |
|---|---|---|---|---|---|
| `cca991a1` | 2026-06-29 17:11 | 44 619 | 44 619 | 3 511 | zero-padded, `IMG_0001.JPG` |
| `02847c73` | 2026-07-08 15:49 | 814 | 302 | 121 | unpadded, `IMG_6.JPG` |

`02847c73` is the disk-full evening batch; 512 of its rows got no pixels.
`process_single_photo` keys its duplicate check on
(location, captured_at, original_filename), and a renamed file is not a
duplicate by that key, so the second upload sailed through and built its own
parallel set of series.

### Coordinates, 5 decimals
Both populations carry the same coordinate prefix in `system_filename`,
`51_16686_29_23800`, matching the location's own lat/lon. One location row,
one point, no near-duplicate location to confuse.

### Timestamps
Every `captured_at` in the data has microsecond 0, so second-level comparison
is exact rather than approximate. The 512 broken frames fall on 198 distinct
instants; the healthy population covers **all 198** with at least as many
frames each, and **zero** instants exist only in the broken set.

### The card decides it
The park's export (10 473 frames read so far, 3 946 distinct instants) was
compared against each batch separately, and that is what settles the question:

- `cca991a1` matches the card **exactly** — 3 946 of 3 946 instants present,
  0 instants where the batch has fewer frames than the card, 0 where it has
  more.
- every one of `02847c73`'s 318 instants is fully covered by `cca991a1`
  (814 frames against 876 at the same instants).

So the good batch alone already accounts for every frame on the card. The bad
batch adds no capture event, no frame, no second that is not already on the
site. The five "card ≠ healthy" instants from the earlier pass were an
artifact of lumping both batches together as "healthy"; split by batch, the
surplus is exactly the bad batch's own viewable rows, e.g. at
2025-07-01 17:27:28 the card holds 3 frames, `cca991a1` holds
IMG_0001/0002/0003 and `02847c73` holds IMG_3/IMG_6/IMG_9 for the same second.

### Series structure
- 81 broken series, and `broken + healthy rows == declared photo_count` for
  every one of them (the earlier "declared != rows" line was comparing the
  declared count against the broken rows alone).
- **Series fed by both batches: 0.** The bad batch built 121 series of its own.
  Deleting its photos therefore removes exactly those 121 series and touches
  no series of the good upload.

### The catch: deleting only the broken 512 is not enough
The bad batch's 302 viewable rows are duplicates as well — all 126 of their
instants are already covered by `cca991a1`. They sit in 46 series that
double-count real capture events in any statistic that counts series, and
being viewable they will never show up in the broken-photo diagnostic. The
consistent action is to remove the whole batch at this location:

```
02847c73 at 0403: 814 pending rows (512 invisible + 302 duplicate-visible)
                  + 8 already archived
                  121 series
                  808 identifications (506 + 302), all by user 29 on 2026-07-08
                  506 AI predictions
                  0 favourites
```

Of those 808 identifications, 451 were given on series with no visible frame
at all (137 Козуля, 129 Пусто, 60 Олень благородний, 30 Лось, 30 Інший птах,
27 Лисиця, 27 Куроподібні …) — labels that could not have been read off an
image. The remaining 357 were given on series where some frame was viewable,
so they mean something, but they describe capture events that the good batch
also holds, where they can be redone against a full series.

### Recommendation
Delete, and delete the whole batch rather than only its invisible half.
Nothing visual is lost: the same seconds, the same bursts, the same frame
counts are present in `cca991a1`, verified against the park's own card.
Keeping the 512 leaves 81 empty series in the identification queue; keeping
the 302 leaves 46 duplicate series inflating series counts.

Not executed — report only, as asked.

## 2026-09-10 (third pass) — season by decades, and the confidence threshold

1. **The date filter was never being ignored**, and now says so. The season
   clause has always been an extra AND *inside* the period, not a substitute
   for it; the hint said "рік ігнорується", which read as if the whole date
   filter was. Re-worded, and pinned by both a test on the generated SQL and
   measurements: whole record 6 692 detections → 3 248 for 1 Apr–20 May across
   all years → 3 177 with the period additionally cut to 2025 → 0 with it cut
   to 2024 (that species has no April–May detections that year).
2. **The season window is picked in decades**, ten-day thirds of a month, which
   is the unit field seasons are actually named in. `season_decades()` builds
   the 36 rows once; the "from" select offers the first day of each decade and
   the "to" select the last, so "April, decade 1" to "May, decade 2" resolves
   to 1 April … 20 May without the user doing arithmetic. A third decade runs
   to the end of its month; February's takes 29, so the window covers
   29 February in leap years and matches nothing there in ordinary ones. The
   month names were already in the catalog, so this added no new translation
   work beyond the labels.

   The alternative offered (month select plus a day field) was not taken: it
   allows 31 February and needs client-side clamping per month, while decades
   are 36 valid choices by construction.
3. **"Поріг score" is now "Поріг confidence", default 0.95** (was 0.8), with
   the model picker and hint renamed to match. Internal names (`min_conf`,
   `conf_column`) are unchanged. At 0.95 the reference species drops from
   6 692 detections to 4 772 and its maximum from 3 to 2 simultaneous
   locations, which is the honest cost of the stricter default.

One self-inflicted bug on the way, worth recording because the cause is a
habit rather than a typo: the scripted edit that added `season_decades` to the
page's `render_template` matched on
`geoserver_url=current_app.config.get('GEOSERVER_URL', '')`, which appears in
**two** routes, so the kwargs also landed in `pam_import`, where `cooc` is not
imported. The import page then 302'd with `NameError: name 'cooc' is not
defined`, caught by five existing `test_pam_import` tests. Reverted there.
Anchor scripted replacements on something unique to the target function, or
assert the match count is one.

Tests 57 in the file, full suite green.

### Executed, 2026-09-10

`scripts/delete_duplicate_ct_batch.py` was written for this and redoes the
analysis itself rather than trusting the report above. Its checks can only
refuse: one location per batch, per-instant coverage by other batches (a
surplus at one second never excuses a shortfall at another), 0-byte twins not
counted as cover, no favourites, and a series deleted only when the batch owns
every one of its photos. The safety predicate is unit-tested
(`tests/test_delete_duplicate_ct_batch.py`, 10 tests).

Run on production against the real volume, dry run first:

```
photo rows                                     : 822
capture instants in the batch                  : 322
other batches unusable (0-byte, not archived)  : 0
instants NOT covered by other batches          : 0
favourites in the batch                        : 0
series touched                                 : 124  (124 wholly this batch, 0 shared)
```

The figures are slightly larger than the earlier analysis (822 vs 814 rows,
124 vs 121 series) because they include the 8 already-archived rows and their
series, which belong to the same duplicate batch.

Applied. Backup first: `/home/yura/backups/ct_batch_02847c73_deleted.json`,
929 669 bytes, holding the photo, observation, identification, behaviour and
prediction rows verbatim.

```
identification_behaviors : 4
identifications          : 824
ai_predictions           : 816
photos                   : 822
observations             : 124
files removed from disk  : 808
locations.photo_count    : 45444 -> 44622
```

The `upload_batches` row was kept as provenance with a note in
`error_message`: "duplicate of another batch at this location; 822 photos and
124 series deleted 20260910_075839".

After: 0403 holds 44 622 photos in 3 512 series, all from `cca991a1`, matching
`locations.photo_count`. The in-app diagnostic now reports **0 broken photos,
0 affected series** across the whole database, and the site serves 200.

### Where this leaves the 2026-07 incident
3 427 photos were damaged. 2 915 were restored from the parks' originals
(13 locations), and 512 turned out to be half of a duplicate batch that was
removed whole (822 rows). Nothing from the incident remains.

Still open: CT analytics for 0403 should be recalculated, since 124 series and
822 photos left the location. The 2 069 restored series are reclassifying on
the normal cron.

## 2026-09-10 (fourth pass) — the Top-windows table lists co-occurrences only

Single-location windows are out of the table (`TABLE_MIN_COUNTED = 2`). They
were the bulk of the list and said nothing about simultaneity: one bird singing
twelve times in a minute is still one bird, so "2 or more" has to mean two
well-separated **locations**, not two detections. Reading it as detections
would keep exactly the rows that carry no information.

What did NOT change: the histogram, the KPI tiles and the CSV export still
cover every window. The distribution's shape is the thing that shows how rare
the co-occurrences are, and the export is the audit trail. Effect on the
reference species (whole record, 1-minute windows, 1000 m): the table drops
from 69 rows to 23 at confidence 0.8644, and to 11 at the new 0.95 default,
while `n_windows_kept` stays 1 694 and 1 177.

Two things the filter had to not break:

* **The peak window must stay listed.** It is the headline, and it is now
  guaranteed to be in the table because it always reaches two by definition
  when anything does; `peak_window` still comes from the count ranking.
* **The table must not go blank.** A strict selection can legitimately contain
  no co-occurrence at all (50 km spacing over 10 s windows leaves 3 830
  single-location windows and nothing else). In that case the list falls back
  to single-location windows and the note says why, with the three parameters
  worth loosening.

Also fixed while here: the two notes above the table were first written as
concatenated fragments ("Показано лише вікна з" + number + "+ розведеними
точками:"), which is unusable for a translator and assumes English word order.
Rewritten as whole sentences with `%(min)s` / `%(listed)s` / `%(kept)s`
placeholders filled in JS. And one leftover "порога score" in the explanation
text became "порога confidence".

Tests 63 in the file (six new, driving `run` against a fake connection so the
threshold, the fallback, the histogram and the export are each pinned), full
suite green.

### Network map mode: the condition is now written on the page

The "Мережа співдетекцій" radio was disabled and nothing said why. The pairs it
draws exist only in the `/sweep` response, so the mode needs a sweep to have
run; a new `/run` clears `sweepData` and disables it again.

First attempt was to remove the puzzle by making the radio run the sweep
itself. The user rejected that and asked for the condition to be stated
instead, so the gating stayed and a line under the mode switch now says it:
available after pressing "Розгортка за шириною вікна", and every new
calculation turns it off again. The line hides once a sweep has run, and the
radio carries a title describing what the mode draws.

### Distance buffers are red dashed

The half-distance rings around counted points took their colour from the
point's verification level, which made them nearly invisible against the green
points and the basemap. They are now a fixed red dashed ring (`#d62728`, weight
2, `6,5`), with a matching legend swatch. Red carries a different meaning for
point fills on this map ("a person rejected this detection"), so the comment in
the code and the legend both say what the ring is: the rule being applied, not
a datum. Suppressed points stay grey dashed and open, so the two dashed shapes
remain distinguishable.

### Green is a ramp now, scaled to the run

A single positive vote and a consensus were two fixed greens; the shade now
carries **how many** people confirmed the point. The scale is
`max_positive_votes` over the whole result, not per window, so a shade means
the same thing while switching windows and the darkest green in view is the
best-verified point in the selection. Five ColorBrewer Greens stops with
neither extreme: the palest vanishes on a light basemap, the darkest reads as
black. Consensus keeps a darker outline so that fact survives a pale fill. The
legend became a gradient bar labelled 1 … max instead of two swatches, and the
popup names the point's votes against the run's maximum.

Worth knowing before reading the map: **the whole database currently tops out
at two positive votes per segment**, because two verifiers reach consensus and
the segment stops being served (checked across all species: max is 2, with
451 such segments for *Bombina bombina*, 124 for *Rana dalmatina*). So the ramp
renders as two shades today and spreads on its own as verification deepens,
with no code change. Window ordering gained `max_votes` as a tiebreak after
`max_level`.

Two strings had to be rewritten again as whole sentences with placeholders
(`%(votes)s`, `%(bar)s`) rather than fragments concatenated around a number;
the `fill()` helper that already did this for the table notes moved up to be
shared.

Tests 71 in the file, full suite green.

### Point popup links into verification (and into segment preparation)

Asked for: from a point on the map, jump straight to verifying the segments
behind it; and when there is nothing to verify there, jump to cutting some
instead. First option for everyone, second admin-only, first disabled when
there is nothing to verify.

Done, with two backend additions that were unavoidable:

* **`n_verifiable` per (window, location)**, computed in the window query as a
  per-detection subquery over `segments` (`pending`, no vote from this user).
  `verifiable_expr()` collapses to a literal `0` when no verifier is asking, so
  an anonymous run pays nothing. The host's segment access baseline is passed
  in from `_segment_access_sql('seg_v')` rather than rebuilt inside the module,
  so the page and the verification queue cannot disagree on who may see what.
* **`/api/verification/next-segment` gained `location_ids`, `from_ts`,
  `to_ts`**, applied through `segments.detection_id` → `detections` →
  `recordings`. It has to go through the detection: `segments.recorded_date` +
  `recorded_time` is the RECORDING's start, shared by every segment cut from
  that recording, so filtering on it could not tell one minute from another.
  Verified against the data: the deep link for the 2024-09-05 20:10 window at
  location 3 returns exactly segment 3641; a wrong location or an empty window
  gives a clean 404.

Both target pages read the parameters now — the verify page carries them into
next-segment, stats and the cascade alike (otherwise the stats would describe a
different set than the queue serves) and shows a banner with a link that drops
the narrowing; sample-upload gained `applyPrefill()`, which has to await the
institution → locations → species chain rather than set five fields at once.

A real bug found while testing: an unencoded `+00:00` in the query string
arrives as a space and produced a 500 with a psycopg2 message in it.
`_parse_ts_arg` now tolerates that and `Z`, and answers 400 on anything else.
`URLSearchParams` in the popup would have encoded it correctly, but a
copy-pasted URL would not.

Two limits stated rather than papered over:

* Popup actions exist only for points in **listed** windows (2+ well-separated
  locations). A verifiable detection in a single-location window is not
  reachable this way — the same decision that keeps singles out of the table.
* In today's data the "Верифікувати" button will rarely light up on
  co-occurrence windows: 20 161 pending segments exist, but they were sampled
  independently of these windows, so the usual case is exactly the one
  anticipated — nothing to verify, and the admin gets "Підготувати сегменти"
  pre-filled with that location, species, year and month.

Tests 81 in the file, full suite green.

### The page was completely dead: `const fill` declared twice

Symptom the user saw: the multi-select filters rendered as tall native list
boxes and the species picker as an empty plain select. Cause: the placeholder
helper I had lifted out of `render()` was named `fill`, and a much older
`fill($sel, items, key)` repopulates a `<select>` in the same scope.
`Identifier 'fill' has already been declared` is a **SyntaxError**, so the
entire inline script never executed: no select2, no filter lists, no handlers,
no run button. The bloated fields were just the browser showing the raw
`<select multiple>` underneath.

Nothing in Python, Jinja or pytest could see this, and no node is installed to
lint the JS. Found by rendering the page as an admin through the test client,
writing it into the project folder (the preview pane refuses to run scripts for
files outside it) and reading the browser console, which said it in one line.

Renamed to `interpolate`, and added a test that extracts the rendered inline
script and asserts no name is declared twice at the ready()-body indentation.
That is a narrow check, but it is exactly the class of bug that kills the whole
page while every server-side test stays green.

### Targeted cutting for one window (variant B)

The problem: the popup's "Підготувати сегменти" link could only narrow the
sampler to month + year, so a 60-second window at Чорні озера turned into an
offer to cut 99 detections for all of May. The finest unit
`run_stratified_sample` understands is a month, and stratifying two detections
over ten quantile bins is meaningless anyway — so this is a different question,
not a missing parameter.

Built as a separate hidden page, `/pam/verification/segment-window` (admin),
reachable only from a map popup: pick the folder, press one button. Both older
popup options stay, so there are now three, and the choice says what it does:

* **Верифікувати (N)** — segments already exist.
* **Нарізати саме ці детекції** — the new page, the exact window.
* **або вибірка за весь місяць** — the sampler, deliberately kept: a
  co-occurrence is often a reason to sample that site properly.

Measured narrowing on the exact case from the report: whole May 99 detections
→ one day 15 → one 60-second window **1**.

Two implementation points worth keeping:

* `plan_window_segments()` filters the **reconstructed** detection time
  (`datetime_start + start_s`), like the co-occurrence page, not
  `datetime_start`; and `WINDOW_RECORDING_SLACK` is pinned by test to equal
  `cooccurrence.RECORDING_SLACK`, because a disagreement there would offer to
  cut detections the map never counted. Dedup stays per `(detection_id,
  model_id)`, so a second visit offers only what is missing and "nothing to
  cut" is an informative outcome with a link straight to verification.
* The browser-side WAV machinery was **moved**, not copied, into
  `static/js/segment_cutter.js` (encoder, header parser, byte-slice fast path,
  decode fallback, upload, concurrency pool), and the sampler page now calls it
  too. Refactoring a working page is the risk here, so it was checked in a
  browser rather than assumed: the module exposes all nine functions, the
  sampler's own cascade still renders its 79 locations, and a synthesised
  10-second WAV cut from second 4 for 3 s came back at 48 044 bytes —
  exactly `44 + 3 × 8000 × 2` — with clamping at the end of file and `null`
  past it. A test also asserts the sampler template no longer defines
  `encodeWav`, so the copy cannot creep back.

Tests 98 in the file, full suite green.

## 2026-09-15 — /identify: where the latency on "all institutions" actually is

Reported symptom: on `/camera-traps/identify`, with an AI species picked and no
institution selected, the page feels sluggish; `submit-identification` was timed
at 1.77 s and 1.99 s against 72 ms and 749 ms with an institution selected. The
suspicion in the report was that a query walks every institution before doing
anything else.

### What the measurements say

`EXPLAIN (ANALYZE, BUFFERS)` against prod `ct_db` (photos 814 572 rows,
ai_predictions 764 860, identifications 616 987, observations 129 028):

| endpoint | unscoped | institution 12 |
|---|---|---|
| `/api/next-observation-for-identification` (priority_random + AI filter) | 766 ms | 647 ms |
| `/api/identification-stats` (two counts) | 570 ms | 48 ms |
| `/api/identify/ai-species` | 835 ms | 467 ms |

`submit-identification` itself carries nothing scope-dependent: it takes no
scope parameter, and the series it writes hold 3 photos each in both cases. Its
work is a handful of indexed lookups. What differs is the company it keeps.
Choosing a scope, or loading the page, fires all three endpoints above, and
biomon runs 3 sync gunicorn workers — unscoped that is ~2.2 s of database work
contending for 3 workers against ~1.2 s scoped. A submit arriving in that window waits
for a worker, and the browser counts that wait as part of the request's own time. So the
report's instinct was right about the direction and wrong about the endpoint:
the queries are unoptimised, but not the one that was timed.

### Three causes found

1. **The votes aggregate ignored every filter.** `_identify_votes_subq` ranks
   series by distinct identifying users for `priority_random`. It was scoped by
   observation *status* only — never by institution, never by the AI species —
   so on every request it seq-scanned photos (0.8 M) and hash-joined
   identifications (0.6 M) over all 89 633 pending series, to rank the ~3 200
   that survive the outer filters. 600 ms of the 766.
2. **The counter counted twice.** `api_get_identification_stats` ran
   `query.count()` and then the same query again with an extra EXISTS
   (174 ms + 396 ms).
3. **The AI species list built its winner set first and filtered second.**
   `get_species_with_ai_predictions` ran `DISTINCT ON (observation_id)` over
   every pending prediction (~613 k rows, sort spilling to disk — "external
   merge Disk: 15 600 kB", re-executed once per parallel worker) and only then
   applied the access, user and scope filters that throw most of it away.

### Fixes

1. `_identify_votes_subq(status_filter, extra_filters)` now receives the same
   scope and AI predicates the outer query uses. Only predicates that reference
   `Observation` qualify: the aggregate joins `Observation` but not `Location`,
   and the outer query has already applied location visibility, so leaving that
   one out cannot change the result. **766 ms → 344 ms.**
2. The counter takes both numbers from one aggregate,
   `count(id)` plus `count(id) FILTER (WHERE …)`. **570 ms → 256 ms**, same
   answer (3210 / 1901).
3. The AI species list selects candidate series first (`WITH cand AS …`) and
   restricts the winning-prediction pass to them with
   `ap.observation_id = ANY(ARRAY(SELECT id FROM cand))`. `= ANY(ARRAY(…))`
   rather than `IN (…)` is what makes the planner use `idx_ai_pred_observation`
   instead of hashing the table. **467 ms → 136 ms scoped, 694 ms → 540 ms
   unscoped**, output diffed byte-for-byte against the old query on prod.

Sum over a scope change: ~2.2 s → ~0.95 s unscoped, ~1.2 s → ~0.45 s scoped.

### What was considered and not done

* **An index on `observations(location_id)`.** The scoped path does seq-scan
  observations, but that scan is 2 924 buffers ≈ 13 ms on 129 k rows. Not the
  bottleneck, and an index has its own write cost on every upload.
* **A cheaper "winning model per series".** The `DISTINCT ON` is inherently a
  sort of ~600 k rows when nothing narrows it, and the rank order of the three
  models (40, 30, 10 → ids 6, 5, 7) does not coincide with any column order, so
  no index can serve it. Denormalising the rank into `ai_predictions` would fix
  it and is a schema change; left for when it is worth one.
* **Caching the species list.** Its labels carry live counts; staleness there is
  visible. Restricting the input was enough.

Nothing about the raising of `min_identifications`, series grouping or the
consensus path was touched. Tests: 6 new in
`tests/test_ct_identify_scope_votes.py` (scoped queue still serves the contested
series first; out-of-scope votes stay invisible; unscoped ranking unchanged;
both counters from the single aggregate; a shape assertion that the winning pass
stays restricted to candidates, since that cost is invisible to behavioural
tests). Full suite green: 2023 passed, 44 skipped. (An earlier run of it had
4 failures in `tests/test_pam_cooccurrence.py`, which also reproduced on a
clean stashed tree — they are flaky, not broken, and green on a re-run in a
quiet environment. The SSH tunnel and concurrent pytest runs that were up at
the time are the likely cause.)

Deploy: code only, in the `shared-ct` submodule — no migration, no index, no
script. Commit in `shared-ct`, then update the pointer in `biomon` and in
`/var/www/myproject`.


## 2026-09-15 (later) — the dashboard URL carried every location id

Spotted from a DevTools screenshot: `/camera-traps/dashboard` sends a
`locations` parameter that spells out all 914 ids, ~4 kB of query string, even
when nothing is actually filtered.

### It is not a database problem

Worth saying, because that was the first guess. `Location.id IN (914 ids)` costs
PostgreSQL nothing: the total-photos query runs 157 ms without it and 115 ms
with it - the difference is noise, the planner hashes the list either way. So no
query was changed on account of the list's length.

### It is a semantics problem, and the size is a symptom

The parameter had two states where it needed three. A list meant "these", an
empty string meant "no filter". There was no way to say "all", so the page
enumerated everything instead - and no way to say "nothing", because an empty
selection joins to that same empty string. Two consequences:

* **Deselecting every marker showed ALL data.** "Зняти виділення" then
  "Застосувати" silently inverted itself into the widest possible query.
* **A bookmark froze the location set.** A dashboard saved as "all data" kept
  the 914 ids it had that day and silently stopped covering locations added
  afterwards. The URL size is also a latent 414: nginx takes an 8 kB request
  line by default, and the ids alone are already at 4 kB.

### The fix

`parse_location_ids()` plus a `'none'` sentinel give the parameter its third
state: `''` no filter, `'none'` no locations, `'1,2,3'` exactly those. `'none'`
becomes `[NO_LOCATIONS_SENTINEL_ID]`, an id no row can carry, so it narrows all
nine downstream queries in `dashboard` and `stats_top_species` without any of
them needing to know about it. On the page, `serialiseSelection()` emits `''`
when the selection covers every visible marker.

Verified in a browser against the tunnelled production database: 30 markers
loaded and the hidden input holds `''` instead of 30 ids; "deselect all" gives
`none`; "invert" and "select all" give `''`; ticking one marker gives `1`. The
rendered metrics follow - no parameter 110 626 photos / 30 locations,
`locations=none` all six stat cards at zero, `locations=1` a genuine subset.

### One pre-existing bug found on the way

`stats_top_species` bound `IN :location_ids` (and `:biotope_ids`) to a plain
tuple inside a `text()` statement. That works only because psycopg2 happens to
render tuples as `(1,2,3)`; on any other driver it raises, which is why the
endpoint had never been covered by a test. Both are declared
`bindparam(..., expanding=True)` now, so SQLAlchemy does the expansion and the
statement is portable. Checked on PostgreSQL with `locations=1,2,3` - 15 species
returned, as before.

Also noticed and NOT fixed: `dashboard` catches every exception and renders
zeros. That is how the "deselect all" bug stayed invisible, and it made the
first version of a new test pass vacuously. Worth revisiting separately.

Tests: 11 in `tests/test_ct_dashboard_location_param.py` - the three parameter
states, the sentinel being negative so it cannot collide with a real location,
`none` zeroing every stat card and emptying the chart, and a shape assertion on
the template, since a 4 kB URL is invisible to any server-side test. Full suite
2023 passed, 44 skipped, 0 failed.

Deploy: code only, `shared-ct` submodule, no schema change. Old bookmarks
carrying the full id list keep working - they are still a valid explicit list.


## 2026-09-15 (third pass) — "Пропустити" could not skip, and why

Notion task "biomon CT identify: «Пропустити» у режимі «Пріоритет визначених»
вертає ту саму серію" (from the inbox, 11.09.2026). Reported behaviour: the
default mode is "Пріоритет визначених", and pressing "Пропустити" returns the
same series again, so a series you cannot identify cannot be put aside.

### The cause is an ordering key, not the button

`priority_random` ordered by

```
votes DESC, (photo_count WHEN votes > 0) DESC, random()
```

`random()` is the THIRD key. It only decides ties in the first two. Counted on
production for one verifier:

| votes | photo_count | series sharing this rank |
|---|---|---|
| 4 | 9 | **1** |
| 4 | 3 | 6 |
| 3 | 24 | **1** |

The top rank is held by exactly one series, so `LIMIT 1` returns it
deterministically, for as long as it stays top. The skip button re-runs the same
query with the same parameters — neither the page nor the server remembers
anything — so it physically cannot move. The task's own phrasing ("why does it
serve a RANDOM series") had it the other way round: that branch does not have
too much randomness, it has too little, and only in the tail.

### What was decided

Yuriy's call: drop the fine ranking entirely. Two tiers, random inside each —
series someone has identified at least once, then everything else. That is the
whole ordering.

This is a deliberate behaviour change, not only a bug fix. The vote-count and
photo-count keys were added on purpose (#32: bring series closer to consensus
forward, and resolve big series sooner because they hold more photos and more
disk). They are removed because a queue you cannot step through costs more than
the ordering gained: a verifier stuck on an unidentifiable series has no way
past it.

### Implementation

`_identify_votes_subq` becomes `_identify_voted_subq`: it answers "has anyone
identified this series", not "how many", so `count(DISTINCT user_id)` and the
`GROUP BY` give way to a plain `DISTINCT` over the join. The sort is then
`(voted.observation_id IS NOT NULL) DESC, random()`.

Cost is unchanged — 334 ms against the 344 ms of this morning's version, with
the same narrowing predicates passed in. Two alternatives were measured and
rejected: a correlated `EXISTS` in the ORDER BY (693 ms — it forces a full scan
of photos joined to identifications) and splitting into two queries, tier-1
first with a fallback (376 ms for tier 1 alone, i.e. no better and two round
trips).

### What this does NOT do

The task's acceptance criterion was two-part: successive skips give different
series, AND a skipped series does not come back within the session. Only the
first part is solved. Nothing remembers what was skipped, so a repeat is
possible by chance — with ~1900 candidates in the first tier on production the
odds of an immediate repeat are about 0.05%, which is why this reads as fixed in
practice. A strict "never again this session" still needs a skip list (client-
side set of ids sent as an exclude parameter is the cheap option); left out
because it was not asked for and it re-grows the query string we just shrank.

### Tests

4 new in `tests/test_ct_identify_skip.py`, built around five identified series
deliberately uneven in both of the removed keys: repeated requests must reach
every series in the tier; the series the old ranking pinned (3 voters, 40
photos) must not come back every time; the untouched tier must not leak forward;
and with nothing identified, the untouched tier is shuffled too rather than
ordered by photo count. Both regression tests were checked against the old code
with the submodule stashed — they fail there, so they are not vacuous.

Three existing files had to change, because they pinned the ranking that was
just removed: `test_ct_identification_priority.py` (contested-first becomes
tier-membership), `test_ct_identify_sort_options.py` (the photo-count rank
within the voted tier becomes its negation — the tier must shuffle), and
`test_ct_identify_scope_votes.py` from this morning. Full suite: 2026 passed,
44 skipped, 1 failed — `test_verification_institutions.py::test_the_queue_shows
_the_applicants_note`, unrelated to identify and green on a re-run of that file
(28 passed). Second flaky test seen today; both were in the full-suite run and
neither reproduces in isolation, so the suite has an isolation problem worth a
separate look.

The UI label "Пріоритет визначених (за замовчуванням)" still describes the
behaviour exactly, so no `_()` string changed and the babel cycle was not needed.

---

## 2026-09-18 — Camera-trap video support, step 1 of 2: reading the capture time

### Why

Field users shoot video as well as stills, and the camera-traps module accepts
photos only, so those observations were simply being lost. The plan agreed with
the user: cut each clip into frames at one frame per second (a ten-second clip
becomes a ten-photo series), which shrinks 70 MB to roughly 3 MB and lets the
frames flow through the existing photo pipeline untouched.

The whole idea stands or falls on one thing: can we recover *when* the clip was
taken? This step answers that. The page itself is step 2.

### What the sample videos actually contain

Five Fujifilm-style clips from the user's desktop, and three Cuddeback clips
pulled from the FZS Carpathians archive (`03_Skolivski_Beskydy_NNP_SBNNP/
SMM_Summer_Mammal_Monitoring_SBNNP_2024/.../300CUDDY`).

| | Fujifilm-style AVI | Cuddeback M4V |
|---|---|---|
| Container | AVI, MJPG, 30 fps, 1920x1080 | MP4/H.264, 8 fps, 1280x720 |
| Capture date in metadata | none at all | `CreateDate 2015:05:21` — **wrong by nine years** |
| EXIF in the frames | none | none |
| Where the time really is | info bar burned into every frame | a title card shown before the footage |
| Format | `2026/07/20 14:02:33`, 24-hour, zero-padded | `7/9/2024 3:51PM`, 12-hour, unpadded, **no seconds** |
| Footage frames | carry the bar | carry no overlay whatsoever |

Two findings changed the design:

1. **Container metadata cannot be trusted even when present.** The Cuddeback
   files carry a creation date that is years off and would still pass a naive
   sanity check, since 2015 is not an absurd year. The burned-in overlay is the
   only honest source.
2. **There is more than one layout**, and they need different readers. This is
   why the module is built around two named layouts rather than one parser with
   options bolted on.

### How the reader works

`app/camera_traps/video_timestamp.py`, new, in the `shared-ct` submodule. Depends
on Pillow and numpy only, both already in `requirements.txt`, so the production
box needs no new packages.

* **Finding the bar** — not by a fixed fraction of the frame, which breaks on a
  different aspect ratio or a top-mounted bar. Rows are scored by *flatness*: the
  share of pixels sitting on the row median. Measured on the real clips, bar rows
  score 0.66–1.00 and photographed rows 0.09–0.32, a margin wide enough to decide
  on. Candidates at both edges are then confirmed by whether glyphs can actually
  be cut out of them, so a flat sky or a letterbox edge is rejected.
* **Learning the glyphs** — no Tesseract, no system binary, no font knowledge.
  Calibration asks the operator for one thing: the timestamp visible on the first
  frame. The rest falls out of the clock ticking — frame *k* must read `t0 + k`
  seconds, so the expected character at every position of every frame is known,
  and matching that equality structure against clusters of identical shapes
  labels every digit. Ten frames normally expose all ten.
* **Reading** — every glyph is matched, the bar becomes a string, and the
  timestamp is found in it by pattern, so nothing depends on position. Position
  genuinely shifts: the bar slides sideways when the temperature goes from
  "9 C" to "32 C".
* **Cross-checking** — each frame is read independently and the readings must sit
  on the line `t = t0 + k`. The consensus is found by vote, but a frame's own
  reading is kept whenever it lands near the line; only a frame that wanders far
  off it is treated as misread and repaired. This matters: on `DSCF0355` the
  overlay clock genuinely skips a second between two samples, and overruling it
  would have recorded eight frames one second wrong.
* **Refusing to guess** — an unreadable clip raises rather than returning
  something plausible. A wrong capture time silently corrupts series grouping,
  activity-by-hour and phenology, and nobody would notice.

### Two decisions worth recording

**The year width is pinned by calibration, not inferred.** Read with a two-digit
year, "2001/07/2014:02:33" also spells a perfectly plausible 2020-01-07 20:14:02.
That ghost advances one second per frame exactly like the real reading, so no
amount of cross-frame voting can expose it. Only the operator's declared format
can. This is the concrete reason the upload page must ask for the date format
instead of working it out — the user asked for that selector independently, and
it turns out to be load-bearing rather than a convenience.

**Padding and the presence of seconds are settled by the machine, not the
operator.** Whether a camera writes "07" or "7", and whether it records seconds
at all, are properties of the model. Calibration tries the combinations against
what the cards actually show; only one reconciles. Asking would be four more
questions with no better answer.

### Results on real footage

Both families read end to end, with a profile calibrated on one clip and applied
to clips it had never seen:

```
BAR layout (Fujifilm AVI)      agreement   counter matches file name
  DSCF0006  2026-07-20 14:02:33    1.00              yes
  DSCF0142  2026-07-25 08:45:10    1.00              yes
  DSCF0262  2026-07-27 01:52:07    1.00              yes
  DSCF0355  2026-07-28 06:35:25    1.00              yes
  DSCF0362  2026-07-28 09:06:37    1.00              yes

CARD layout (Cuddeback M4V)
  V__00001  2024-06-20 11:13       card on frame 0
  V__00002  2024-07-09 15:51       card on frame 0
  V__00003  2024-07-23 21:10       card on frame 0   (never seen in calibration)
```

The trailing number in the Fujifilm bar matches the file name on all five, which
is a free confirmation that the right strip was found and the glyphs were matched
correctly.

### Tests

`tests/test_ct_video_timestamp.py`, 58 tests, all passing. The reasoning layer is
tested directly; the pixel layer runs against frames drawn in the test file, so
the suite needs no sample videos and still exercises bar detection, segmentation,
calibration and reading for both layouts.

### State and next step

Done: the reader, its tests, validation on two real camera families.

Not started: the upload page itself. Agreed shape, from the discussion —

* a separate page `/<lang>/camera-traps/upload-video`, leaving `/upload-fast`
  untouched;
* frames cut **in the browser**. For AVI/MJPG this needs no decoding at all: each
  `00dc` chunk of the RIFF stream is already a complete JPEG with its own DQT and
  DHT tables (verified on the samples), so a ~150-line RIFF walk extracts frames
  by repackaging bytes. MP4/H.264 goes through `<video>` plus canvas. Anything
  else gets an honest "format not supported" — the user chose this over building
  a server-side fallback now;
* consequently no video ever reaches the server, so the staging-and-deletion
  lifecycle discussed earlier is not needed for this path;
* the page must carry the date-format selector (see above), show the cropped bar
  or card next to the parsed date for eyeball confirmation before anything is
  written, and store the resulting profile per camera so a model is calibrated
  once;
* the title-card frame must be excluded from the stored photos — it is a black
  splash with no wildlife on it — while still supplying the clip's time.
  `ClipReading.card_index` carries this to the caller.

---

## 2026-09-18 — Camera-trap video support, step 2 of 2: the upload page

Step 1 (above) established that the capture time can be recovered. This step is
the page that uses it. Nothing on `/upload` or `/upload-fast` was touched.

### Shape

`GET /<lang>/camera-traps/upload-video`, plus three endpoints:

| Endpoint | Does |
|---|---|
| `POST /api/video/calibrate` | learns a camera from frames plus what the operator reads off them |
| `POST /api/video/read-clip` | establishes one clip's capture time, returns a signed token |
| `POST /api/video/process-frame` | stores one frame with the time its token dictates |

Frames then finish through the existing `finalize-batch-async` grouping, so a
clip becomes an ordinary series and every downstream page treats it as photos.

### Cutting happens in the browser

`app/camera_traps/static/js/video_slice.js`. Two strategies:

* **AVI with MJPG** — no decoding at all. The RIFF stream stores one complete
  JPEG per frame, so the wanted frames are extracted by walking chunk headers and
  slicing bytes. Browsers cannot play AVI, which is precisely why this path is
  worth having.
* **Anything the browser decodes** (H.264 in MP4/MOV) — seek a hidden `<video>`
  and paint onto a canvas.

Measured in the browser on the real samples:

```
AVI/MJPG   74 MB clip → 10 frames, 2.6 MB, 25 ms
MOV/H.264  clip       → 10 frames, 6.5 MB, 10.6 s   (seeking dominates)
```

The AVI path is effectively free; the canvas path costs about a second per
frame, which is the price of the browser having to decode.

### The capture time is decided by the server, not the client

It would be simpler to have the browser read the timestamp and post it with each
frame. It would also put the most consequential field in the record under the
control of the least trustworthy participant, and a wrong capture time is an
invisible error: it misgroups series, shifts activity-by-hour and distorts
phenology, and stays unnoticed for a year.

So frames are read server-side and the clip's start time is returned inside a
signed token (`itsdangerous`) which the browser must return unmodified with every
frame. The batch id and file name are inside the signature, so a token issued for
one clip cannot be replayed onto another's frames. The browser carries the value;
it cannot choose it. `tests/test_ct_video_upload.py` covers replay, tampering and
negative indices explicitly.

### What the operator is asked, and what is worked out

Asked:

* which camera model (a stored profile, or a calibration);
* the date format — order, year width, 12/24 hour;
* for a new camera, the date and time visible on 2–3 clips.

Worked out without asking: which layout the camera uses, whether fields are
zero-padded, whether seconds are printed, which glyph is which digit, where the
strip sits in the frame.

The format question is not a convenience, and step 1 explains why: with the year
width left open, "2001/07/2014:02:33" also spells a plausible 2020-01-07
20:14:02, and that ghost ticks once per frame exactly like the real reading.

### A third camera family, and why it is not supported yet

Three families turned up in the real archives, not two:

| Family | Sample | Status |
|---|---|---|
| Info bar on a solid strip | Fujifilm-style AVI (desktop) | works |
| Title card before the footage | Cuddeback M4V (Carpathians) | reader works; see codec note |
| Timestamp drawn straight onto the scene | NVTIM MOV (`2 - Не сортовані/100NVTIM`) | **not supported** |

The third family prints `03/22/2025 15:45:57` in yellow directly over the
photograph, with no background strip. Every signal tried failed to separate the
text from the picture:

* flatness — the defining trait of the other two layouts — is 0.14–0.26 there,
  i.e. indistinguishable from any photographed row;
* brightness thresholding picks up snow and overexposed sky as readily as glyphs;
* "pixels that change in every frame" locates the seconds on two of three clips
  and the top edge on the third, where the scene moves;
* static-and-bright masking leaves 38–48 glyph boxes where roughly 30 characters
  exist, the surplus being scene texture.

Reading this family needs actual text detection (stroke width, the dark outline
around the glyphs, the colour of the overlay), which is a piece of work in its own
right rather than another threshold. Until then the behaviour is safe rather than
wrong: `find_info_bar` rejects these frames outright and the page reports that the
capture time could not be read. No guessed date reaches the database.

Worth noting for whoever picks this up: on this family the container's own
creation date *is* correct (2025-03-22 15:46:07 against a bar reading of
15:45:57, i.e. the end of a ten-second clip). That is a tempting fallback, but
Cuddeback prints a creation date that is nine years wrong, so it can only ever be
offered with the operator's explicit consent and a visible warning, never used
silently.

### Cuddeback clips cannot be cut in the browser

Their M4V stores MPEG-4 Part 2 (`mp4v`), which Chromium no longer decodes: it
plays the audio, reports `readyState` 4 and leaves the frame size at zero. Caught
explicitly in the slicer, since a zero-sized canvas otherwise yields blank frames
that look like a working upload. The title-card reader built in step 1 is
therefore ready but currently exercised only by tests, not by real Cuddeback
footage — until either the server-side path exists or those files are transcoded.

This is the case the user accepted in advance: a format the browser cannot open
gets an honest refusal rather than a second server-side code path built on spec.

### Verification

* Full suite: **2133 passed, 44 skipped**. 75 of those are new (58 reading, 17
  upload boundary).
* Two real camera families read end to end from calibration to per-frame times.
* The browser slicer run against the actual clips, figures above.
* The page rendered with production-shaped data; this caught a real bug, the
  blueprint being mounted under `/<lang_code>` so its static endpoint needs one
  too, which would have made the page fail to render at all.
* Translations: 21 new strings translated into English, 39 fuzzy marks cleared,
  catalogues compiled. Note for future work: the camera-traps submodule has its
  **own** gettext domain, so the cycle is
  `pybabel extract -F app/camera_traps/babel.cfg ... -o app/camera_traps/messages.pot`
  and `-D camera_traps` on update/compile. Running the root cycle silently does
  nothing for this module.

### Deploy

1. Create the profile table (idempotent):
   `venv/bin/python -m scripts.init_video_upload`
2. Submodule commits go to `shared-ct` first, then the pointer is updated in
   `biomon` and in `/var/www/myproject`.
3. Nothing else: no new Python packages, no ffmpeg, no server-side video storage.

### Next, if it proves worth it

* Text detection for the third family, which is the largest remaining gap.
* A server-side ffmpeg path for codecs the browser refuses, which would also make
  the Cuddeback title-card reader usable on real footage. The staging-and-deletion
  lifecycle for that was designed in discussion: video into a `pending_videos/<batch_id>/`
  folder, deleted only after the frames are verified on disk and their rows
  committed with real capture times, with the existing stale-batch cleanup as a
  second line so nothing accumulates.

---

## 2026-09-18 — Video upload: styling, and two real defects it uncovered

The page was live but visibly broken, and looking into why turned up two faults
that had nothing to do with looks.

### Why it looked broken

It used Bootstrap classes, but the base layout does not load Bootstrap: every CT
page that wants it pulls it in itself, as `upload_fast.html` does. **jQuery is not
loaded by the base layout either**, and the whole page script is jQuery, so the
page was not merely unstyled -- nothing on it ran at all.

Rebuilt the markup on the module's own conventions (`step-card` / `step-title` /
`step-num`, the same numbered cards the photo page uses) rather than Bootstrap
cards, so the two pages now read as one product.

Also dropped the blueprint `static_folder` added earlier: the module already has
`serve_ct_static`, and two ways of serving one directory is one too many.

### Defect 1: an id collision with the photo page

`camera_traps.css` carries four rules for `#upload-btn`, meant for the photo
upload page, including `width: 100%`. This page reused the id and inherited them,
which is why its button stretched across the whole panel. Page-specific ids now
(`#video-upload-btn`, `#video-read-btn`, `#video-progress-bar`,
`#video-progress-text`, `#video-location-select`). Checked the other twenty ids
on the page against the stylesheet; this was the only clash.

### Defect 2: frames named by position defeated the duplicate check

Prompted by the user asking whether duplicate protection works here at all.

It does -- video frames go through the same `process_single_photo`, whose key is
`(location, original_filename, captured_at)` -- but only as long as the name is
stable. Frames were named by position (`DSCF0006_003.jpg`), and position is not
stable: re-run the same clip at one frame every two seconds and the frame from
t+2s arrives as `_001` instead of `_002`. That name the database has not seen, so
a second photo of the very same second is stored and the check never fires.

Frames are now named after the moment they were taken (`DSCF0006_143302.jpg`), so
the key is identical whatever sampling step produced the frame.

### Defect 3: the per-frame reading never reached the database

Found while fixing the naming. `read_clip` deliberately keeps each frame's own
reading -- that is the point of the cross-frame voting, and on `DSCF0355` the
overlay clock genuinely skips a second between two samples. But the upload path
recomputed every frame as `start + index * step` from the token, throwing that
away and dating every frame after a skip one second early.

The token now carries the offsets themselves. Frames beyond the sampled ones keep
the even-step fallback, which is documented and accurate to the second or two an
overlay clock drifts.

### Verification

Rendered the page with production-shaped data and inspected it in a browser:
jQuery 3.6.0 present, `CTVideoSlicer` loaded, handlers bound, the upload button
back to its natural 142px instead of 871px, fields in two columns. Only console
error was the site's global stylesheet, which the isolated preview does not serve.

Full suite: **2137 passed, 44 skipped** (4 new tests for the offsets and naming).

---

## 2026-09-18 — Video upload: choosing the location

The page offered one flat dropdown of every location. There are over a thousand,
so it was unusable in practice. It now has the same three ways in as the photo
upload page, in the same order, because that is the step people already know:

* **institution** narrows the list, cascading into the location dropdown and the
  map at once;
* **search** — select2 on the location dropdown, so a location is found by typing
  part of its name;
* **map** — Leaflet with a marker per location, click to select. Often the only
  thing an operator remembers about a location is roughly where it is.

Choosing on the map marks the marker red and shows the coordinates under the
dropdown; choosing in the dropdown pans the map to it. Switching to an
institution the current location does not belong to clears the selection rather
than leaving a stale one behind.

Deliberately left out of the port: the date and photo-count filters, and the
"create a new location" branch. The filters exist to explore a photo archive,
which is not what someone uploading a clip is doing, and creating a location
belongs on the page that manages locations.

A location without coordinates keeps its place in the dropdown and simply has no
marker, instead of being silently unselectable.

No new translatable strings: everything the step needed was already in the
catalogue from the photo page.

Verified in a browser against 26 synthetic locations across two institutions:
27 options unfiltered, 15 and 13 after each institution, 12 markers for the
institution with no coordinate gap, marker click selecting the right location and
turning it red, coordinates rendered, and the selection cleared when switching to
a foreign institution.

Full suite: **2137 passed, 44 skipped**.

---

## 2026-09-18 — The third camera family, tackled and only half solved

The user hit `info bar not found in the frame` on the first three clips they
tried — UOVision AVI from Ставчанське, 640×480, MJPG. They are the third layout
documented earlier: `5sec 13/08/2025 13:09:41` in white with a dark outline,
painted straight onto the picture with no strip behind it. Not an exotic case,
then, but a common one.

### Solved: finding the text

The feature that separates these glyphs from the picture is the **outline**. Snow,
sky and sunlit foliage are all bright, but only a drawn glyph is bright *and* has
something much darker within a couple of pixels on both sides. `stroke_mask()`
tests exactly that, and scoring rows by its density locates the line of text on
both cameras of this family — including the NVTIM clip that defeated every
earlier attempt (flatness, brightness, inter-frame change, static-and-bright).

A scored window then has to be grown to the text's real extent, because the
best-scoring fixed window lands where the text is densest, not where it starts,
and a beheaded glyph never matches a whole one.

### Not solved: reading the glyphs

Cutting glyphs out of a photograph leaves them noisy. Clustering identical shapes
— the mechanism the whole calibration rests on — falls apart: **115 clusters for
140 glyphs**, i.e. nearly every glyph is unique, so the expected text cannot be
laid over them. Taking the grey pixels instead of the binary mask helps (62
clusters for 101) but not nearly enough.

The honest diagnosis: segment-then-cluster is the wrong shape of algorithm here.
What would probably work is matching whole digit templates by sliding correlation
across the band, seeded from one hand-read frame and refined over the clip, so no
step depends on two independently segmented glyphs being pixel-similar. That is a
piece of work, not a tweak.

### What shipped

The groundwork (`LAYOUT_OVERLAY`, `stroke_mask`, `find_overlay_bands`,
`overlay_glyphs`, `calibrate_overlay_profile`) plus, more importantly, an honest
failure. Calibration now tries the strip, then the title card, then the overlay,
and when all three fail it checks whether the clip carries outlined text and says
so:

> Ця камера друкує час просто поверх зображення, а не на окремій смузі. Така
> розкладка поки не читається.

instead of "the frames do not match the given timestamp and date format", which
sends the operator hunting for a typo they did not make. Verified on real clips of
all three families: UOVision and NVTIM both get the new message, Fujifilm still
calibrates.

`VideoUploadError` grew a `code` so the route can translate the cases the page has
words for, without dragging the translation machinery into a module that two
projects share.

Full suite: **2137 passed, 44 skipped**.

---

## 2026-09-18 — Video upload restricted to admin

While the reader is still being taught camera families, the page is admin-only.
The reason is the same one that runs through this whole feature: a mis-read
capture time is invisible once it is in the database. It misgroups series, shifts
activity-by-hour and distorts phenology, and nobody notices for a year. Until
every family in the archives reads cleanly, the people who can recognise a wrong
reading are the only ones who should be producing them.

All four video routes moved from `manager` to `admin`. The hub card sits under
`is_admin` and, deliberately, **outside** the `can_upload` block: that flag is the
manager role, and an admin who is not also a manager must still reach the page
the route grants them.

`tests/test_ct_video_access.py` covers it: manager, verifier and anonymous are
turned away from each of the four endpoints, an admin gets past the gate, and the
hub shows the card to an admin and not to a manager.

### A fixture quirk worth knowing

The first version of the hub test built two logged-in clients in one test and
compared them. It failed — and for an instructive reason: **the second
`auth_client` keeps acting as the first user**. Verified directly:

```
manager -> test_manager ['manager'] has_role(admin) False
admin   -> test_manager ['manager'] has_role(admin) False
```

So a test that compares two roles side by side silently compares one role with
itself. Mine failed loudly only because the expectation happened to be the
asymmetric one; the reverse test would have passed for entirely the wrong reason.
Split into one client per test, with a note in the file. The fixture itself is
shared by the whole suite and was left alone, but it is worth a look: other
role-comparison tests written that way would be quietly meaningless.

Full suite: **2155 passed, 44 skipped**.

## 2026-09-18 — Whose data is this: photo copyright and basemap attribution

Parks upload their primary data to a platform that is still private and, in
practice, held together by one administrator. Nothing on the site said who owns
those photos, and nothing credited the basemaps the site itself borrows. Both
gaps were closed today; the larger legal question behind them was planned, not
solved, because it is a document to be signed, not code to be written.

### Basemaps: Esri was credited nowhere

Sixteen templates across camera traps, PAM and SDM draw a Leaflet map. A sweep
found the satellite layer — Esri World Imagery — carrying **no attribution in any
of them**, and OSM credited inconsistently: a plain `© OpenStreetMap` in a few
files, a linked credit in one, nothing at all in nine. OSM is ODbL and Esri's
terms both require visible credit, so this was a licence breach in the quiet
direction: nobody complains, and nobody notices either.

All sixteen now carry the canonical strings — OSM linked to
`openstreetmap.org/copyright`, Esri with its full source line. The layer-group
form used for the satellite basemap keeps the credit on the imagery layer; the
boundaries overlay on top of it needs none of its own, since Leaflet's
attribution control de-duplicates.

The interesting part is not the fix but keeping it fixed: a map added in six
months would repeat the omission. `tests/test_ct_photo_rights.py` scans every
template containing `L.tileLayer(` and fails if an OSM or Esri basemap is
declared without attribution. That is a cheap test against a class of mistake
that code review does not catch, because the missing thing is invisible.

### Photos: naming the owner under every frame

`photo_rights_holder()` in the CT submodule resolves a location to the
institution(s) that own it — `location_institutions` in ct_db for the link, the
main DB for the names, which is why the lookup cannot simply ride on the ORM
relationship. Locations are many-to-many with institutions, so a shared camera
yields several names joined by a comma, and a location with no institution
yields `None`.

That `None` is deliberate. The three viewers — gallery, identification page and
the full-size viewer — fall back to a generic notice rather than rendering an
empty line, because an orphaned location is exactly the case where a blank
caption would look like "nobody owns this".

The gallery resolves one lookup per location rather than per photo; a gallery
page is dozens of frames from a handful of cameras.

Wording is deliberately plain: `© Фото належать <установа>. Копіювання і
поширення заборонене.` Translated for the CT domain (`camera_traps`), which has
its own babel cycle — the root cycle does nothing for it.

### What was not done

The real protection is a document, not a caption. A data-sharing agreement, terms
of use and a privacy policy, plus a licence field per institution so exports can
carry it, are now a hot `biomon` task in the planner. Until that exists, the
notice under a photo asserts a right nobody has actually granted in writing —
which is better than asserting nothing, and worse than an agreement.

## 2026-09-19 — The same copyright line on the PAM verification page

Audio is in exactly the same position as the camera-trap photos: a recording
belongs to the institution that runs the recorder, and the page where a verifier
listens to it said nothing about that. The notice now sits **directly under the
spectrogram**, above the player, where the eye already is while judging a call.

The owner is resolved inside the existing next-segment query as a correlated
`string_agg` over `location_institutions → institutions`, language-aware through
a `:rights_lang` parameter. One row per request, so a second round trip would
have bought nothing; a shared location still lists every owner.

Two details worth recording:

**Alias choice was not cosmetic.** The obvious `li`/`i` aliases collide with
what `test_next_segment_no_institution_filter_when_absent` asserts: it proves the
*optional* institution filter is absent by looking for `li.institution_id` in the
SQL. A rights subquery using the same alias would have made that test pass for
the wrong reason forever after. Renamed to `li_own`/`i_own`, and the test keeps
meaning what it says.

**Adding a column broke three mock fixtures.** The route reads its row
positionally, so three test files carrying a hand-built 12-tuple started raising
IndexError → 500. All extended, including the arity guard's comment. The guard
did its job: the failure was loud and in the right place, rather than a mystery
500 in production.

`tests/test_pam_verification_rights.py` pins the payload, the `None` fallback for
a location with no institution, the language of the query, and the placement
between spectrogram and player — placement being the part a future refactor is
most likely to lose.

### On the suite

Two full runs came back with a single failure each, and a *different* one each
time (`test_insert_locations_always_called`, then
`test_upload_page_disables_checkbox_when_low`). Both pass in isolation and
alongside their own files. Both runs also took eight to ten hours of wall clock
against a normal five minutes, because the machine slept through them. Treated as
flakes of the sleeping machine, not as findings — but two different tests
wobbling under a long run is worth remembering if either shows up again.

## 2026-10-05 — Batch time shift on /upload-fast

A camera with a wrong clock (summer time, AM/PM mixed up, the wrong day, a
factory reset to 2000) used to mean a wrong `captured_at` forever: invisible,
and quietly breaking series grouping, diel activity and phenology. `/upload-fast`
now takes an optional shift for the whole batch. Legacy `/upload` is untouched,
already uploaded batches are not corrected (both by request).

### Design

- **The server owns the shift.** `upload_batches.time_offset_seconds` (INTEGER,
  NOT NULL, default 0) is set once in `create-batch` and applied in
  `process_single_photo`. It rides on the existing `UPDATE … RETURNING
  processed_files`, so it costs no extra query per photo. Kept on the batch so a
  resumed upload cannot drift to another value, and the camera's own time stays
  recoverable as `captured_at - offset`.
- **Shift before the plausibility guard.** `extract_datetime_from_exif(offset=)`
  adds the shift before the 2010 / now+24h check. A camera reset to 2000 is
  "implausible" raw, and the shift is exactly how the user fixes it; the other
  order would send those photos to the 1900 placeholder regardless. The guard
  still runs on the result, so a shift cannot smuggle in a future date.
- **Not shifted:** the 1900 placeholder for photos without EXIF, and video
  frames (`captured_at_override`, read from the burned-in stamp, already final).
- **Validation:** whole seconds, |x| ≤ 50 years (`MAX_TIME_OFFSET_SECONDS`, kept
  in step with `time_shift.js` by a test). Bad value → 400 before any write.
- **Units:** days/hours/minutes/seconds only. No months or years: "+1 month" is
  ambiguous and "−1 year" breaks on leap years; the calculator gives exact
  seconds for those cases.

### Browser side (`static/js/time_shift.js`, `upload_fast.html` step 3)

Collapsed optional step. Sign + four number fields; a calculator (pick a sample
photo → its EXIF time fills "camera time", type the correct time, "Calculate");
a preview table of the first 4 and last 2 files by natural name order, was →
will be, with implausible results flagged. A non-zero shift is confirmed before
upload; resuming a batch with a different shift in the form asks, since a batch's
shift cannot change halfway. "Upload more" resets the shift to 0 (next card is
usually another camera). All arithmetic is naive wall-clock (treated as UTC) so
the browser's own DST never leaks into the preview.

### Two traps found on real photos (HC800, 92 files, 49.928742, 23.767003)

1. exifr's `pick` option throws inside the lite build; my `catch` turned that
   into "no EXIF" on every file. Switched to `{tiff:false, exif:[…]}` and the
   catch now warns once in the console instead of failing silently.
2. With `reviveValues` on, exifr returns Dates in the browser's zone (14:52 on
   the camera came back as 11:52Z). Values are read as raw strings.

Verification without touching any DB: the real `upload_fast.html` was rendered
through the test client with mocked DBs and served statically (POSTs refused),
the 92 photos injected into the file input. Browser and server readings of all
92 files hash-identical; with −1 h every photo moves exactly one hour
(`scripts/preview_time_shift.py`, log in `logs/preview_time_shift_49.928742_*`).
Nothing uploaded; the user will upload this folder themselves.

### Tests

`tests/test_ct_upload_time_shift.py` (54): parser, EXIF offset incl. reset
rescue and future refusal, create-batch route, storage/status, end-to-end
`process_single_photo` on SQLite with real JPEGs (shift, placeholder, video,
duplicates), page wiring, EN translation, JS/Python limit parity. The e2e fixture
first copied `app.config['CAMERA_TRAP_CONFIG']` and failed only in the full run:
other tests overwrite that dict on the shared `app` fixture. It now builds from
`config.Config`. Full suite: 2225 passed, 44 skipped
(`logs/pytest_time_shift_final_*`).

### Known limit

The duplicate key is the stored time, so the same file uploaded again with a
different shift is not recognised as a duplicate (pinned by a test).
A batch spanning a DST change needs splitting into two uploads.

### Deploy (not done)

1. `venv/bin/python -m scripts.init_time_offset` **before** the code: the model
   declares the column, so UploadBatch queries fail until it exists.
2. shared-ct pointer in biomon and `/var/www/myproject`; no new packages
   (exifr comes from jsdelivr).

## 2026-11-02 PAM manage-locations: delete, required institution

- Checked: a manager can rename a location only if they manage an institution linked to it
  (`_user_can_edit_pam_location`); admin always can.
- New `POST /<lang>/pam/api/location/<id>/delete` (manager+, same edit check). Refused with 409
  when the location has recordings or service-log visits; otherwise removes biotope and
  institution links and the location. Button (trash) in the edit form.
- Institution is now required on create (all roles, 400 otherwise) and on a manager's save
  (an empty list stripped the location from all their institutions, same orphan bug as create).
  Name required on update. Red asterisks on required fields; the form picks only managed
  institutions already.
- Tests: `tests/test_pam_locations.py` (create/update/delete). Translations: PAM domain, en filled.
- Not deployed. Change lives in the `shared-pam` submodule: commit there, then bump biomon.

### 2026-11-02 follow-up: delete button style, gap below footer

- Delete button was blue and empty: no Bootstrap or Font Awesome on this page, the global
  `.btn` paints every button. Now a compact red-outline "🗑 Видалити" (`pam_style.css`).
- Gap below the footer after clicking a location: Select2's hidden `<select>`s are
  `position:absolute` and escaped the unpositioned scroll container `#panel-content`.
  Fixed with `position: relative` on it. CSS cache `?v=40`.
- Local UI harness without any real DB: `scripts/pam_locations_ui_harness.py`
  (launch config `pam-locations-ui`, open `/__login`).

## 2026-11-02 CT manage-locations: same fixes as PAM

- Rename: a manager can rename only locations of institutions they manage (`update_location`
  checks `manage_institution_ids`); admin any. Unchanged.
- New `POST /<lang>/camera-traps/api/location/<id>/delete` (manager+, `_user_can_manage_location`).
  Refused (409, with a `code`) if the location has observations or upload batches (`has_data`),
  deployments (`has_deployments`, delete them first), service visits or a merge record.
  Derived `location_stats` / `location_monthly_activity` rows go with it. An unknown FK
  reference rolls back and returns 409 `referenced`.
- Institution required on create (all roles) and on a manager's save with an explicit empty
  list; empty name rejected. Red asterisks: name, lat, lon, institutions (lat/lon are editable
  in CT, so they stay marked in edit mode).
- Same layout fix as PAM: `#panel-content { position: relative }`, red delete button
  (`camera_traps.css`, `?v=46`). The CT `.btn` takes its blue background from style.css.
- Tests in `tests/test_ct_manage_locations.py`; full suite 2736 passed.
- Harness `scripts/pam_locations_ui_harness.py` now also serves the CT page.
- Not deployed. shared-ct is also used by myproject: bump the pointer there too.

## 2026-11-03 CT contributors: default order by last week

- `/contributors` now opens sorted by the "Week" column (`d_week`) descending instead of
  all-time total. Ties go to `total DESC`, then `user_id` for a stable order.
- Order is set server-side in `query_contributor_stats` (`routes.py`), because the `#`
  column is `loop.index` and would be scrambled by a client-side re-sort. The header arrow
  (`sorted-desc`) moved from "Total" to "Week" in `contributors.html`. Click-to-sort is unchanged.
- Tests: `tests/test_ct_contributors.py` (week beats total, week ties broken by total);
  35 passed (`logs/pytest_contributors_week_order_20261103.log`).
- Deployed 2026-11-03: biomon (d2debbb) and myproject (14aa92f, its suite 233 passed),
  both HUP-reloaded. Prod check: 29 rows, Week column non-increasing, arrow on Week;
  myproject admin smoke of `/api/next-observation-for-identification` and `/contributors` 200.

## 2026-11-03 CT /identify: stale page says "reload" instead of a JSON error

- Report: after stepping away from /identify, submitting showed "Помилка збереження:
  Unexpected token '<', "<!doctype "... is not valid JSON". Not the database: Flask-WTF's
  CSRF token expires after `WTF_CSRF_TIME_LIMIT` (default 3600 s) and Werkzeug answers 400
  with an HTML page (lowercase `<!doctype` is Werkzeug's, our templates use `<!DOCTYPE`).
  An ended login gives the same symptom (fetch follows the redirect to the login page).
- Root cause: `WTF_CSRF_TIME_LIMIT = None` in biomon `config.py` and myproject
  `app/config.py`. The token stays bound to the session, it just no longer expires on a clock.
- biomon `app/extensions.py`: `handle_csrf_error` answers JSON `{code: 'csrf_expired'}` for
  JSON/`/api/` requests; HTML forms keep the default 400 page.
- shared-ct `identification.html`: `readJson()` / `isStaleResponse()` / `showStalePage()`.
  Any non-JSON 400/401/403 or redirect to `/login` (and JSON `csrf_expired`) on submit, next
  series or the flag button shows "the page was open too long, answer not saved, reload?"
  with a confirm that reloads. Other errors keep their old messages.
- Side fix: the "choose a species or Пусто" alert showed `&#34;` instead of quotes
  (autoescaped `_()` inside a JS string); now `|tojson`.
- Tests: `tests/test_ct_identify_stale_page.py` (5). Checked in the hotkeys harness with a
  stubbed fetch: HTML 400 and JSON `csrf_expired` give the reload prompt, a JSON validation
  error still gives "Помилка збереження: …".
- Deployed 2026-11-03: biomon (a5942b8) and myproject (fa04db9), ct 9547b00, both HUP-reloaded.
  Prod check: `WTF_CSRF_TIME_LIMIT` None in both; tokenless POST to
  `/api/submit-identification` gives 400 `application/json` `csrf_expired`; admin `/identify`
  200 with `readJson` and `pageStale` in the page. Pages already open must be reloaded once.

## 2026-11-03 CT /identify: counts for the AI group options

- Report: in the AI filter every species had a count, "Будь-який", "Не пусто" and
  "Лише тварини" had none.
- `ai_runner.get_ai_filter_options` (new) returns `{items, group_counts}`;
  `get_species_with_ai_predictions` is now a wrapper returning `items`. The same query
  also selects `s.kingdom` and `(SELECT COUNT(*) FROM cand)`. `not_empty` / `animals` are
  summed over species by the rules of `observations_subq_for_ai_group`; `''` ("any") is
  every candidate series, with or without a prediction.
- Page render and `/api/identify/ai-species` pass `group_counts`; template macro
  `group_count`, the JS rebuild uses `withCount`. The "any" option keeps its count through
  the mobile/desktop placeholder swap via `data-suffix`.
- Prod check (read-only, admin, no user filter): any 56239 = pending total; not_empty 7168
  vs filter 7165, animals 5392 vs 5389. The 3 come from a pre-existing ambiguity: AI
  predictions are per photo, and in 8 pending series the top model's photos disagree
  (e.g. two "empty", one animal). DISTINCT ON picks an arbitrary row there, and the list
  and the filter can pick differently. Not fixed here.
- Tests: `tests/test_ct_identify_ai_group_counts.py` (4); route test patch updated in
  `test_ai_species_cascade.py`; harness stub updated. 419 identify/AI tests passed.
- Deployed 2026-11-03: biomon (fd9f803) and myproject (7953e18), ct ebcbf61, both
  HUP-reloaded. Prod admin check: `/api/identify/ai-species` 200 with group_counts
  {any 56015, not_empty 7118, animals 5346}; `/identify` renders the counts in the options.

## 2026-11-03 CT /identify: submit button shows only the count while counting

- "Надіслати 136/216" ran out of the button on long series. While frames are unseen the
  button now shows just `136/216` (`#submit-label` hidden in `updateSubmitGate`); the word
  comes back once every frame was seen. Test in `tests/test_ct_identify_view_all.py`;
  checked in the hotkeys harness (`1/6` → `Надіслати`).
- Deployed 2026-11-03: biomon (ce17933) and myproject (c161d85), ct 43e02fb, HUP-reloaded;
  admin `/identify` 200 with `submit-label`.

## 2026-11-03 CT /upload-video: capture time from the file, typed in where there is none

### What the archive actually holds
Surveyed all 949 clips in `F:/20_Phototraps_photos/1 - Просортовані` (exiftool, header
only) plus the five new `SYPR*.MOV` on the desktop:

| Camera | Clips | Date in the file | Meaning (checked against the overlay) |
|---|---|---|---|
| SYPR MOV, H.264 1280x720 | 5 (desktop) | QuickTime `mvhd` created | **start** of the clip (overlay 06:53:40, meta 06:53:41) |
| NVTIM MOV, H.264 1920x1080 (Верещицьке) | 521 | QuickTime `mvhd` created | **end** of the clip (overlay 12:07:33..43, meta 12:07:43) |
| UOVision AVI, MJPG 640x480 (Ставчанське) | 427 | none, no IDIT, no EXIF in frames | -- |
| Fujifilm-style AVI (к. 1) | 1 | none | -- |

The value is the camera's local clock (QuickTime says UTC; these cameras ignore that).
File modification time is unreliable as a fallback: several folders carry one identical
mtime for every clip (copy time), and where it is the camera's, it is end-of-clip and
shifted by an hour by Windows' FAT/DST conversion.

### What changed
- New `video_metadata.py` (shared-ct): parses the `moov/mvhd` of MP4/MOV and the head
  of an AVI (IDIT chunk, avih duration). Flags factory-default years (< 2005) and the
  future as implausible but still reports them.
- Browser (`video_slice.js`): `containerHeader(file)` sends only the moov box (3-8 KB on
  the samples) or the first 256 KB of an AVI; `firstFrame(file)` cuts frame 0 cheaply
  (AVI: first 4 MB, else one seek).
- New endpoints (admin, as the rest): `POST /api/video/metadata` (parse header, writes
  nothing) and `POST /api/video/sign-clip` (signs an operator-confirmed start; sources
  `metadata` / `manual`; refuses implausible times; logged with source).
- Page: step 2 is now "Час зйомки". Default mode: date from metadata, else typed in.
  The table shows the first frame (click = full size) beside an editable start time with
  a source badge. Setting "Час у метаданих позначає: початок / кінець запису" (default
  start) shifts metadata times by the clip duration. A clip without a date shows the
  file mtime as a clue only, never prefilled. Upload waits until every clip has a time.
  Typed times survive switching modes. The overlay reader (calibrated camera) is kept as
  the second mode, unchanged.
- Clips are now cut one at a time during upload and their frames dropped afterwards (the
  old flow kept every clip's frames in memory).
- **Default is now "Лише мініатюри"** (was "Зберігати" originals).
- Frame names use UTC-naive arithmetic, so a DST change in the browser zone cannot shift
  them.

### Alternatives rejected
- Parsing the header in JS: simpler, but the server-side parser is covered by pytest and
  reusable by scripts.
- Prefilling from file mtime: too often the copy time.
- Auto-detecting start vs end: no field in the header distinguishes SYPR from NVTIM; a
  person comparing with the first frame does it reliably.

### Verification
- Real headers: SYPR0001/0002, NVTIM IMAG0012/0016 read correctly; UOVision and Fujifilm
  AVI give duration and no date.
- Harness `scripts/video_upload_ui_harness.py` (launch config `video-upload-ui`, port
  5080, no DB; real metadata/sign-clip/token check, stubbed storage). Five real clips (3
  MOV, 2 AVI): metadata filled for MOV, AVI asked for a time, end-mode shifted NVTIM to
  match its overlay, upload stored 40 frames with the expected times and
  `save_original=false`.
- Tests: `tests/test_ct_video_metadata.py` (new), access tests cover the two new endpoints.

### Deploy
No migration, no packages. shared-ct → pointers in biomon and myproject.

## 2026-11-03 Check: frames cut from video at Єланецький степ (user Prylutskaa)

Read-only (`scripts/probe_recent_uploads.py`). Location 3270 "точка 1", institution 21
ПЗ "Єланецький степ":
- batch a63eef06 (2026-10-30): 12 frames `output_0..11.jpg`, all with the **same**
  capture time 2026-05-31 12:26:12, one series 132144 (pending). Stored fine, but the
  frame order inside the series is wrong: same-second photos are ordered by file name
  (`SERIES_PHOTO_ORDER_SQL`, `COLLATE "C"`), so the sequence is 0, 1, 10, 11, 2 ... 9.
- batch 1e3a8a9a (2026-08-07): one photo `cat_2026-07-17.jpg` without EXIF, stored with
  the 1900 placeholder, archived (observation 127831). Its real date is only in the name.
- The Тарутинський степ uploads by the same user (July, `SYPR*.JPG`, 4196 photos) are
  ordinary photos with sane times.
Nothing was changed in the database; fixes await the user's decision.

## 2026-11-03 "1900" start year on the species-trends page

**Cause.** Photos without EXIF are stored with the 1900-01-01 placeholder (on purpose, so
they stay visible on /identify). Nothing kept verified placeholder series out of
`_calculate_monthly_activity`, so they reached `location_monthly_activity` →
`species_yearly_trends` (also a 1900 point in Mann-Kendall), and the year list on
`/analysis/species-dashboard` starts at the minimum year of that table.

**Where** (`scripts/probe_implausible_dates.py`, read-only, log
`logs/probe_implausible_dates_20261103.log`): 3 series, no other implausible dates.
- obs 88709, archived, loc 1580 Pushcha Radzivila NNP_2709, 50 photos
  `photo_N_2026-01-18_HH-MM-SS.jpg`, Vulpes vulpes (2 verifiers). Deployment 2025-08-11 ..
  2025-10-06, QC "uploaded data is not raw: only 50 items". The names are export
  (Telegram-style) times, not capture times: the true dates are not recoverable.
  This is the series that produced 1900 on the trends page.
- obs 127831, archived, loc 3270 "точка 1", `cat_2026-07-17.jpg`, Felis silvestris. Date
  only in the file name, no time.
- obs 96448, pending, loc 1537 Vyzhnytskyi NNP_2201, `cuddeback.jpg` marked empty
  (likely the date-control shot). Not in analytics while pending.
Dates in the DB were NOT changed: inventing a capture time is worse than excluding the
series. Fixing 127831 to 2026-07-17 (noon) is possible if the user confirms.

**Guard** (shared-ct 24c6ef1):
- `validity.valid_capture_time_clause()` / `plausible_years()` / `MIN_VALID_CAPTURE_YEAR`
  (bound = `utils.EXIF_MIN_VALID_DATE`, upper today+2d).
- `_calculate_monthly_activity`: trap days and detections count only plausible photos,
  so trends, seasonal charts and MK tests are clean after the next recalculation.
- `species_dashboard`: year list filtered with `plausible_years`; `api_species_dynamics`
  clamps `start_year` to 2010. Works immediately, even before recalculation.
- Test: `tests/test_ct_implausible_dates.py`. Full suite: 2785 passed, 1 flaky PAM test
  (passes alone), log `logs/pytest_implausible_dates_20261103.log`.

**Deploy:** no migration. shared-ct → pointers in biomon and myproject, HUP, then press
"recalculate analytics" so the stored 1900 rows disappear.

**Follow-up (user approved):** obs 127831 / photo 866321 set to 2026-07-17 12:00 (date from
the file name `cat_2026-07-17.jpg`, time unknown → noon), observation series start/end
likewise. Log `logs/fix_obs127831_date_20261103.log`. Counts in analytics after the next
recalculation. obs 88709 and 96448 left on the placeholder (no recoverable date).

## 2026-11-03 Deployed video metadata mode; Єланецький степ video frames deleted
- Deployed: biomon d6bc232 (ct 6cb958e) and myproject d404457, both HUP-reloaded.
  Prod admin check: `/upload-video` 200 with the metadata mode and "Лише мініатюри"
  selected; metadata/sign-clip routes registered; myproject CT APIs 200.
- At the user's request deleted batch a63eef06 (Prylutskaa's 12 self-cut video frames,
  location 3270): 12 ai_predictions, 12 identifications (her own), 12 photos, series
  132144, the batch row, 12 thumbnails (no originals existed). Script
  `scripts/delete_upload_batch.py` (dry run by default, refuses mixed series and
  favourites); output in the server's `logs/delete_batch_a63eef06_20261103.log`.
- Not touched: photo `cat_2026-07-17.jpg` (batch 1e3a8a9a, 1900 date, archived).
- The page stays admin-only.

## 2026-11-03 PAM species dashboard -> sample-upload deep link
- Owner: while looking at a species' seasonal dynamics on `/pam/pam_detailed`,
  verify exactly that subset without re-entering the filters on
  `/pam/verification/sample-upload`.
- `pam_detailed`: admin-only button "Нарізати сегменти для верифікації". It
  takes the APPLIED filters and the locations on the map (after institution,
  biotope and min-detections filters, from `get-unique-points`), and opens
  `sample-upload?source=detailed&species=&location_ids=&conf=&model_id=&date_from=&date_to=`
  in a new tab. Combined mode disables it (no single model to sample for).
- Sampler: new optional exact period `date_from`/`date_to` (inclusive days,
  same semantics as the dashboard's `DATE(r.datetime_start)` filter, written as
  index-friendly bounds). `/prepare` validates it (both or neither, ISO, from<=to,
  else 400; garbage is NOT silently dropped since that would widen the sample).
  Month/year cannot express a contiguous period like 3 Nov 2025 - 3 Nov 2026.
- Sample-upload prefill extended, backwards compatible with the co-occurrence
  links (`location_ids, species, year/month, conf`): new `conf_max`, `model_id`,
  `date_from/date_to` (month/year selectors disabled while the period holds,
  reset button restores them), banner text per `source`. Institution: one that
  holds ALL requested locations, else "all" (old code took the first location's
  institution, which hid locations of other institutions; single-location
  co-occurrence links resolve the same as before).
- Rejected: approximating the period with month+year (pulls extra months);
  targeting segment-window (cuts everything, cap 200; a stratified sample is the
  right default for "can I trust this chart"; could be added as a second button).
- Tests: `tests/test_pam_sample_window_filters.py` (+15). PAM suite 864 passed
  (`logs/pytest_pam_all_detailed_sample_*.log`). UI check without DB:
  `scripts/pam_sample_link_ui_harness.py` (port 5081, `/__login`): dashboard link,
  prefill, the body sent to /prepare, an old co-occurrence link, reset, combined mode.
- Deploy: no migration, no new packages. shared-pam -> pointer in biomon. Not deployed.
- **Deployed 2026-11-03:** biomon 87b447c (pam a27ae66), HUP-reloaded; myproject not
  affected (no shared-pam). Server log `logs/deploy_detailed_sample_link_*.log`.
  Prod checks as admin (read-only): button on `/uk/pam/pam_detailed`, period banner on
  sample-upload; `/prepare` with 2025-11-03..2026-11-03 for Locustella fluviatilis at
  location 402 returned 50 detections dated 2026-05-17..2026-06-25; inverted period 400.

## 2026-11-03 /upload-video open to managers
- All six video routes `role_required('manager')` (was admin); hub card under
  `can_upload or is_admin`. process-frame now calls `_batch_access_error(batch_id,
  location_id)`, so frames land only on locations the user manages (the location list on
  the page was already scoped by `manage_institution_ids`). Calibration profiles stay
  shared between all users.
- Why now: the time is shown (metadata or typed, beside the first frame) before anything
  is written, which removes the reason for admin-only.
- Tests: access tests inverted for managers, a new test for the location scope. Full
  suite 2835 passed, 1 failed (`test_pam_verification_unknown`, "no such table: user",
  passes alone: an existing order-dependent flake, not this change).

**Deployed 2026-11-03.** The code went live with the parallel video deploy (biomon d6bc232,
shared-ct 6cb958e, both apps HUPed 12:30–12:36). Analytics recalculated from the server
(`/tmp/recalc_ct.py`, a standalone process, so HUPs do not touch it; log
`logs/deploy_recalc_no1900_20261103_1232.log` on the server): RESULT True, status completed.
Before: min year 1900 in both tables, 186 trend rows < 2010. After: min year 2020, 0 rows
< 2010, 5440 trend rows. The SSL traceback after RESULT is pool cleanup at interpreter
exit (connection already closed by the server), harmless. The species-dashboard page has no
1900 option. Note: the first launch from /tmp failed with "No module named app" (needs
PYTHONPATH=/var/www/biomon).

## 2026-11-04 — Search Console performance check (biomon.app + yurastrus.dev)

Read the two "Performance on Search" exports (web search, 02.08–03.11) against the
open Notion tasks. No code changed.

- **yurastrus.dev:** the post-17.08 dip was temporary and not caused by Stage 2
  robots. Impressions/day 21.9 → 8.4 (Sept) → 15.6 / 11.6 (Oct), position steady
  ~9; impressions come from content pages (webmaps/roztochya-snr, articles), not
  dashboards. Biggest opportunity: query "карта пз" 530 impressions, 0 clicks.
  Sitemap fix B1 is live (42 URLs).
- **biomon.app:** growing (second half of October 88 impressions, 8 clicks;
  position 30–40 → 6–11). Brand query "biomon" sits at position 12.7.
- **Stage 2 gate is stale:** it said "enable when indexed ≈ 12 (sitemap size)",
  but the sitemap now has 50 URLs because docs pages were added. New criterion:
  the Coverage report shows the CT/PAM dashboards under "Excluded by noindex".
  `X-Robots-Tag: noindex, follow` confirmed live on dashboard URLs.
- Still open: Stage 2 decision and yurastrus 5xx = 9 both need the Coverage
  ("Pages") export, not Performance.

### Same day, Coverage exports (data up to 23.10): correction

The "Stage 2 gate is stale" note above was wrong. The gate **was met on 22.09**:
indexed fell 22 → 19 → 17 → 16 → 13 → 11 and stayed at 11 until 19.10 against
12 sitemap URLs, i.e. the dashboards had left the index; nobody enabled Stage 2.
On 20.10 the docs module added 38 URLs and indexed jumped 11 → 49 against 50
in the sitemap. All 50 sitemap URLs return 200 without noindex (probed 04.11).
**Stage 2 robots can be enabled now** (it changes crawling, not indexing; the
dashboards are already noindex).

yurastrus.dev (myproject): crawled-not-indexed 56 759 → 4 485; indexed 30 of 42
sitemap URLs. 5xx = 9 with validation "Not started"; all 42 sitemap URLs return
200, so the next step is "Validate fix" in GSC, not nginx logs. New mismatch:
`/{en,uk}/remote-sensing/gbif-viewer/` is in the sitemap but serves
`noindex` (route `gbif_viewer` shadows `tool_detail` and is not in
`INDEXABLE_ENDPOINTS`).

### Same day: Stage 2 enabled and deployed

- biomon `f48f301`: Stage 2 `Disallow` rules for CT/PAM dashboards are active
  (`app/seo.py`); `tests/test_seo.py` now asserts them and adds
  `test_robots_txt_never_blocks_a_sitemap_url`. seo+docs tests: 74 passed
  (`logs/pytest_seo_stage2_20261104.log`).
- myproject `e530fd0`: `remote_sensing.gbif_viewer` added to
  `INDEXABLE_ENDPOINTS`; new test matches every sitemap URL to its endpoint.
  Full suite 234 passed, 2 skipped; the new test fails without the fix.
- Deployed both (git pull + HUP). Live: robots.txt has the 5 rules,
  landings/docs 200, gbif-viewer serves `index, follow`.
- Left for the owner: "Validate fix" in GSC for yurastrus 5xx/403/4xx.

## 2026-11-04: Site-wide error-message and logging audit (Step 1-2, no code changes)

- Source: planning task "biomon: аудит і покращення всіх повідомлень про помилки"
  (Notion, created 2026-07-09). Still relevant: the upload-fast reference
  (`describeAjaxError`, `[ct-upload]`) never spread; only CSRFError has a global handler.
- Read-only audit by 4 parallel agents (CT server, PAM server, client JS, core +
  admin/auth/sdm/backup); key claims spot-checked in code.
- Output: `error_audit/ERROR_AUDIT.md` (root causes, P1 shortlist, convention,
  phased plan, open questions) + appendices A-D with file:line registries
  (328 rows, ~84 P1).
- Main root causes: logging never configured (prod level WARNING, stray
  `basicConfig` in CT/PAM analytics calculators); no global error handlers;
  expired session on AJAX = 302 to HTML login (~55 fetch sites break in `r.json()`);
  no request id / user in logs; no shared client error helper.
- Notable data-integrity P1s: CT photo-processing errors logged at DEBUG
  (disk-full invisible), CT KDE bare except → zero activity curves, PAM CSV/ZIP
  import drops data silently, SDM empty import marked current.
- Next: owner reviews ERROR_AUDIT.md §5 open questions, then Phase 0-1
  (server checks + biomon core infrastructure). Nothing committed (public repo).

## 2026-11-04: Error infrastructure Phase 0-1 (biomon core), not committed

- Owner approved the audit plan (all 4 open questions: yes).
- Phase 0 (server, read-only): TRUSTED_PROXY_COUNT=1 + nginx proxy_params OK;
  nginx client_max_body_size 3096M, so Flask MAX_CONTENT_LENGTH stays unset.
  Optional nginx `proxy_set_header X-Request-ID $request_id;` left to the owner (sudo).
- Phase 1: `app/logging_setup.py`, `app/errors.py` (request id, global JSON/HTML
  handlers, `wants_json`, `log_and_respond`), `templates/errors/error.html`,
  CSRF handler JSON for XHR, `static/js/http_errors.js` + base.html include,
  `LOG_LEVEL` config, en translations (+ babel.cfg scans errors.py/extensions.py).
- Deferred: JSON 401 for AJAX (would degrade identification.html's stale-page
  prompt); goes with Phase 5 client migration. Details: error_audit/ERROR_AUDIT.md §4a.
- Tests: baseline 2841 passed / 44 skipped; after 2866 passed / 44 skipped
  (+25 in tests/test_error_infra.py). Browser harness
  `scripts/error_infra_ui_harness.py` (port 5082): 13/13 PASS. Production log
  format checked: one line per record, rid/uid/ip/path, traceback for 5xx,
  calculators' basicConfig no longer changes level.
- Logs: logs/pytest_baseline_errorinfra_20261104.log, logs/pytest_errorinfra_phase1_20261104.log.
- Next: owner reviews diff and commits/deploys biomon; then Phase 1b (same
  infrastructure in myproject) BEFORE any shared-submodule change uses it.

## 2026-11-05: /identify responsive fix ("+ ще вид" wrapping on tablets)

- Report: on a tablet "+ ще вид" dropped to a line below "Особин / У вибране".
- Emulated 320-1920px in the browser harness (`scripts/identify_hotkeys_ui_harness.py`),
  uk + en. Found three problems:
  1. 993-1400px: species column was a bare `1fr` (224px at 1024) but the quantity
     row needs ~310px, so the button wrapped; "Пропустити" overflowed its button.
  2. <=992px (stacked): the flex column inherited `align-items: flex-start`, so the
     buttons and quantity row shrank to ~310px instead of full width.
  3. 320px phones: row cannot fit at all.
- Fix (shared-ct 1071464): `grid-template-columns: minmax(0,3.3fr) minmax(320px,1fr)`;
  `align-items: stretch` in the stacked layout; <=400px gives the button its own
  full-width row; EN label "+ another species" -> "+ species" (fits 320px); CSS ?v=52.
- Verified after fix: no wrap, no overflowing button, no horizontal scroll at
  320/375/414/768/820/993/1024/1180/1280/1366/1920 (uk and en).
- Tests: 3 new in tests/test_ct_identify_mobile_order.py; identify-related subset
  228 passed (logs/pytest_identify_responsive_20261105.log).
- Deployed 2026-11-05: biomon a87cc18 + myproject 5d7e5d8 (shared-ct 1071464), HUP both;
  /uk/camera-traps/ 200 on both, live CSS ?v=52 has the new grid rule.

## 2026-11-05 — SMM_2024 Carpathians upload triage (data ops, no code)

- Source: `CT_LocationARD_Dataset_2026-10-23_11-27.xlsx`, sheet SMM_2024, filter ISH=`ready for upload` & biomon=`not uploaded` → 47 deployments.
- Local photos (`F:/20_Phototraps_photos/4 - FZS/Ukraine - Carpathians`) cover only 11 of them: KBR 1708, 1711, 1714, 1718, 1721, 1722, 17270, 17280, 17290; ZK 1106; Uzh 2008. Karpatskyi NNP, Synevyr, Verkhovynskyi, Vyzhnytskyi not on disk.
- Today's 107-photo batch `4e4e7e38-…` = folder `2002` (2024 data) uploaded to location 1524 `2025_Summer_Uzhanskyi NNP_2002` (wrong year). Same 107 files already exist in location 1199 `2024_Summer_Uzhanski NNP_2002` (batch c4a4c090). Duplicate: 22 observations pending, 0 identifications. DELETED on user request (2026-11-05): 107 ai_predictions, 107 photos, 22 observations, 1 batch row in one transaction; 107 thumbnails removed from pending_photos/thumbnails; photo_count of 1524 recomputed. Original 2024 copy (batch c4a4c090, 107 photos) untouched. Log: logs/delete_dup_batch_4e4e7e38_20261105.log.
- Uzh 2008 clock: date set dd/mm and AM/PM flipped (first frame shows "12/6/2024 12:14 AM" in daylight; last "4/17/2025 11:13 PM" in daylight). Correct offset = −177 days −12 h → 2024-06-12 12:14 … 2024-10-22 11:13 (matches sheet).
- ZK 1106: camera clock ~+2h06m ahead of real time (sheet: set 11:50, control 09:44) → offset −2 h 6 min.
- DB has two location sets per PA for 2024 Summer (old misspelled names created 2026-05-27 holding most data, e.g. `Uzhanski`, `Zacharovany Kraii`, `Verkhovinski`, `Vyzhnystki`; and correctly spelled ones created 2026-06-30, mostly empty). Both have deployments rows. Needs a decision/merge.

## 2026-11-05: /upload-fast map, stacked pins fan out + two-thumb photo-count slider (DEPLOYED)
- Problem: locations a few metres apart covered each other on the map, the lower pin could not be clicked. The photo-count filter was two separate sliders whose values were swapped when they crossed, so the user read them as reversed (upper limit on the left).
- `app/camera_traps/static/js/marker_spread.js` (new, shared-ct): fans a stack into a circle (spiral above 9 pins) with thin legs to the true point. From zoom 15 every stack fans automatically; below that a click on a stacked pin fans it instead of selecting, the next click selects. True coordinates kept in `marker._ctHome`; rebuilt after filters (`spread.refresh()`) and on zoom. Selected (red) pin gets zIndexOffset 1000 so it is on top of its stack.
- Count filter: one track with two thumbs (`.dual-range`), thumbs clamp instead of swapping; green fill between them. New aria labels translated (CT domain).
- Rejected: Leaflet.markercluster/OverlappingMarkerSpiderfier, extra CDN dependency and unclear behaviour with markers hidden by filters; a ~150-line own module is enough.
- Checked in browser with `scripts/upload_fast_map_ui_harness.py` (port 5081, `/__login`, fake stack of 4 + pair). Tests `tests/test_ct_upload_fast_map.py`; pytest log `logs/pytest_upload_fast_map_20261105.log` (48 passed).
- Commits: shared-ct cad8216, biomon ae8f1fa, myproject pointer bumped. Deployed both (pull + HUP), smoke: upload-fast 200 as admin with the new script, ct-static JS 200, myproject CT API 200.
- Duplicate locations merged (same day, on user request). 56 pairs: legacy sheet "Data 2023-2024" names (created 2026-05-27) vs per-campaign SMM_2024 names, same point (0–1.3 m). Keeper = location of the deployment listed in a current sheet (SMM_2024 spelling). Moved 1654 observations, 14 upload batches, 56 legacy deployment rows (re-pointed, not deleted) to keepers; institutions/biotopes unioned (were identical); 56 `location_merge_log` rows; duplicates deleted; keeper photo_count recomputed. 0 orphan deployments after. Script: `scripts/merge_duplicate_ard_locations.py` (dry run default, `--apply`; re-run now finds 0 pairs). Logs: `logs/merge_duplicate_ard_locations_{dryrun,apply}_20261105*.log`, moved-id backup `logs/merge_duplicate_ard_locations_backup_20261105_1337.json`.
- Left: location_stats / monthly activity of keepers are stale until the admin "recalculate analytics" run. Each keeper now has two deployment rows (legacy + SMM_2024) for the same campaign; harmless for QC (worst-flag rule) but shows twice in manage-deployments. Do NOT re-run `import_deployments --create-locations` with the legacy sheet: it would recreate the legacy-named locations (name index). Plain import binds legacy names to keepers by coordinates.
- Uploads for 2008 / 1106 go to 3216 `2024_Summer_Uzhanskyi NNP_2008` and 3241 `2024_Summer_Zacharovanyi Krai NNP_1106`.
- Uploaded server-side with new `scripts/server_upload_folder.py` (same path as /upload-fast: create_upload_batch → process_single_photo → SQL grouping; thumbnails only, like the page default; photos tar'd to ~/tmp_upload_*, removed afterwards):
  - Uzh 2008 → 3216, batch d2de31dd, offset −15249600 s (−176 d −12 h; user decided install = 12 June). 1521 photos (1387 trigger + 134 lapse), 274 series, 2024-06-12 12:08 … 2024-10-23 11:13. Note: with this choice removal falls on 23.10, while the deployment row/Excel says end 22.10 (and PA report says start 11.06); Excel end_date should be 23.10 or the last day becomes an "orphan" (still counted valid).
  - ZK 1106 → 3241, batch 2c533ef9, offset −7560 s (−2 h 6 min, from control photo: camera 11:50 vs phone 09:44). 57 photos, 10 series, 2024-07-14 09:53 … 2024-11-14 09:44.
  - Logs: `logs/server_upload_{1106,2008}_20261105.log`.
- KBR (Karpatskyi BR) SMM_2024, 9 cameras uploaded server-side (offset 0, thumbnails only), log `logs/server_upload_kbr_20261105.log`. All batches completed, 0 skipped/failed:
  1708→3183 93 ph; 1711→3184 229; 1714→3185 228; 1718→3186 372; 1721→3189 159; 1722→3180 45; 17270→3187 251; 17280→3188 264; 17290→3182 241 (= 1882 photos).
  - 1718: excluded 287 files from 3–17 June (pond by a house, different site, likely pre-deployment test; no deployment covers it). Kept from install 2024-08-11 13:32 on (incl. lapse).
  - 17280: both card parts uploaded (part 1 to 05.09 13:54, part 2 05.09 13:56 → removal 13.10, grey frames 14.10). Excel end 05.09 only covers part 1; photos after it are outside the deployment interval (counted valid as orphans). Excel end should be ~13.10.
  - 1722: includes renamed "2частина (N).JPG" frames (14.08, 06.10); Excel end 14.08.
  - 1708: no clock control photo; first frame 09:36 vs Excel 08:16, no shift applied.
  - 1721 / 17280 Cuddeback M4V videos (300CUDDY) not uploaded (browser cannot cut mp4v).
  - 1703 (folder present) not uploaded: ISH status NA in Excel.

## 2026-11-05 — WLCM_2023-24 prep (Uzh 2010, Gorhany 2306, Skole 16 cams); photos not yet on disk

- Targets (ISH ready / biomon not uploaded): Uzh 2010 → 3157; Gorhany 2306 → no own deployment/location in DB (see below); Skole 0302–0317 (16) → 3160–3174 (DB names unpadded, e.g. `…_310`).
- Merge script extended: legacy `2023_Winter_` prefix = `2023-2024_Winter_`; camera ids compared without leading zeros; pairs where BOTH locations hold observations are skipped (possible double upload). Second apply: 54 empty legacy duplicates merged (0 observations moved), 0 orphan deployments, merge_log now 110 rows. Backup `logs/merge_duplicate_ard_locations_backup_20261105_1423.json`.
- Open issues found:
  - Skole 2024 Summer 0302 and 0304 uploaded TWICE (locations 41/1275 and 39/1276; 13.03.2026 and 11.09.2026), both copies identified (~2000 identifications each for 0304) and archived. 0316: 40 has data, 1274 empty. Not touched; needs a decision which copy to drop.
  - Uzh 2010 winter: Excel coords identical to 2013 (48.923804, 22.459030); location 3157 shares the point with 188 (2013, 141 obs). True 2010 coords unknown.
  - Skole 0309 winter: Excel longitude NA; DB location 3168 has lon = lat (49.06088), i.e. wrong.
  - Gorhany 2306: Excel row `2023-2024_Winter_Gorhany NR_2306` has the coords of location 139 `…_23060` (6 obs / 108 photos uploaded 2026-05-04, 30.11.2023–03.04.2024) while Excel says 2306 not uploaded. Also 2302 comment: "camera id is 2306 but in original upload it is on 2302 folder". Must compare with the folder before uploading.
  - KNNP winter 2023-24 legacy pairs (11807–12003, 18002) and Verkhovynskyi `_NA` left unmerged: neither name is in the current sheet.

## 2026-11-05 — Double-uploaded CT photo sets removed (user approved groups 1 and 2)

- Detection: photos with identical (original_filename, captured_at) in different locations, ≥5 per pair; thumbnails compared with an average hash where still present (most archived thumbnails are gone); then checked against each location's deployment interval.
- `scripts/remove_duplicate_ct_data.py` (dry run default, one transaction, prod nightly dump ct_db_backup_20261105_023001 is the restore point). Report with all deleted ids: `logs/remove_duplicate_ct_data_20261105_1446.json`; log `logs/remove_duplicate_ct_data_apply_20261105.log`.
  - Group 1 (same card twice, same camera-season): deleted copies 1276 `2024_Summer_Skolivski Beskydy NNP_304` (911 photos, 219 series, 1996 identifications) and 1275 `…_302` (224 / 138 / 475); their deployments re-pointed to keepers 39 / 41; locations removed with merge_log rows.
  - Group 2 (another season's photos re-uploaded with the next card): series entirely outside the location's deployment interval (±1 day) deleted from 1442 (111 photos), 37 (174), 36 (159), 1504 (57), 118 (147), 117 (33), 1492 (33). The same photos remain in their own season's location.
  - Empty duplicates merged: 1274→40 and 8 KNNP winter legacy pairs (1140–1160 → 3138–3153/166/167).
  - Server: 413 thumbnails removed (rest already cleaned), 0 raw.
- After: 0 orphan deployments, 0 orphan photos. Remaining overlaps (NOT touched, need a human look): Cheremoskyi 2023 Summer 1602/1606 (104/105, 434 shared, thumbnails partly exist), KBR winter 24-25 1702/1711 (1370/1376, 87 = all of 1702), Synohora 2613 (1555) lapse overlaps with 2612 and 2604; small lapse-only overlaps 89/1552 and 1423/1432 likely coincidental.
- Keeper photo_count shows only non-archived photos (39 → 0, 41 → 9): expected, archived series are not counted by that formula. Analytics must be recalculated (admin button).
- Cheremoskyi 2023 Summer 1606 (loc 105) held camera 1602's card too (shared frames stamped "1602"; 1602 trigger count 432 = Excel). `remove_duplicate_ct_data --only shared --apply`: deleted from 105 the 38 series / 434 photos (496 identifications, 277 behaviour tags, 390 AI predictions) that consist only of photos also in 104; 104 untouched. Report `logs/remove_duplicate_ct_data_20261105_1455.json`. Note: 1606's own frames are stamped "1024" (camera id misconfigured, QC note).

## 2026-11-05 Archive videos (Ставчанське) uploaded as frames, server-side

- Source: `F:/20_Phototraps_photos/1 - Просортовані`, 949 clips. Locations, capture times and the
  full analysis are in the archive's `_work/WORKLOG.md` (same date); plan `_work/video_upload/plan.csv`.
- User decision: upload Ставчанське only. Верещицьке (520 NVTIM MOV, loc 25) NOT uploaded: 519 clips
  have a photo of the same camera within 2 min (hybrid photo+video mode), so the events are already in
  biomon and frames would double-count detections. к. 1 ЯНПП installation clip skipped likewise.
- UOVision AVI time is burned into the frame only: template OCR + every value checked by eye
  (8 OCR errors 3↔8 on night frames fixed, 43 typed in). 2021 clips sat in archive year folder 2025.
- Frames cut locally with ffmpeg, 1 per second, named `<clip>_<HHMMSS>.jpg` like the page; the
  overlay agrees with the name to ±1 s (overlay clock not frame-locked, same as the page's even step).
- New `scripts/server_upload_video_frames.py`: manifest `file,captured_at` → one batch per location,
  `process_single_photo(..., captured_at_override=...)`, thumbnails only, then SQL grouping. Run on the
  server as user 1 (yurastrus). Log on the server `logs/server_upload_stav_video_20261105.log`.
  | loc | batch | frames | series | period |
  |---|---|---|---|---|
  | 27 к. 20, в. 3 | d9bf9c9c | 240 | 23 | 2021-04-12 .. 2021-08-03 |
  | 26 к. 20, в. 1 | c736e88c | 15 | 3 | 2021-04-28 .. 2021-05-11 |
  | 1 к. 27, в. 3 | a1d5f4e9 | 410 | 28 | 2021-04-11 .. 2021-05-13 |
  | 21 к. 32, в. 7 (archive "к. 26") | 6a30e5d6 | 1590 | 167 | 2025-08-13 .. 2026-03-08 |
  All batches completed, 0 skipped/failed; series pending for AI and verification. Server temp removed.
- Left: no deployment rows exist for these locations; analytics recalculation (admin button) to count them.

## 2026-11-05 — WLCM_2023-24 uploaded + shared ARD Excel marked

- Uploaded server-side (offset 0, thumbnails only), log `logs/server_upload_wlcm2324_20261105.log`, all batches completed: Skole 0302→3162 857, 0303→3163 207, 0304→3164 1002, 0306→3165 2065 (33 lapse in 200CUDDY2 were exact copies of 200CUDDY, rejected as duplicates by process_single_photo), 0307→3166 411, 308→3167 297, 0309→3168 446, 310→3160 614, 0311→3169 329, 0312→3170 265, 0313→3171 442 (155 summer-2023 frames 05.07–04.10.2023 before install 23.11 12:04 excluded), 0314→3172 277, 0315→3173 190, 0316→3161 294, 0317→3174 231; Uzh 2010→3157 79 (M4V videos skipped). Clocks match Excel within minutes; Excel 0317 start 23.11 vs photos 21.11 (same minute, Excel typo?), 0303 end 19.01 vs photos 20.01.
- Gorhany 2306: folder on disk is `23060`, 108 photos 30.11.2023–03.04.2024 = exactly what location 139 `…_23060` already holds (uploaded 2026-05-04). Not uploaded again; Excel status for 2306 is stale.
- Skole 0309 location 3168 still has longitude = latitude (49.06088); correct longitude unknown (park report has no coordinates).
- Shared workbook `…/04_Data/BioMonApp_DataUpload/CT_LocationARD_Dataset_2026-10-23_11-27.xlsx`: new `scripts/xlsx_set_cell_by_key.py` edits only the sheet XML (no openpyxl save, which would drop data-validation extensions etc.) and overwrites bytes in place (rename over the file is refused in the OneDrive folder). WLCM_2023-24 col I, 16 rows → `uploaded`. Verified: 71 of 72 zip entries byte-identical, exactly 16 cells changed. Backup `logs/CT_LocationARD_Dataset_2026-10-23_11-27.xlsx.bak_20261105_163035`.
- AI pause lease clear, no active batches; tmp files on server removed (42 GB free).

## 2026-11-06 — Vyzhnytskyi NNP SMM_2024 pilot

- Uploaded 1,114 JPEG thumbnails in 458 series to the four existing deployment locations. All batches completed with zero skips/failures: 2204→3235 (282 / 113, `9ce8a958`), 2205→3236 (264 / 136, `61d9ab61`), 2207→3233 (301 / 126, `88f56c8b`), 2208→3234 (267 / 83, `60a7cca9`). Production preflight found zero matching filename/time keys; no locations created.
- 2204: +4680 s confirmed by control frame `I_00010b.JPG` (camera 17:24, phone 18:42); corrected range 24 Jul 18:36 to 27 Oct 15:48. Other offsets zero. Excluded dates outside deployment days: 49 from 2205 (28 old and 21 on 26 Sep), six lapses 6–11 Oct from 2207, 2,585 earlier-season JPEG from 2208. Videos skipped.
- Shared workbook `SMM_2024!I142:I145` marked `uploaded` after DB verification; verified only these cells changed. Backup `logs/CT_LocationARD_Dataset_2026-10-23_11-27.xlsx.bak_20261106_152039`. AI pause clear, temporary server photos and archives deleted, 42 GB free.

## 2026-11-06 — SMM_2024 remaining parks, verified subset

- Loaded 3,796 JPEG thumbnails / 1,955 series across 18 existing locations. Karpatskyi NNP: 1801, 1806, 1808, 1809, 1810, 1812, 1815, 1817, 1819, 1820, 11808, 11812, 12007 (3,158 JPEG). Synevyr: 1901, 1904 (380 JPEG). Verkhovynskyi: DOB 1, BUR 2, BUR 3 (258 JPEG). Zero offsets; selection by inclusive Excel deployment dates. Excluded 22 JPEG outside those dates across the uploaded sets, including 16 May frames for 1904. Videos skipped. Active deployment locations and coordinates checked against Excel, filename/time preflight and postflight clear, all batches completed with exact staged counts and linked series. DB audit: `logs/smm_remaining/verified.jsonl`.
- Held 14: Karpatskyi 1804, 1813, 11806, 11809, 11810, 12001; Synevyr 1903, 1905, 1911, 1912; Verkhovynskyi 2302 (В8), PER1, PER2, DOB 3. Reasons include ambiguous clock differences, material discrepancies in file counts and dates, and files without usable EXIF. 1903 has ~12-hour discrepancies at both ends. DB retains older deployment dates than Excel for loaded 1809, 1810, 1815, 1820, 11812. In particular 1815 starts 05 Jun in corrected Excel/photos and 06 Jun in DB.
- Shared workbook updated only for the 18 verified deployment IDs, after dry run and backup `logs/CT_LocationARD_Dataset_2026-10-23_11-27.xlsx.bak_20261106_153424`. Reopened the workbook and compared XLSX entries and sheet XML to verify exactly 18 status cells changed. Server staged photos/archives removed, logs retained, AI pause clear, 41 GB free.

- Held set follow-up: sampled camera stamps and scenes. 1903 phone shows 12:09–12:10 while the camera shows 00:08–00:09. A constant +12 h would put the last frame on 06 Oct, one day after the Excel date. 1911 removal appears in daylight at camera 00:11 versus Excel 12:11, but earlier frames extend back to 05 Jun. 1912 has nine 15 Sep frames with the same camera stamp and scene as 14 Sep. 1813 `I_00041a.JPG` is unreadable. 11809 contains five bursts (15 JPEG) plus two lapse files. For 1804, 11810 and 12001 the last numbered trigger is respectively 71, 96 and 119, matching Excel n_photos, whereas the surviving burst ranges start at 12, 37 and 36. In Verkhovynskyi the folder `DOB1` shows the stamp `DOB3` and matches the DOB 1 installation time, while `DOB3` shows `DOB1`, has a different scene, and differs from the DOB 3 installation time. No additional import or status changes during this review.

- User authorized all 12 high-confidence matches. Uploaded 2,275 JPEG thumbnails / 1,145 series, all verified with exact staged counts, correct location/series links and zero filename/time duplicates. Audit `logs/smm_remaining/held_verified.jsonl`. Karpatskyi: 1804 233, 1813 197, 11806 182, 11809 17, 11810 299, 12001 360. Synevyr: 1903 34 (+12 h, last 06 Oct 10:37), 1911 14 (+12 h, only the documented period), 1912 162 (including nine confirmed 15 Sep frames). Verkhovynskyi: B8 456, PER1 208, PER2 113. Kept original timestamps for 11806 and PER2 because discrepancies do not support a whole-batch shift. Excluded 123 JPEG (tests, outside dates, corrupt or missing EXIF). Verified exactly 12 workbook statuses changed, backup `logs/CT_LocationARD_Dataset_2026-10-23_11-27.xlsx.bak_20261106_160107`. Temporary server JPEG/archives removed, AI pause clear. Remaining 1905 and DOB 3 require field confirmation.

## 2026-11-13 — PAM manage-locations: managers see only managed locations

- Report: a manager saw locations on `/uk/pam/manage-locations` where they hold no manager rights. Cause: since 2026-10-27 the page listed every location the user can *see* (read-only for non-managed ones), so a manager who is only a verifier in other parks saw those parks' recorders too. The service-mode status API (`/api/pam/locations-with-status`) and service history used the same visibility scope.
- Fix (shared-pam `cbd35ff`): `_location_page_institution_ids()` returns managed institutions for holders of the `manager` role, visible ones for plain `pam_verifier`. Used by the page, the status API and service history. The edit form already offered managed institutions only. Decision: plain verifiers keep their read-only view (the page is `pam_verifier`-gated by design); only managers are narrowed, as requested.
- CT `/camera-traps/manage-locations` checked: page, status API and service history already use `ct_access.manage_institution_ids`; no change needed.
- Tests: `tests/test_manager_scope_admin_pam.py` (old test encoded the read-only listing; replaced + 2 new). `-k pam`: 920 passed.
- Deployed 2026-11-13 (pull + HUP, no init scripts; log `logs/deploy_pam_manager_scope_*.log` on server). Prod check (read-only, view function as each manager with view-only parks): users 3, 15, 76 now see 2 / 61 / 74 locations, all editable, zero read-only.

## 2026-11-25 — Unverified timelapse (L__) series closed as Empty via DeepFaune

- Count (prod, read-only): 2,070 pending series contain `L__` timelapse photos and have no human vote (3,094 photos, 114 locations); 1,974 are timelapse-only, 96 mix one timelapse frame with motion frames (left alone).
- DeepFaune (site series-pick rule) calls 1,598 of the 1,974 Empty with every frame >= 0.98; 376 have another answer.
- Evidence: of 42,782 already verified timelapse-only series with DeepFaune Empty >= 0.98, people closed 42,781 as Empty (one "cannot identify").
- Closing path: one Empty vote from yurastrus (ID 1, Empty weight ~0.997) + DeepFaune 0.51 x score passes threshold 1.5 when score >= ~0.987; all 1,598 pass. Note: prod ct_settings threshold is 1.5, not 1.49.
- Tool: `ct-expertise-verifier` (sibling repo, commit `feab7ea`) got a DeepFaune-only mode: pending, no votes, timelapse-only, Empty on every frame >= min score; expected status from biomon `closing_decision`. 12 tests pass. Submissions go through the normal web endpoint with the user's password (typed by the user).
- Trial: user submitted 10 series (138333, 138680, 138158, 137627, 137505, 137538, 138590, 138575, 139187, 138514); all `completed`, Empty, 1 photo each. 1,588 remain. Nightly cleanup will archive them.
- Next: run the remaining 1,588 from the GUI in batches if the trial looks fine on the site.

## 2026-11-26 — Tetiana Kornienko's offline owl verdicts entered as PAM votes

- Owner's request: Tetiana Kornienko (user 14, `sovionysh`) got 14 full
  5-min recordings instead of segments, identified them in third-party
  software and appended the species found to each file name
  (e.g. `VERBUKY_20260419_202002_B bubo.wav`; 12 "B bubo" (4 also with
  S aluco, one "M+F"), 2 "A funereus"). Fill her verdicts into the database
  for Bubo bubo / Aegolius funereus segments of those recordings.
- Matching: recording stem → `recordings.filename` → segments via
  `recording_id` (or the stem in `segments.filename`). All 14 recordings
  found; 68 target segments (Bubo bubo 18, A. funereus 50), location
  VERBUKY, VERPRALIS2, VERCENTER. Probe: `scripts/probe_tetiana_owl_segments.py`
  (read-only), output in `logs/probe_tetiana_owl_segments_20261126.log`.
- Finding: she had already voted in the app on 64 of the 68 segments
  (15–16.11.2026), all "yes" except segment 31860 (A. funereus, she voted
  "don't know" = 2). Only four Bubo bubo segments had no vote from her
  (31916, 31908 in VERPRALIS2_20260307_031500; 31902 in
  VERPRALIS2_20260312_061102; 31933 in VERBUKY_20260413_044202).
- Done: `scripts/apply_tetiana_owl_votes.py --apply` inserted a positive
  vote from user 14 on those four (dry run first, committed). Trigger set
  them to vc=1, pos=1, still pending (need a second verifier). Log:
  `logs/apply_tetiana_owl_votes_20261126.log`.
- Not touched: 31860 (her explicit in-app "don't know" was left as is, the
  owner decides). Caveat: a file-level verdict says the species is somewhere
  in the 5 min, not necessarily inside a given 3-s segment.
- Open: 23 A. funereus segments are split 1:1 (owner, user 1, voted "no";
  Tetiana "yes") and stay pending until a third voter.

## 2026-11-26: a list of windows in one link (segment-window cutter + verification queue)
Request: the author had to open dozens of segment-window links for the #30 pygmy-owl truth set. Added an optional
`windows` parameter (`LOC@FROM/TO;...`, `_parse_windows_arg`, max 300) to `/pam/verification/segment-window`
(plan = union over windows, each at its own location, de-duplicated, `MAX_LIST_SEGMENTS` = 600) and to the
verification queue (`_verification_queue_scope`: OR of the windows, ANDed with the other filters). Without the
parameter both pages take the old path verbatim; the co-occurrence map, priorities page and dashboards are unchanged.
Tests: 7 new in `tests/test_pam_segment_sampling.py`; full suite 3214 passed, 1 failed
(`test_docs.py::test_menu_link_for_everyone`, fails without this change too, pre-existing), log
`logs/pytest_window_list_20261126.log`. shared-pam commit 4ee5cd0. myproject pins an older shared-pam and is not affected
until its submodule is bumped.

## 2026-11-26: PAM verify page, flag no longer skips the segment

- **Problem:** on `/pam/verification/verify` the 🚩 button saved the flag + comment and immediately loaded the next segment, so the verifier could not also give their own answer.
- **Change (shared-pam, template only):** after a successful flag the segment stays on screen, a confirmation message appears, and the flag button is locked for that segment (`flaggedSegments` set, `updateFlagButton()`, called from `setBusy` and `displaySegment`). The verifier then answers or presses Skip. The flag is still not a vote; the API (`api_flag_segment`) is unchanged.
- **Test:** `tests/test_pam_verify_flag_stays.py` (source guard: no `loadNextSegment` in the handler, per-segment lock, declared before first load).
- **State:** committed + pushed; deployed to biomon.app 2026-11-26 (git pull + graceful HUP, smoke: CT 200, verify page 302 to login, template has the new code; log `logs/deploy_pam_flag_stays_biomon_*.log`). Not clicked through in a browser yet.

## 2026-11-27: PAM data hidden from anonymous visitors (location visibility)

**Problem.** Anonymous visitors saw all PAM data. The access code was already
the same as in camera traps (anonymous → `locations.visibility_level = 0`,
logged in → public + own institutions, admin → all), but the PAM location form
inserted every new location with `visibility_level = 0`, so 161 of 186 PAM
locations were public. CT creates locations private (model default 1); 30 of
808 CT locations are public.

**Fix.**
- `shared-pam` `api_create_pam_location`: new locations are inserted with
  `visibility_level = 1` (private). Test `test_new_location_is_private`.
- Data, applied on prod 2026-11-27 at the owner's request:
  `scripts/set_pam_location_visibility.py --apply` made 81 locations private.
  Public stay only locations of RSNR, POTELYCH, azazellj, OBROSHYNE (80).
  Changed ids are in `logs/set_pam_location_visibility_apply_20261127.log`
  (revert = `UPDATE locations SET visibility_level = 0 WHERE location_id IN (…)`).
- Checked on biomon.app: anonymous `/api/pam/get-filters-data` lists those 4
  institutions plus SNVLK and YNNP, which appear only through 5 recorders they
  co-own with RSNR (ids 8, 327, 399, 400, 401).

**Side effects to know.**
- Self-registered verifiers with no institution verify only segments from
  public locations (`_segment_access_sql`), so their queue shrinks to the 4
  institutions above.
- There is no UI to toggle PAM location visibility; a new location of a public
  institution (e.g. a new RSNR recorder) stays private until set by SQL.

**Not done.** Code change not deployed yet (the data fix is already live).

### 2026-11-27 (later): institution pickers follow access, deployed
- Dashboards (`/api/pam/get-filters-data`, `/api/pam/get-trends-filters`) and
  the gap-analysis picker already list only institutions with at least one
  location the person may see (public + own, admin all); checked live as
  anonymous: the 4 public institutions plus SNVLK/YNNP through shared RSNR recorders.
- Fixed `/pam/verification/verify` and `/api/verification/filter-options`:
  the institution list for non-admins was "own institutions only", so a
  volunteer with no institution got an empty list although their queue is
  the public pool. Both now use `_segment_access_sql` (same rule as the queue).
  Tests: `test_filter_options_institutions_public_for_verifier_without_institution`,
  `test_atlas_scope_reaches_all_verification_queries` now expects 5 queries.
- Full suite 3219 passed. Deployed to biomon (pull + HUP); new locations
  private (`f157c45`) went live with it.

## 2026-11-27: PAM verify page, audio stops when the queue ends

- Owner's report: after the last segment of a sample the "no segments left"
  message appeared, but the last segment kept playing in the hidden panel.
- Fix (shared-pam template): the load-failure branch of `loadNextSegment`
  (404 = queue empty, or any error) now calls new `stopAudio()`: pause,
  loop off, drop `src`. Loop/autoplay cannot restart it.
- Test: `tests/test_pam_verify_stop_audio.py` (source guard, pytest runs no JS).
  Not checked in a browser (page needs the PAM DB). Deployed to biomon
  2026-11-27 (pull + HUP; /uk/pam 200, verify 302 to login).
## 2026-11-28: CT thumbnails of one series came out in different sizes

- Verifier's report: thumbnails of one camera were 822x616 and 866x649 in the
  same series, so the /identify autoplay jumped.
- Cause: browser-side compression on /upload and /upload-fast used
  `maxSizeMB: 0.3`. browser-image-compression 2.0.2 shrinks width and height
  by 5 % per retry while the file is over the cap: 960 -> 912 -> 866 -> 822.
  Detailed frames (grass, foliage) need more retries, plain ones fewer.
- Fix (shared-ct): dropped the byte cap, set `initialQuality: 0.85` (matches
  the server-side thumbnail quality 85), so every frame stays 960 px.
  Files get somewhat larger than 300 KB on detailed frames.
- Already stored thumbnails are not re-encoded. `#photo-display` now has
  `width: 100%` (object-fit contain, max-height 78vh kept), so same-aspect
  frames render in one box regardless of natural size; CSS ?v=60.
- Test: `tests/test_ct_thumbnail_uniform_size.py` (source guard). Checked in the
  identify harness, now serving 960/866/822 frames: box 562x421-422 for all.
- Not deployed.
## 2026-11-29: photo viewer showed "Bird" votes as "Other species"

- Owner's report: series 16155 "hangs for a year" with two "Інший вид" votes;
  after voting the general category "Птах" (-18) the viewer showed it as
  "Інший вид".
- Series 16155 was not stuck in the queue: it closed on 2026-01-08 on two
  "Other species" votes; the owner's review vote reopened it (now pending,
  2 Other vs 1 Bird, so the consensus still reads Other).
- Display bug: `photo_viewer.html` showed every negative species id except -1
  as "Other species". Review-mode list on /identify showed -6, -18 etc. as
  "Невідомо". Fix (shared-ct cc5da5e): one `routes.species_label()` for both;
  -1..-5 keep their translated labels, any other id takes its name from the
  species reference in the page language.
- Test: `tests/test_ct_photo_viewer_species_label.py`; 366 related tests pass,
  myproject 234 pass.
- Deployed 2026-11-29 to biomon and myproject (pull + HUP; biomon 200,
  myproject API 200 as admin, viewer of 16155 shows "Птах").
  Log: `logs/deploy_viewer_species_label_*.log`.
- Follow-up the same day: see the next entry (Other species no longer closes).

## 2026-11-29: a series never closes while "Other species" is accepted

- Owner's rule: "Інший вид" (-2) is not a meaningful answer; a series stays in
  the queue until people agree on something else (general categories such
  as Bird, Mammal exist for animals outside the list). Same spirit as the
  five-voter rule for "Not identifiable".
- Why: such series closed, then the nightly cleanup kept them forever "for an
  operator" (`_kept_by_consensus_ids`), but no operator page ever existed.
  Rejected alternative: an admin page to set the real species.
- Code (shared-ct 26d773f): `consensus.other_species_accepted()`; guard in
  `can_close`, `weighted_close` and the SQL majority recount in
  `migrate_pending_observations_to_single_identification`. A minority
  "Other" vote does not block; "Other" accepted as a second species does.
  A moderator confirming "Other" on a closed series now reopens it.
- `scripts/reopen_other_species.py` (dry run default, `--apply`). Applied on
  prod 2026-11-29: 41 series (211 photos) back to pending, votes kept; plus
  16155 reopened by the owner's own vote. Re-check shows 0 left.
- Tests: `tests/test_ct_other_species_rule.py`; 1461 CT tests pass,
  myproject 234 pass. Deployed to biomon and myproject (HUP, 200/302).
  Log: `logs/deploy_other_species_no_close_*.log`.

## 2026-12-02: user question, why the CT export has fewer rows than photos
- Question from a SBNNP (Skolivski Beskydy) user: May to Sep 2025 export gave
  2766 records against ~5900 images. Answer: the export is one row per series,
  not per photo. DB check (read-only): exactly 2766 closed series, 8204 photos,
  2 pending series. The user's 5900 does not match any biomon count; asked where
  it comes from.
- Series rule reminder: a new series starts when the gap to the previous frame
  of the same upload batch exceeds `SERIES_TIME_WINDOW` = 60 s.
- New read-only probe `scripts/probe_series_duration.py` (first-to-last frame
  duration of closed series, split by consensus primary species: animal vs
  empty). Results in `logs/probe_series_duration_*.log`. All data: animal
  n=19782, median 2 s, p90 63 s, p99 233 s; empty n=85510, median 0 s,
  p90 13 s. SBNNP 2025: animal 847 (median 0 s, p90 72 s), empty 3530
  (95.6 % single-second).
- Added `--plot PNG` to the probe: density of log10(duration) for series
  longer than 0 s, 0 s share in the legend. Output
  `logs/series_duration_density_20261202.png`. Both curves are bimodal: a
  peak at 1-2 s (one burst) and a broad hump at 10 s to 1 min (repeated
  triggers merged by the 60 s gap rule); empty has the longer tail (wind).
- Added `--linear MAX_S` (linear axis, KDE reflected at 0). Output
  `logs/series_duration_density_linear_20261202.png` (0-180 s). Animal curve
  has a sharp peak at ~13-14 s, likely a camera setting (burst + re-trigger
  delay); not checked.

## 2026-12-07: beginner guides in /docs (registration, CT photos, PAM audio)
- Audit of /uk/docs: no beginner how-tos existed. `camera-trap-verification` and
  `pam-verification` were conceptual pages without screenshots (CT page still said
  "two people must agree", outdated since weighted consensus); registration was
  three lines inside `data-access-and-security`.
- Done (author `yurastrus`, import log `logs/docs_import_beginner_guides_20261207.log`):
  - new `general/registration` "Як зареєструватися на платформі", **draft**
    (6 steps, 6 screenshots per language);
  - `camera-trap-verification` rewritten in place as "Як верифікувати фото з
    фотопасток" (stays published): annotated page tour, step-by-step check,
    special answers (Пусто / groups / Неможливо визначити ≥5 / Інший вид never
    closes), several species, skip/back/flag, AI boxes, hotkeys, simplified
    weighted-consensus explanation;
  - `pam-verification` rewritten in place as "Як верифікувати аудіо (ПАМ)"
    (stays published): page tour, how to answer, decision rule (≥2 yes/no votes,
    ≥2/3 agree; "Не знаю" not counted, 3 of them with no yes/no discard the
    segment), queue order; kept AI-accuracy and data-reading sections.
- Bundles (uk.md/en.md/images): `logs/docs_bundles_20261207/`.
- Screenshots without logging in to prod: `scripts/docs_screenshots.py`
  (headless Chrome over CDP, stdlib WebSocket) and recipes in
  `scripts/docs_screenshots_beginner.py` (register = public prod form, only
  typed into, never submitted; identify = `identify_hotkeys_ui_harness.py` with
  real DeepFaune samples, new env HARNESS_PORT / HARNESS_REAL_SPECIES /
  HARNESS_FIXED_SAMPLE; pam = new `scripts/pam_verify_ui_harness.py` serving one
  real robin segment). Location names replaced by neutral codes, human sample
  dropped.
- Registration page published the same day on the owner's request.
  Open: `data-access-and-security`
  still has its short registration section; could link to the new page.

## 2026-12-08: PAM top verifiers as bars (deployed)

- `/pam/verification/segments`, block "Топ верифікаторів (за фільтром)": the plain
  numbered list left most of the full-width card empty. Now each row is rank, login,
  a horizontal bar and the count (CSS grid in `pam_style.css`, `?v=64`).
- Import accounts are muted: `/api/pam/verification/top-verifiers` adds `is_system`
  (username starts with "system"); such rows go last, grey, without a rank, and the
  bar scale is set by the top human so "system (import)" does not squash the rest.
- Alternatives offered: two columns, or a narrower card next to the summary; the
  owner chose bars.
- Tests: `tests/test_pam_top_verifiers.py`; PAM suite 1128 passed. Checked on a static
  preview at 1300 px and 375 px.
- Deployed to biomon (pull + HUP): `logs/deploy_pam_top_verifiers_bars_biomon_*.log`.
  No DB change; shared-pam is not used by myproject.

## 2026-12-08 Hub section order: work sections first

- CT hub (`/<lang>/camera-traps/`): "Робота" moved above "Аналітика"; PAM hub (`/<lang>/pam`): "Верифікація" moved above "Аналітика". Admin/Management sections stay last.
- Supersedes #40 (analytics first on the CT hub), at the user's request: the people who open the hub daily come to work, not to read charts.
- `tests/test_ct_hub_order.py` rewritten to check the order of `hub-section-title` headings on both hubs.
- Deployed 2026-12-08: biomon (git pull + HUP) and myproject (shared-ct bump b15d48d, pytest 234 passed, HUP). Checked on prod as admin: CT hub Робота, Аналітика, Адміністрування; PAM hub Верифікація, Аналітика, Управління.

## 2026-12-08 Volunteer guide: how to propose a missing species

- Page `camera-trap-verification` (uk + en) got a section "Якщо виду немає у списку" / "If the species is not in the list": search first, the "Запропонувати вид" link or the "➕ Виду немає у списку" button, fields, group, "Запропонувати й обрати", then what happens after review (vote counts as "Other species" until approved/merged, then moves automatically; rejected stays -2; reuse pending proposals; one per answer, at most 5 pending per person).
- "Special answers" table row for a missing species now points to the proposal button instead of "Other species"; the "Other species" bullet says to propose the species when you know it.
- Two new screenshots from the `identify-hotkeys-ui` harness (790 px viewport, so the crop is 1:1).
- Bundle: `logs/docs_bundles_20261208/camera-trap-verification/` (exported from prod, edited). Dry run and import on the server with `--update --author yurastrus`; `flask docs translations`: all in step. Log: `logs/docs_import_propose_species_20261208.log`. Checked live: both languages show the section and the images return 200.

## 2026-12-09 PAM location save 500 (InvalidRequestError, rid 987dfa55b521)

- Report: a manager (uid 76) saving a location on `/uk/pam/manage-locations` got "Помилка на сервері ... 987dfa55b521 [InvalidRequestError]". Journal: `POST /uk/pam/api/update-location/513`, `conn.begin()` raised "connection has already initialized a Transaction ... via autobegin".
- Cause: `_user_can_edit_pam_location(conn, ...)` runs a SELECT for non-admins on the same `engine.connect()` connection; SQLAlchemy 2 autobegins, so the following `with conn.begin()` fails. Admins skip the SELECT, which is why it went unnoticed. `delete_pam_location` had the same bug for every role (data-guard SELECTs on recordings/service_visits). The route tests used MagicMock, which has no autobegin.
- Fix (shared-pam): `conn.rollback()` before `with conn.begin()` in both routes (ends the read-only transaction). Other `conn.begin()` sites in PAM checked: none follow a SELECT on the same connection.
- Tests: `TestPamLocationWriteOnRealConnection` in `tests/test_pam_locations.py` uses a real SQLite engine; both tests fail without the fix and pass with it. File: 105 passed.
- State: deployed 2026-12-09 on biomon (git pull + HUP; PAM is biomon-only). Smoke: /uk/pam and /uk/camera-traps/ 200, no errors in the journal. Log: `logs/deploy_pam_location_save_fix_biomon_*.log`.

## 2026-12-10 First species proposals approved

- Three pending proposals from /identify checked against `species` (Latin name, genus, ua/en names): no duplicates; GBIF exact accepted matches; none in the Red Book 2021.
- Approved after the owner confirmed a preview table: 74 Dryocopus martius (Жовна чорна; the proposal had no Latin name), 75 Falco subbuteo (Підсоколик великий), 76 Poecile palustris (Гаїчка болотяна). All birds, Animalia/Chordata/Aves, native.
- Done with a one-off server script that calls `species_proposals.resolve_proposal` (same path as the admin page) after aligning `species_id_seq`. 3 + 6 + 3 votes moved off -2; each series recounted and still pending (one verifier each). Log: `logs/approve_species_proposals_20261210.log`.

## 2026-12-10 /identify AI filter 11 s -> 0.6 s; speed probe for the page

- Complaint: "photos load slowly" for azazellj. Server idle (load 0.02), uploads
  fine (8.12: 120 photos in 22 s, none since). The real slowness was /identify with
  the AI filter: `ai_species_id=-1` 11.3 s, `animals` 8.4 s per "next series" and
  stats request, institution 18; no AI filter 0.1-0.2 s.
- Cause: `Observation.id IN (ai_subq)` is pulled up into a semi-join; Postgres
  estimates ai_subq at 1 row (DISTINCT ON over an aggregate + CASE filter from
  the 2026-12-09 'undefined' fallback, no statistics) and nested-loops 13k pending
  series against 95k AI rows = 366M comparisons (EXPLAIN ANALYZE on prod).
- Fix (shared-ct 75cdc42): `ai_runner.ai_filter_predicate` =
  `COALESCE(id IN (subq), false)`, which blocks the pull-up, so the list runs once
  as a hashed SubPlan. All 4 call sites in routes.py. Rejected: `enable_nestloop
  = off` (hurts the good index loops), a precomputed series-answer table (bigger
  change, can come later if the 0.5 s aggregate itself becomes a problem).
- New `scripts/probe_identify_speed.py`: replays every GET of the /identify page
  (page, ai-species, stats, next for 6 sorts + prefetch, review) over scope x AI
  filter (any, empty, not_empty, animals, top-3 species), median of N runs,
  compares with `logs/identify_speed_baseline_<user>.json`, exit 1 on regression
  (> baseline x 2 and + 300 ms) or > 3 s. Run on the server after any /identify
  or AI change. Before fix: 16 of 61 cases > 8 s; after: all <= 0.8 s
  (logs/identify_speed_after_fix_*.log on the server).
- Tests: 3 new in test_ct_identify_ai_group_filters.py; full suite 3407 passed,
  1 flaky (test_no_institution_picked_is_still_a_valid_signup passes alone, with
  and without the change). myproject 234 passed.
- Deployed 2026-12-10 ~20:10 UTC: biomon (pull, HUP), myproject 8e64a57 (smoke as
  admin via test_client, then HUP). Baseline for azazellj (all their scopes, 3 runs)
  saved on the server.

## 2026-12-14 — PAM evaluation controls moved to /pam/admin (admin only)

- Problem: managers (test_license, no data agreement signed) saw the control panel on
  `/pam/evaluation/results`; "Recalculate metrics" and "Delete completed files" were
  `role_required('manager')` server-side, although both act on every institution.
- Fix (shared-pam 573f5b8, biomon f93cb60): the panel moved to `/pam/admin` (two sections:
  BirdNET accuracy metrics; verification files and spectrograms). Both endpoints now need
  admin; all four actions redirect to `/pam/admin`. Results page keeps only a link for admins.
  Also fixed missing `import traceback` in `get_evaluation_summary` (NameError on DB errors).
- Tests: `tests/test_pam_evaluation_admin_only.py` (new), `TestAdminRecalculateRoute` now
  logs in as admin and has `test_manager_blocked`. Full suite 3529 passed
  (`logs/pytest_pam_admin_move_20261214.log`).
- Deployed on biomon (HUP); prod check: test_license sees no panel, `/pam/admin` anonymous → redirect.
- Not changed: `/api/verification/consensus-status` (manager, global aggregate counts).

## 2026-12-14 — CT hub export card follows the PAM rule

- CT hub showed the "Data export" card to any analyst; PAM only with at least one export
  institution. Unified on the PAM rule (user's choice): `overview()` sets
  `can_export = admin or (analyst and export_institution_ids)`. The CT export page itself
  is unchanged (direct URL still shows the "no export institutions" alert with the sign link).
- shared-ct 647f130, biomon 42eb996, myproject c6e05ac; deployed on both (HUP).
  Prod: test_license no longer sees the card. Targeted tests only (74 passed).

## 2026-12-14 — Agreement signing windows

- User decision: a right granted without a signature gets 14 days to sign; unsigned → the
  grant is withdrawn (flags cleared, banner gone), the admin must grant again (new window).
  For grandfathered users the "request signature" button no longer withdraws rights at once:
  they keep working 30 days (`keeps_rights`), then go the same way.
- Implementation: table `agreement_deadlines` (migration b7e2d4a91c05), `core.sync_windows`
  (open / close / tidy), `evaluate()` now returns `to_sign`, `deadlines`, `expired`.
  Role-only needs (verifier → public owner) have no flag to clear: the row stays `expired`,
  role stays withheld, banner silent; the request button reopens it.
  Sync runs in a before_request hook (per user, every 5 min), on the admin user list, after
  add/edit user, and via `flask agreement-windows` (cron of user yura, daily 04:10 UTC,
  log /home/yura/logs/agreement_windows.log; installed 2026-12-14).
- UI: deadline in banner, profile, email, admin list chip; request button amber (`button-agr`).
- Alternative rejected: keeping flags and only hiding the banner (user wants a re-grant).
- Tests: tests/test_agreements.py 37 (7 new); agreements+admin+export 163 passed. Full suite
  not run (user asked to keep test runs short).
- Deployed on biomon (db upgrade, then HUP). Prod: nobody waiting (test_license signed the
  data agreement 13:17 UTC), 89 grandfathered users untouched.

## 2026-12-14 — Nothing role-gated before signing; request window 14 days

- Owner: until a person signs, they must not see or do anything that needs a role; test_license
  still had the ADMIN menu (manager role was never withheld, only verifier roles).
- `core.evaluate` now returns `withheld_roles` = {manager, analyst} when the person has
  institution rights needing the data agreement and none is covered; `User.has_role` drops them
  before the hierarchy. No institution rights → nothing to sign → role kept.
- shared-pam: SQL species filters read `current_user.roles` raw; now `access.role_names()`
  (roles that `has_role` grants). PAM hub verification cards and priorities: `pam_verifier` only.
  Excel exports on species pages need PAM export rights (buttons and endpoints).
- Request-signature window changed 30 → 14 days (owner's change of mind, same day).
- Audit: `scripts/audit_agreement_gating.py <user_id>` crawls parameter-free GET routes anon vs
  user. For test_license only login-level pages remain (profile, agreements, gap analysis,
  institution stats, docs changes); admin/manager/verifier pages 302/403. Log:
  `logs/audit_agreement_gating_20261214.log`. Routes with ids not crawled (they use the
  institution helpers checked earlier).
- Tests: agreements + access suites 447 + 57 passed; full suite not run (owner's request).

## 2026-12-14 — «Угоди» filter in the admin user list; end of day

- `/admin/users`: new filter «Угоди» (pending with deadline / working unsigned, not requested /
  expired / all signed / none needed). Rows carry `data-agr`; shown only for admins with
  enforcement on. Prod after deploy 07aeba4: 3 pending, 87 grandfathered, 7 none.
- Jinja trap: `{% set _ = ... %}` shadows gettext `_` for the rest of the template (500 in tests).
- Request button pressed for daria.svidzinska and azazellj (deadline 28.12.2026); journal shows
  both emails sent. Note: a sample email sent from a one-off script needs the delivery thread
  joined, otherwise the process exits first.
- Decided: agreements are not ported to myproject.
- Open: `TERMS_ACCEPTANCE_REQUIRED`; delete test_license after testing; no email when new rights
  open a 14-day window (proposed auto-email, owner did not decide); gap-analysis points for
  unsigned users; SPF/DKIM/DMARC not checked.

### 2026-12-14 — test_license deleted
On the owner's request, test user test_license (id 111) was deleted on prod: 8 agreement_deadlines rows, 4 roles, 3 institution links; no signatures, invites or CT/PAM data. Log: `logs/delete_test_license_20261214.log`.

## 2026-12-15 — Atlas: species search covered by the list

- Bug (/uk/sdm/atlas): when the species field sat low in the window, select2 opened the list
  above it; while typing the list shrank, the search box jumped and the list covered the field.
  Reproduced on prod with a 1000×420 viewport.
- Fix in shared-sdm `static/atlas.js` (d64cf3a): `select2/dropdown/attachBody._positionDropdown`
  is wrapped so the list always opens below; the page scrolls instead. The patch must run before
  `.select2(...)`: select2 copies adapter methods when an instance starts.
- Test `test_atlas_species_list_always_opens_below` in `tests/test_sdm_auth.py`.
- Deployed 2026-12-15 on biomon (git pull + submodule update, static file only, no HUP needed); checked on prod: list opens below, patch active. Log: `logs/deploy_atlas_select2_below_biomon_*.log`. myproject has no atlas.
- Follow-up the same day: the owner still saw a wrong list on the first click in Chrome. It was the
  hidden native `<select>` list: select2 sat inside `<label for="atlas-species">`, and Chrome opens
  the labelled native select on a label click. The field is now a `div` with a span label
  (`aria-labelledby`), shared-sdm f724f13, biomon fb1a137, deployed with HUP. Test
  `test_atlas_species_select_is_not_inside_a_label`. Other select2 fields wrapped in labels may
  behave the same in Chrome.

Follow-up (same day): a mail client showed "дляідентифікації". Header() split the Cyrillic subject mid-budget and left the space at the end of an encoded word, which the client trimmed. Both reminders now build the RFC 2047 subject themselves (`_encode_subject`, chunks split at words, the space leads each chunk). Deployed on biomon and myproject, test letters resent; tests adjusted to decode the subject but not run (user asked).

## 2026-12-17 — PAM verification: spectrogram settings, presets, dark theme

Owner's request: customise spectrograms on /pam/verification/verify carefully (people use the page):
colour maps incl. black-and-white, a dark page theme like CT /identify, and above all a narrower
frequency axis with 2-3 bands like the band-strip spectrograms of the Pygmy Owl paper
(`pam-utils/listening_sheet/spectro.py`), admin-managed band presets, noise removal on the image
and (if fast) cleaned sound without touching files.

Done (shared-pam + biomon, not deployed):
- `app/pam/spectro_view.py`: band/view parsing, on-the-fly rendering to memory (scipy STFT 4096/256,
  matplotlib Figure without pyplot, ~0.2 s for 10 s at 24 kHz). Same horizontal geometry as the
  cached default image, so the playback line, click-to-seek and the yellow 3 s region lines work.
- `app/pam/spectro_routes.py`: `/audio/spectrograms/<id>/view` (queue access rule incl.
  `required_role`), presets API (list for verifiers, save/delete admin only).
- Migration `0015_spectrogram_presets.sql` + `scripts/init_pam_spectrogram_presets.py`
  (seed of 6 presets from pam-utils only while the table is empty).
- `static/js/spectro_view.js` + panel in the template + CSS (dark theme section). The default
  view keeps the cached PNG route, so a verifier who never opens the panel sees no change.
- `sample_rate` added to the next-segment payload (header read) for the slider maximum.
- Translations (pam domain), README section, CLAUDE.md section.
- Tests `tests/test_pam_spectro_view.py` (26, presets on pgserver); harness
  `scripts/pam_verify_ui_harness.py` now renders real views and keeps presets in memory.

Decisions:
- Server-side rendering (proven code, same look) rather than drawing in the browser; may revisit
  if slider latency annoys people.
- Band order: by upper limit, highest on top (overview above its zooms, as in the paper).
- Presets are not tied to species (could switch silently; owner can ask later).
- Cleaned sound = Web Audio band filter (outer limits of chosen bands, 500 Hz high-pass without
  bands). The audio graph is created only on a user gesture: an `<audio>` routed into a suspended
  AudioContext goes silent.
- Dark theme does not re-render the default image (stays cached, white frame).

Noticed, not changed: `/audio/spectrograms/<id>` and `/audio/segments/<id>` check only the role,
not per-segment location access (the new view route does). Candidate follow-up.

Deploy: `venv/bin/python -m scripts.init_pam_spectrogram_presets --apply`, shared-pam → biomon → HUP.

### 2026-12-17 — deployed (spectrogram settings)
On the owner's request ("graceful deploy"): server `git pull` + submodule update, then
`scripts.init_pam_spectrogram_presets --apply` (table created, 6 presets), then `kill -HUP` of biomon
(no restart). Admin smoke via test_client, read only: page 200 with the panel, presets 6, next segment
`sample_rate` 24000, default image 200, two custom views 200 in 0.16-0.2 s, bad bands 400. Journal: only
the normal HUP SIGTERM lines. Log: `logs/deploy_spectro_view_biomon_*.log` on the server. myproject has no PAM.

### 2026-12-17 — segment audio/spectrogram routes follow the queue's access rule
On the owner's go: `/audio/segments/<id>` and `/audio/spectrograms/<id>` used to serve any segment
by id to any PAM verifier. Now they (and the custom view route) go through
`routes.segment_file_for_current_user`: the queue's location access (`_segment_access_sql`) plus the
species' `required_role` checked with `has_role` (role hierarchy). Found on the way: comparing raw role
names in SQL would refuse a manager without an explicit pam_verifier role (prod: all 147 restricted
species have required_role = pam_verifier), so the custom view route from earlier today had that bug for
managers; fixed by the shared helper. 403/404 inside these routes no longer become 500.
Only users of these routes: the verify page (its queue already uses the same access rule) and the
admin flagged list. Tests: 1419 PAM-related passed. shared-pam 627819d + c7a4316, biomon a2b01c9.
Not deployed yet at the time of writing.
Note: another session is working in shared-pam at the same time (uncommitted coord-quality files) and
named its migration `0015_coordinate_quality.sql`; `0015_spectrogram_presets.sql` is already committed
and applied, so that one should become 0016.

### 2026-12-17 — personal spectrogram presets, per-user saved settings (deployed)
Owner's request: any verifier may save presets for themself; each sees global + own; the admin saves
either "only for me" or "for everyone"; colour preferences should survive between sessions; presets in
the database.
- Migration `0016_spectrogram_user_presets.sql` (applied by `scripts.init_pam_spectrogram_presets`):
  `pam_spectrogram_presets.owner_user_id` (NULL = global), the old UNIQUE(name_uk) replaced by two partial
  unique indexes (global names; per-owner names), new table `pam_spectrogram_user_settings` (one JSON
  row per user: bands, presetId, cmap, denoise, contrast, cleanAudio, theme; validated by
  `spectro_routes.clean_settings`).
- API: POST presets takes `scope` mine/global (global admin-only; admin POST without scope = global, so
  a page cached before the deploy still works); personal limit 30; DELETE of someone else's personal
  preset is a 404. `GET/PUT /api/pam/spectrogram-settings`. The verify page reads the settings into
  `cfg.savedSettings`, so the first image already uses them; JS PUTs one second after the last change.
  localStorage remains the fallback.
- Decision: settings saved server-side rather than only in localStorage because "between sessions" for
  volunteers often means another browser or device.
- Tests: 1423 PAM-related passed (new: personal presets and settings on pgserver). Harness checked:
  grouped list (Загальні / Мої), admin scope choice, settings restored from the server after clearing
  localStorage, no console errors.
- Deployed together with the media-route access fix above: pull (biomon 1dab148, shared-pam a8a54a8),
  `init_pam_spectrogram_presets --apply` (6 global presets kept, personal schema ready), `kill -HUP`.
  Smoke: service active, routes answer 302 to anonymous, CT 200, journal clean. No authenticated smoke
  on prod this time.
- Note for the parallel shared-pam session: migration numbers 0015 and 0016 are now taken; its
  `0015_coordinate_quality.sql` should become 0017.

### 2026-12-17 — band strips proportional to band width (deployed)
Owner's remark (forwarded from another session, with a Pygmy Owl screenshot): all strips had the same
height, so the 3.5 kHz overview and the 0.7 kHz zoom looked equally tall. Now `spectro_view.strip_heights`
gives every strip one vertical scale: at most 500 Hz per cm (`HZ_PER_CM`, narrow sets are not stretched
beyond it), shrunk so all strips fit 5 in (`MAX_PLOT_IN`), each strip at least 0.6 in (`MIN_STRIP_IN`,
readable ticks; it then breaks the common scale slightly). One band keeps the default 3 in image.
Pygmy Owl song: 7 cm / 1.8 cm / 1.5 cm. Constants are the knobs to tune. Fewer y ticks on short strips.
shared-pam ba7ee6c, biomon 36e6266; deployed by pull + HUP (no DB change), service active.

### 2026-12-17 — global presets regrouped on prod
Owner's request: only the Pygmy Owl presets stay global, renamed "Сичик-горобець: …" (not "Сичик
горобиний"); the other four seeds (bird overview, songbirds, large owls, Scops Owl) moved to the owner's
personal presets (user id 1, yurastrus). Done by two UPDATEs in pam_db (log
`logs/spectro_presets_regroup_*.log` on the server). Migration 0015 seed changed to match for fresh
databases; tests and harness renamed.

### 2026-12-17 — PAM verifier comments; stats moved to the left column
Owner's request: a "Comment" field under the verdict buttons (as wide as the buttons, like the comment
on the CT /identify page), tooltip "you can leave any comment here, e.g. which other species are heard,
or which species this was confused with"; saved to the database on Yes / No / Don't know and on Skip,
and a skipped segment shown again must bring the comment back.
- New table pam_db `pam_segment_comments` (migration 0018, `scripts.init_pam_segment_comments`),
  one row per (segment, user), ≤ 500 chars, FK to segments ON DELETE CASCADE, empty = delete.
  Separate from `segment_verifications` on purpose: skips leave no vote row and the consensus trigger
  stays untouched.
- `app/pam/segment_comments.py`: helpers + `POST /api/pam/segment-comment` (skip; access via
  `segment_file_for_current_user`). Submit route saves `comment` in the vote's transaction only when the
  key is present (old cached pages unchanged); a too-long comment is refused before any write.
  Next-segment JSON has `my_comment`. Without the table the field is hidden.
- Not done: nobody else sees the comments yet (no admin/report view).
- Second request in the same round: the answer statistics bar moved from under the buttons to the left
  column under the filters: only the colour bar and "remaining"; numbers ("my answers", yes, no, don't
  know, % processed) in a popup on hover / focus. Same element ids, JS unchanged apart from the % line.
- Tests: new `tests/test_pam_segment_comments.py` (pgserver lifecycle, skip endpoint, submit, page);
  queue tests now skip the comment lookup when they read "the last SQL". Harness checked at 1280 px:
  textarea width matches the buttons, comment saved on skip and comes back, sent with Yes.
- Deployed 2026-12-17: pull (biomon ab6c9c2, shared-pam 17a8830), `init_pam_segment_comments --apply`
  (table created, 0 comments), `kill -HUP`. Service active; verify page 302 to anonymous, the comment
  route answers 405 to GET (registered, POST only), CT 200.

### 2026-12-17 — Admin page for PAM verifier comments; stats bar only
- `/<lang>/pam/admin/segment-comments` (admin): all comments newest first, 50 per page, filters by
  author, species, text (ILIKE with `%`/`_` escaped). Card = spectrogram, audio, author, the author's
  own answer (no vote = "no answer (skipped)"), "Verify" link for pending. Button with the count on the
  PAM admin page. Code in `segment_comments.py`, template `pam_segment_comments.html`.
- Owner's follow-ups on the verify page: the left column blocks were stuck together, now one 8 px gap
  (~2 mm) between filters, stats and segment info; the "remaining" label removed from the bar, the
  number moved into the popup.
- Tests: admin list on pgserver (order, filters, literal %, access), no-table message.
- Deployed 2026-12-17: pull (biomon e50cf75, shared-pam 2289070), `kill -HUP`; no DB change. Service
  active, admin comments page 302 to anonymous (registered), CT 200.

### 2026-12-17 — Pointer read-out on PAM verify spectrograms
- Owner's request: a tiny popup with the pointer's time and frequency over the spectrogram.
- `spectro_view.vertical_layout(bands, nyquist)` gives each strip's top/bottom as image fractions;
  `PamSpectro.layoutFor/pointerAt` in spectro_view.js mirror it (parsing `bands` from the image URL,
  so the read-out follows the image on screen, not the controls). Default cached image: linear
  0..Nyquist, axes 20 %..95 % of the height. Frequency needs `sample_rate` from the segment JSON.
- Label "4,95 с · 4 040 Гц" (Hz rounded to 10), flips left near the right edge, hidden in margins.
- Tests: rendered PNG strip edges vs vertical_layout (3 band sets), JS constants parity. Harness:
  JS layout identical to Python for the owl preset; read-out values checked at known points.
- Deployed 2026-12-17: pull (biomon 15e7c77, shared-pam 04c2dab), `kill -HUP`; no DB change. Service
  active, served spectro_view.js contains the read-out, CT 200.

### 2026-12-18 — Ctrl+0 on /identify: Empty + send
- Owner's request: a hotkey that picks "Пусто" and submits at once.
- `identification.html` (shared-ct): Ctrl/Cmd+0 handled next to Ctrl+Enter (works from anywhere, even with
  hotkeys off). Clears chips/tags/count, checks species value -1, then the same unseen-photo guard as
  Ctrl+Enter, then clicks Send. Help-table row + EN translation (camera_traps domain compiled).
- shared-ct 7257eb1. Tests: test_ct_identify_hotkeys (5 passed); browser behaviour not exercised.

### 2026-12-18 — bulk signature request
On the owner's request, request_signature was run for every user with something to sign except ids 76 and 20 (asked on 2026-12-14): 86 targets, 72 emails sent (0 failures), 14 without email (window opened, they see the agreement after login). Deadline 2027-01-01 (14 days). Log: `logs/bulk_request_agreements_20261218.log`.

## 2026-12-22 — Six leftover ARD deployments checked (SMM_2024, WLCM_2024-25, SMM_2025)

- Already in ct_db, every disk file matched by filename + EXIF time, Excel status stale: KBR 1702 winter 24-25 (loc 1370, 87/87), KBR 1717 winter 24-25 (1381, 317/317), Synohora 2610 summer 2025 (1552, 90/90; lapse only, its `100CUDDY` is empty on disk, so the 32 trigger photos never came from the park).
- Uploaded: Verkhovynskyi DOB 3 summer 2024 → loc 3229, batch a36ec1c4, offset 0, 109 photos (24 trigger + 85 lapse), 89 series, 0 duplicates. Held on 2026-11-06 for the `DOB1` stamp; now accepted because the two Dobryn cameras have ids swapped both ways (folder DOB1 is stamped DOB3), scenes differ, and DOB 2 had no camera. Clock kept: the 21 Sep 07:36 frame has ambient light, so the ~2 h difference from Excel's 14:25 start is not a clock error. Log `logs/server_upload_dob3_20261222.log`.
- Uzhanskyi 2008 summer 2025: NOT uploaded, would duplicate. All 329 disk photos are already in loc 2950 `2025_Summer_Uzhanskyi NNP_2007` (batch ba0e84b5, 368 photos, verified and archived), frames are stamped 2008. Of the 368, 357 belong to 2008 (28 of them are missing on disk) and only 4 series / 11 photos (`I__000NN`, 10–11 Jul) are 2007's own; no series mixes the two. The 2008 clock is wrong: control frame camera 22:17 vs phone 11:07 | 12:07 (dual clock near the Slovak border; Kyiv = 12:07) → offset −10:10. Excel used 11:07.
- Synevyr 1905 summer 2024: NOT uploaded. 15 photos 09.05–07.08.2024, no id stamp, no control frame; 10 of them precede the Excel start (14.06). Clock looks slow by about 2 h or more (fully dark at 20:13 on 4 Jul, sunset ~21:30), true offset unknown; the same camera needed −26 days in WLCM_2021-22.
- KBR 1702 / 1711 overlap explained by Excel: the 1702 camera had id 1711 in its settings, and loc 1376 (1711) has nothing after 2025-02-24 11:36 except the 87 photos that start in 1702 at 11:39. So the 87 copies in 1376 belong to 1702. Not removed.
- User decision: leave Uzhanskyi 2008 / 2007 as they are for now, upload the rest. Synevyr 1905 → loc 1279: 5 of 15 photos, the ones inside the Excel interval (16.06–07.08, `I__00236`–`I__00240`), camera time kept (known to be about 2 h slow, exact offset unknown). The 10 earlier frames (09.05–09.06) were left out, same rule as for 1904. Log `logs/server_upload_1905_20261222.log`. Excel statuses not changed (question left unanswered).
- Shared Excel: user approved, 5 status cells set to `uploaded` (SMM_2024 I106, I135; WLCM_2024-25 I27, I38; SMM_2025 I130); verified no other cell or zip entry changed. Backup before all edits: `logs/ard_before_20261222.xlsx`. Uzhanskyi 2008 stays `not uploaded`.
- Uzhanskyi 2007/2008 summer 2025 confirmed against originals (read only, DB unchanged): `01_Original_Upload/7` = loc 2950 exactly (368/368); the park handed in both cameras in one folder. `02_Collections/2007` = the 11 `I__` frames (stamp 2007), `02_Collections/2008` = 329, the remaining 28 are 2008 setup frames with people (stamp 2008), left out of Collections. Proposed: move 357 photos to loc 1527 with −10:10, and shift the 11 frames of 2007 by −12 h (camera 22:20 in daylight, Excel 10:20). Awaiting approval.
- APPROVED and applied with `scripts/split_ct_batch_location.py`: 357 photos / 132 series / 741 identifications moved from loc 2950 to 1527 (new batch 175b4cc5), time −10:10 (2008: 26.06 11:53 … 30.09 11:45, control frame = 12:07); 2007 keeps 11 photos / 4 series / 22 identifications, time −12 h (10.07 10:20 … 17:19). Both offsets are stored in `upload_batches.time_offset_seconds`. `system_filename` not renamed: moved files still carry 2007's coordinates and the camera time in the name. Old values `logs/split_ct_batch_20261222_*.json`, log `logs/split_ct_batch_location_20261222.log`. Excel SMM_2025 row for 2008 set to `uploaded`. Excel time for 2008 (11:07) is the other clock on the phone; Kyiv is 12:07. Analytics recalculation still pending (admin button).
- Status audit of the four ARD tabs against ct_db (read only). SMM_2024, WLCM_2024-25, SMM_2025: no `ready for upload` + not uploaded rows left. WLCM_2023-24 has 30 ready rows not marked uploaded: 10 already hold photos in biomon (stale status; Vyzhnytskyi 2211 sits there as 2210, loc 204, same point and end time; six hold fewer photos than n_photos), 1 has no data (Synevyr 1904), 19 are missing (KBR 1715, 1723; KNNP 1801, 1804, 1805, 1806, 1808, 1809, 1810, 1812, 1813, 1819, 12007, 11807, 11808, 11809, 11810, 11812, 12001). Marked `uploaded` in Excel but empty in DB: KBR 1716 summer 2024 (loc 3179, n 61).

## 2026-12-23: Carpathian NNP winter 2023-24 and three Carpathian BR cameras uploaded

User scope: only rows marked "ready for upload" by QA, or marked `uploaded` earlier but missing in the DB.

- Uploaded 20 batches, 2890 photos, 0 failed, 0 skipped, all `completed` (log `logs/upload_knnp_kbr_20261223.log`).
  17 KNNP cameras (locations 3134, 3135, 3138-3141, 3143-3150, 3152-3154), KBR 1715 (3129), 1723 (3130) and
  part 1 of KBR 1716 summer 2024 (3179, 58 photos).
- KNNP photos came from `02_Collections`: `01_Original_Upload` holds one tar that is truncated (2.07 GB,
  "unexpected end of data"); where it can be read, its trigger counts equal `02_Collections`.
- Left out frames before the Excel start date (tests and carry-over): 1805 (30), 1810 (21), 1812 (1), 11807 (36),
  111810 (66, indoor tests on 28.11; Excel n_photos counts them). 1806: one 0-byte file and two byte-identical copies.
- Folder 11808 has stamp 1812 and folder 11812 has stamp 1808, as Excel says; uploaded by folder number.
- Excel: 19 cells in WLCM_2023-24 set to `uploaded`, cell diff shows no other change (`logs/ard_before_20261223.xlsx`).
- Clocks uploaded unchanged, two are wrong:
  - KNNP 1809: constant lag, daylight frames at 04:50 in January. Twilight limits put the lag between about 2 h 20 and
    3 h 40, so +3 h is the likely fix. Waiting for the user.
  - KNNP 1806: the clock jumped several times (daily control photo moves 16:47, 15:06, 23:06, 12:06, 07:06, 02:06), so
    no single offset fixes it. Dates are usable, hours are not.
- Open: KBR 1716 summer 2024 part 2 (73 photos, 30.06 to 18.08.2024) already sits in 2025_Summer 1716 (loc 1501, batch
  f0dc08fc) together with 15 control photos of Nov-Dec 2024. Not moved, needs the user's yes.
- Still stale in Excel though present in the DB: KNNP 12003, 18002, 18006 (WLCM_2023-24).
- Nextcloud: an rclone login was tried on 22.12 and not finished (server rejected the app passwords); not needed now.

Later on 2026-12-23 (approved by the user, `scripts/fix_ct_1716_1809.py`, old values in `logs/fix_ct_1716_1809_*.json`):

- KBR 1716: all 73 stamps were read on the photos themselves (2024, camera 1716, same scene, card swapped 30.06.2024
  between 10:08 and 10:15). 50 series moved from loc 1501 to loc 3179 in a new batch, votes kept. Loc 3179 now has 131 photos.
- KNNP 1809: +3 h (time_offset_seconds 10800). Basis: exposure and day/night mode of 444 frames (triggers and daily
  control photos) against sun elevation; the fit is best at +3:00 to +3:10 and clearly worse at +2:20 or +3:20.
  Estimate, not a clock reading: error is likely within about 20 minutes.
- Left alone in loc 1501: 15 control photos of 21.11-04.12.2024 and frames after the 18.08.2025 deployment end.
- Then ("fix what you can"), `scripts/fix_ct_1716_season_2025.py`: the 15 control photos moved to 2024-2025_Winter 1716
  (loc 1380, -12 h; they start on the park's reported date 21.11.2024). Summer 2025 deployment 1905 end date corrected
  18.08 -> 24.08.2025 in the DB and in Excel (SMM_2025!P49, only that cell; copy `logs/ard_before_1716_enddate_20261223.xlsx`):
  control photos run to 23.08 and the last field frame is 24.08 11:50. The Excel comment in AU49 still says 18.08.
- Open: loc 1501 still has 217 frames (75 series, 471 votes) of 07-28.09.2025 taken indoors after the camera was removed.
  Deleting them needs the user's explicit yes.
- The 217 indoor frames were then deleted on the user's yes (`scripts/delete_ct_1716_indoor.py`): database rows only (75 series,
  471 votes, 217 AI predictions), as the user asked; no photo file was touched, so their thumbnails stay on the server
  without a DB row (104 files, `*_202509*_f0dc08fc_*`). All rows are saved in `logs/deleted_ct_1716_indoor_*.json`.
  All remaining 148 frames of loc 1501 lie inside its deployment. Analytics recalculation (admin button) still pending.
- Follow-ups on the user's request: Excel WLCM_2023-24 I82-I84 (KNNP 12003, 18002, 18006) set to `uploaded` (3 cells, diff
  checked). KBR 1711 winter 2024-25 (loc 1376): 87 copies of 1702 deleted with `scripts/delete_ct_1711_copies.py`, DB rows
  only, same votes on both sides, rows saved in `logs/deleted_ct_1711_copies_*.json`; 178 photos left, 1702 keeps its 87.
- Skole 0309 winter 2023-24 (loc 3168) left as it is: since November somebody set the longitude to 23.37285 (equal to the
  2024-25 point) and marked the location invalid, "longitude not given, current one approximate". Excel has longitude NA, so
  the true value must come from the park; then set it and mark the location valid. Its 446 photos stay out of analyses until then.
- Nine cameras with fewer photos than Excel n_photos: every JPEG on disk matched to ct_db by name + EXIF time (read only).
  Nothing to upload. Complete, the gap was only a counting artefact: Skole 0305 (64 trigger + 103 lapse = 167 in DB; Excel counts
  lapse only), Nobelskyi 0902 (913 = 406 filtered copies + 507 originals), Vyzhnytskyi 2205 (174 trigger + 90 lapse in DB;
  Excel 223 includes the 49 frames outside the deployment dates left out earlier).
  All local files are in the DB, but Excel lists more: Synohora 2609 (124 of 150), 2615 (66 of 79), Cheremoskyi 1607 (33 of 131,
  no control photos on disk), Synevyr 1901 (1133 of 1407), 1902 (153 of 2427), 1906 (139 of 362). For Synevyr only
  `02_Collections` is on the local disk, no `01_Original_Upload`.
- Noted, not changed: 4 exact copies in the DB ("name_.JPG" next to "name.JPG"): Synevyr 1902 I_00796a_, 1906 I__00184_,
  I__00186_, I__00193_. Excel status of 1607, 1901, 1902, 1906, 2609, 2615 then set to `uploaded` on the user's yes (6 cells, diff checked). The DB deployment of loc 3124
  (1607) has dates 18.07-24.10.2023, Excel has 22.11.2023-09.04.2024, which fits the photos.
- Cheremoskyi 1607 winter 2023-24 (deployment 171, loc 3124): dates 18.07-24.10.2023 (copied from summer 2023) set to the Excel
  ones, 22.11.2023-09.04.2024, 139 days (`scripts/fix_ct_1607_dates.py`); all 33 photos now inside. Excel n_photos 131 and times
  12:44 / 13:30 equal the summer 2023 row, so no photos are missing here. Found, not changed: the camera clock had AM/PM swapped
  (stamps 12:41 AM and 9:45 PM in full daylight, 1:47 PM and 7:30 PM in darkness), a 12 h shift whose direction (same day or
  previous day) the photos alone do not settle.
- Cheremoskyi 1607 clock: +12 h applied on the user's yes (`scripts/fix_ct_1607_clock.py`, time_offset_seconds 43200).
- Whole-database audit on the user's two questions (read only, 925,582 photos, current Excel copy).
  1. Every row marked `ready for upload` (WLCM_2023-24, SMM_2024, WLCM_2024-25, SMM_2025) has photos in biomon, except Synevyr 1904
     winter 2023-24, for which the park sent nothing. Four rows sit under the id from the camera settings: Vyzhnytskyi 2211 = 2210 (loc 204,
     Excel status still `not uploaded`), Verkhovynskyi 2101 = 2301 (194), KNNP 111810 = 11810 (3141), Hutsulshchyna 1016 / 1018 = 10160 / 10180.
  2. No location is uploaded twice. Copies left: Synohora 2613 summer 2025 (loc 1555) has 266 lapse frames, all of them copies: 138 from
     2612 winter 2024-25 (1459), 128 equal to 2604 summer 2025 (1546). Synohora 2610 summer 2025 (1552): all 90 frames are lapse, 85 equal to
     2602 (89) and 5 to 2611 (1553), very likely a mixed folder. Seven "name_.JPG" copies: 2606 summer 2024 (3), Synevyr 1906 (3), 1902 (1).
     Unclear, 51 frames: 1423/1432 (33), 135/147 (12), 1386/1388 (6), same name and second, possibly coincidence. Checked and different
     pictures: 87/1541, 3139/3163. Method: file name + camera time, runs of time gaps (shifted clocks), per-frame AI output.
  3. Seen on the way: five SMM_2025 locations have wrong clocks, all photos outside the deployment: Zacharovanyi Krai 1703 (1473, 2024),
     Drevlianskyi 0405, 0406, 0407 (1589, 1594, 1610, year 2020), 0419 (1606, January-March 2026).
- Votes on the 363 copies (read only): all 356 Synohora lapse copies are "Пусто" from 2 people. Originals agree in 353; the other
  3 are the first lapse inside the installation series of 2604, 2602 and 2611, where people voted for the whole series (human).
  That also shows which camera owns the lapses. 2606: wildcat 3 votes, fox 1 on both; 1906: human on both; 1902: no votes yet.
  Deleting the copies loses no species record. Not deleted, waiting for the user.
- The 363 copies were then deleted on the user's yes (`scripts/delete_ct_stray_copies.py`): database rows only (355 series, 730 votes,
  363 AI rows; 3 series shrunk), saved in `logs/deleted_ct_stray_copies_*.json`; no photo file touched. Synohora 2613 keeps its own 188
  photos (03.07-14.10.2025). Synohora 2610 summer 2025 (loc 1552) is now empty; location and deployment kept, its trigger photos
  never came from the park. Analytics recalculation (admin button) still pending.

"Do what you can with high confidence" (2026-12-23, user request):

- Five summer 2025 clocks fixed with `scripts/fix_ct_2025_summer_clocks.py`: installation and removal series against the deployment start and
  end give the same shift within 12 min. Drevlianskyi 0405, 0406, 0407 +1976 days and about 9.5 h, 0419 -177 days +12:02, Zacharovanyi Krai
  1703 +348 days exactly (its 4 lapses after the removal stay outside). Drevlianskyi time of day is good to about 6 min.
- Deployment dates: the DB held the dates of the park reports, Excel the ones QA corrected from control photos. `scripts/sync_ct_deployment_dates.py`
  copied them for 56 locations (102 rows, legacy twins included), only where the new interval holds at least as many photos. Old values in
  `logs/sync_ct_deployment_dates_20261223_*.json`. Among them Cheremoskyi 1601, 1604, 1608 winter 2023-24 (had summer 2023 dates).
  Left, Excel interval would lose photos: Hutsulshchyna 10180, Synevyr 1911, Synohora 2601, 2605, 2609, 2611 (winter 23-24), Synevyr 1912 (summer 24).
- Synevyr 1901, 1902, 1912, 1913 winter 2023-24: end date had day and month swapped; fixed in the DB (`scripts/fix_ct_synevyr_end_dates.py`).
  The same four dates were then fixed in Excel (`scripts/fix_xlsx_synevyr_end_dates.py`, 4 cells plus their day counts); DB and Excel agree.
- Excel WLCM_2023-24 I131 (Vyzhnytskyi 2211, in the DB as 2210, loc 204) set to `uploaded`.
- Not fixed, not certain: Pushcha Radzivila 2701 summer 2025 (loc 1578, 21 photos, year 2020): its photos span one day, so there is no second end to check.

Clocks and dates, second pass (2026-12-23, user: "try the ones without a guarantee"). `scripts/fix_ct_clocks_and_dates_20261223.py`,
70 locations, old values in `logs/fix_ct_clocks_and_dates_20261223_1122.json`:

- 43 clocks (22,800 photos). Most were AM/PM (12 h), invisible before because the dates stay almost right. Three independent signs:
  staff at installation and removal at night by the clock, the same shift against the Excel times, and day/night of the frames against
  the sun elevation (`scripts/probe_ct_clock_daynight.py`; good cameras agree about 100 %, these about 0 % and 100 % after 12 h).
  Others: Chornobyl 0128 +30 d, Gorhany 2302 +54 d and 2304 +8.5 d, Hutsulshchyna 1001 +24 d (summer 2024 and 2025).
- In 4 of them (Cheremoskyi 1601 and 1604 winter 2023-24, Synohora 2613 and KBR 17290 summer 2025) the hours are certain, the calendar
  date may be off by one day: +12 h and -12 h fit equally well, the installation date was kept.
- 27 deployments: dates corrected to the installation or removal photo (swapped day and month, one or two days off).
- Three Cheremoskyi end dates and one Synohora end date synced from Excel this morning were wrong because QA had read them from a wrong
  clock; the park reports were right. Excel still holds the old dates for all of these: do NOT rerun `sync_ct_deployment_dates` blindly.
- Synohora 2609 winter 2023-24: DB dates are right (photos until 09.04), Excel end date is too early.
- Not changed, evidence mixed or partial: KBR 17250, 17270, 17280 and KNNP 1808 summer, KNNP 1810 winter 2024-25, Uzhanskyi 2010 and Gorhany 23060
  winter 2024-25, Verkhovynskyi BUR 2 winter 2023-24, KNNP 1815 summer 2023 (12 h off, dated 2022, no deployment dates), loc 3286
  (Danube, 2026: about 9.5 h slow), Synevyr 1907 winter 2024-25 (camera idle 28.12-09.02), Pushcha Radzivila 2701.
- Waiting for the user: delete 935 frames of Vyzhnytskyi 2203 summer 2024 taken before 21.08 inside a house and a car (people), and
  18 stray copies (12 of Hutsulshchyna 10160 in 10180, 6 of KBR 17280 in 17250). The 33 look-alikes of Uzhanskyi 2013 and Verkhovynskyi
  PRK2 are most likely daily control frames of two cameras started at the same second (files archived, not compared); left alone.

- 2026-12-23, user decision: in the ARD Excel only the upload status cells may be edited. The five end dates changed there today (KBR 1716 summer 2025,
  Synevyr 1901, 1902, 1912, 1913 winter 2023-24) were put back with `scripts/revert_xlsx_end_dates.py`. ct_db keeps the corrected dates, so Excel
  and the DB differ on purpose. Never run `sync_ct_deployment_dates --apply` again: it would copy the wrong dates back into the DB.

- 2026-12-23, approved by the user: `scripts/delete_ct_2203_indoor_and_copies.py` deleted 953 photos (268 series) from ct_db, rows only, no photo
  files. 935 frames of Vyzhnytskyi 2203 summer 2024 before the installation day 21.08 (house and car, people; the few votes for roe deer, bird
  and dog were on frames of a ceiling), 12 copies of Hutsulshchyna 10160 in 10180, 6 copies of KBR 17280 in 17250; the originals stay in their own
  locations. All deleted rows, votes included: `logs/deleted_ct_2203_and_copies_*.json`. Analytics not recalculated yet (user does it).

Synevyr winter 2023-24 originals (2026-12-23, `01_Original_Upload/Synevyr NNP.zip`, 2,725 photos read inside the zip, nothing extracted or changed):

- 1901 (1,133), 1902 (152), 1906 (136), also 1911, 1912, 1913: every distinct photo is already in ct_db (matched by file name and camera time;
  four files of 1901 named "copy" by the park are there under a cleaned name). Nothing to upload.
- 1903 (147 photos) and 1908 (268) are in the archive but not in ct_db: no coordinates in Excel or in the park table, status "not ready for upload".
  Coordinates of later seasons must not be reused: the views differ and the other six cameras moved 0.4-6 km between that winter and summer 2024.
  When coordinates come: both clocks are 12 h off (daily control frames at 22:55 and 01:07 are in daylight).
- 1904, 1907, 1910, 1914, 1916: no photos in the archive, the park table gives 0 photos. 1915: one control frame only.

Clock check methods and deployments vs Excel (2026-12-23), nothing written to the DB:

- Tried to find wrong clocks from species activity alone (every location against the rhythm of its species elsewhere, 1..23 h shifts). Put back
  into their old error, 2 of 24 known cameras were found, and it raised false alarms (Cheremoskyi 1604 winter 2023-24, where deer, badgers and horses
  use a feeding place by day; frames of 2960, 2961, 3215 and 227 confirm the fixed clocks). Dropped. Frames against the sun stay the method
  (`probe_ct_clock_daynight`); series whose files are archived need the originals.
- User decision: our corrections live in the deployments of ct_db, which are to be refreshed from Excel. `scripts/diff_deployments_excel.py` (read only)
  and `scripts/refresh_ct_deployments.py` (dry run only so far): Excel values are copied, values in the new table `deployment_corrections` win.
- Found on the way: the DB holds inverted or old QC flags of summer 2024: 143 deployments are "data not usable" in the DB and usable in Excel, so
  their intervals do not count as effort and exports with the QC filter drop them. The refresh repairs this. It also removes 226 copies
  from the old tab 'Data 2023-2024' (same location and camera as a campaign row).
- `app.camera_traps.deployment_import` must not be used for the refresh: it overwrites corrections, expects the tab 'WLCM_2024-2025' (now 'WLCM_2024-25').
  The tabs 2021-22 and 2022-23 carry deployment_id names of winter 2024-25 and must never be imported by name.

- 2026-12-23, approved by the user: `refresh_ct_deployments --seed --drop-legacy --apply` run on ct_db. 300 deployments updated from Excel, 41 of our
  date corrections (82 fields with the times) stored in the new table `deployment_corrections`, 226 old copies deleted. Old values:
  `logs/refresh_ct_deployments_20261223_1142.json`, full table before: `logs/deployments_before_refresh_20261223.txt`. Checked: a second run
  changes nothing, all corrected dates are kept, the number of photos inside deployment dates is the same at every location. Unusable deployments of
  summer 2024: 177 of 277 before, 22 of 169 after. Next refreshes: the same command without `--seed --drop-legacy`, dry run first.
  Open: 31 Excel deployments are not in the DB; Cheremoskyi 1604 winter 2023-24 became "not usable" as in Excel although its clock is fixed now.

- 2026-12-23: the 31 Excel deployments "not in the DB" are all there under another spelling (Skolivski 0310 = 310, KNNP "11807 (1807)" = 11807,
  Verkhovynskyi PRK3 = 8, PRK2 = NA, 2101 = 2301, Vyzhnytskyi 2211 = 2210, Gorhany 2306 = 23060, Hutsulshchyna 1016 / 1018 = 10160 / 10180; matched by
  coordinates and dates). Pairs are in `RENAMED` of `refresh_ct_deployments.py`. Dry run: 31 rows updated, 29 more old copies to delete; waiting for the user.
  Status in Excel does not match the DB for Verkhovynskyi PRK3 (Excel: no data uploaded; DB loc 203: 745 photos) and Gorhany 2306
  (Excel: not uploaded; DB loc 139: 108 photos). 24 old locations "2024_Summer_Carpathian NNP_*" have a deployment but no photos.

- 2026-12-23, approved by the user: applied. 31 renamed deployments refreshed, 29 more old copies deleted (old rows in the newest
  `logs/refresh_ct_deployments_20261223_*.json`), a second run changes nothing. Every deployment of the Excel tabs from SMM_2023 on is now in the DB.
  (The empty old "2024_Summer_Carpathian NNP_*" locations are 23, not 24.)

## 2026-12-23: full reconciliation Excel / ct_db / F: (read only, nothing changed)

The user objected, rightly, that work was reported as finished and problems were then "noticed in passing". `scripts/audit_ct_vs_excel.py` puts every
Excel row (1014), location (813) and deployment (1071) into exactly one class and prints the totals; run it after every batch of changes, before saying "done".

- Real errors in the DB: 6 winter 2024-25 deployments have `location_id` NULL although their photos are there (locs 3262-3267, 779 photos, 353 series:
  Verkhovynskyi BUR 1-3, KNNP 1820, Synevyr 1916, Vyzhnytskyi 2201). Excel has no full coordinates for them; the DB ones came with the upload. For
  KNNP 1820 and Vyzhnytskyi 2201 the latitude differs from Excel by about 1.1 and 1.3 km; BUR 2 and BUR 3 stand 193 and 70 m from DOB 2 and DOB 1 of 2023-24.
- On F: but not in the DB: KNNP winter 2023-24, 1820 (160 photos + 115 lapse) and 1817 (1396 lapse, no triggers). Excel says "empty folder", the folders
  are not empty (stamps 1820 and 1817 checked). Every other camera folder on F: matches the DB by file name + EXIF time, except frames left out before:
  lapse of 18 KNNP cameras, frames before installation (111810 66, 11807 36, 1805 30, 1810 21), Vyzhnytskyi 2205 49, Synevyr "КОПІЯ" files 8.
- Photos and Excel status disagree: in the DB but not marked uploaded: SMM_2023 KNNP 1815, Cheremoskyi 1601, 1602; WLCM_2023-24 Verkhovynskyi PRK3
  (745 lapse frames), Gorhany 2306; SMM_2025 Pushcha Radzivila 2701, 2703, 2709, 2714, Nobelskyi 0913. Marked uploaded without photos: Synohora 2610.
- Photos outside deployment dates: 6435 of 713,111 at 133 locations; 1589 within 3 days, 2738 within a month, 2108 further. Explained by Excel comments:
  Synevyr 1907 winter 24-25 (783) and 1913, 1906 summer 2025 (camera moved to a road), KBR 1702 summer 2025. No explanation in Excel: KNNP 1809 winter 24-25 (382),
  Synohora 2614 summer 2024 (249), KNNP 18002 (177), Chornobyl 0110, 0111, 0114.
- 24 old empty locations with a deployment (23 "2024_Summer_Carpathian NNP_*", 1 "2023_Winter_Verkhovinski NNP_NA") and 58 old deployments not in Excel.
  Loc 2879 "Горбки, по дорозі до Галсільлісу" (325 series) has no institution.
- Clean: no photo twice inside a location, no series without photos, no photo without a series, no date mismatch except 98 series with a hand-corrected year.
- Not covered: archives that are only on Nextcloud cannot be compared file by file; clocks were checked by day/night only.

- 2026-12-23, approved by the user: the 6 deployments linked to their locations (`scripts/link_ct_deployments_20261223.py`, APPLIED) and KNNP 1820 winter 2023-24
  uploaded to loc 3137: 275 files (160 triggers + 115 lapse), batch 08def2e0-28d9-472d-89cc-f94e5f5ac6e1, offset 0 (day/night frames fit the stamps).
  Checked for copies first: 275 different files, none of them (name + second) anywhere in the DB; afterwards 275 unique rows. Log
  `logs/server_upload_1820_20261223.log`. The deployment still carries Excel's "no data uploaded by PA", so its days do not count as effort.

- 2026-12-23, approved by the user: `qc_no_data_uploaded_by_pa` of KNNP 1820 winter 2023-24 set to false as a DB correction (new
  `scripts/correct_ct_deployment.py`, row in `deployment_corrections`; Excel untouched). A refresh dry run keeps it.

- 2026-12-23: 11 points with photos but without `uploaded` in Excel checked by independent signs (coordinates, camera number stamped on the frames,
  dates, number of photos against Excel, copies elsewhere). Marked only where all agree: Cheremoskyi 1602 summer 2023 (432 triggers = Excel, stamp 1602,
  same first and last day) and KNNP 1820 winter 2023-24 (160 = Excel, stamp 1820). Two status cells changed, nothing else (diff checked). Not marked:
  - Gorhany 2306 winter 23-24: loc 139 has 108 photos, loc 140 (2302) has 126 and its frames are stamped 23060; Excel says 126 for 2306 and 108 for 2302.
    The photos of 2302 and 2306 may be swapped; the Excel notes point both ways. Ask the park, do not move anything.
  - Cheremoskyi 1601 summer 23: stamp and dates fit, 299 photos against 471. File numbers start at I_00275.
  - KNNP 1815 summer 23: stamp fits, but dates are 2022, Excel has no dates and says 64 photos (DB 374).
  - Pushcha Radzivila 2703: 6713 photos, the Excel folder list adds up to 9711, that is three folders of 999 and one photo more. 2714: 999 of 1000,
    dates fit, stamp cannot be checked (archived). 2709: 50 of 50, no time on the photos. 2701: 21 photos, clock in 2020.
  - Verkhovynskyi PRK3 (loc 203, named 8): 745 lapse frames, Excel says nothing was sent; frames archived. Nobelskyi 0913: 141 of 44,300, "stolen".

## 2026-12-24 PAM server-side audio: critical re-review and fixes

The whole audio pipeline was re-read critically at the owner's request. Fixed:
- **Password guessing**: the HTTP Basic endpoints allowed up to 6000 tries an hour; now 5 refused logins a
  minute (50 an hour) per address over all audio endpoints, as on the login page. Unknown names cost the same time.
- **Too many segments**: "at least one per species per batch" ran on every cron tick. A batch is now a finished
  upload (2 h quiet, or 24 h, or low disk); `flask pam-audio-worker --cut-now` skips the wait.
- **Piling up segments**: a clip that always failed made every run draw a new quota. Files are closed with a note
  unless nothing at all could be cut.
- **Idle transaction** open during BirdNET when below-threshold sampling is off (killed after 5 min).
- A file that kills the worker counted no attempt and came back forever; stale rows waited 4 h.
- The same recording as .wav and .flac was not seen as a duplicate.
- Settings typed on the page were wiped by the 10 s poll; an existing segment file could be overwritten.
- Clients: retry on 429/5xx and dropped connections, `--prefix` for AudioMoth names, owner sync past 500 files.
- Card on the PAM hub (admin only); until now the page was linked only from "Administration".
Checked on the server: a truncated FLAC makes BirdNET fail (not "no birds"), so the one-by-one retry isolates it.
Tests: `-k pam` files 1310 passed, 1 skipped (`logs/pytest_pam_20261224_audio_review.log`).

First real run on the server (10 STAVY files, location 9, uploaded with the uploader from Windows): WAV to FLAC and
upload 33 s, no errors; BirdNET 21 s for 50 min of audio; 22 detections of 8 species, 4 below the threshold kept;
8 segments of 9 s cut (one per species, all `priority`). Cutting waited for the batch until `--cut-now`, as designed.
Not done: worker cron line, a real run of the owner sync client.
Thresholds set at the owner's request (pam_db `species.audio_min_confidence`, all were 0.9): 308 species of the regional
list (`auto_species_list_49.9_23.7_year_0.03.txt`) 0.1, the vagrants list 0.9. Anas crecca is in both lists: 0.9.
Tringa stagnatilis (regional list) has no row in `species` yet. Bats and amphibians stay at 0.9.
The test run was then removed completely (rows and files), at the owner's request, to be repeated with the new thresholds.

## 2026-12-24 PAM server-side audio (stages 1-4, local commits, deploy pending approval)
- Decisions: free-space limit 10 GB (setting); when short, oldest classified+cut files are replaced early by segments, then uploads are refused;
  1 % of below-threshold detections stored in `audio_below_threshold_detections` (own table so existing readers never count them);
  BirdNET on `/mnt/HC_Volume_104588395`, never at the same time as DeepFaune (flock); species threshold from `species.audio_min_confidence`.
- Measured on the server (4 cores): BirdNET 2.4 about x250 real time with 3 workers (10 recorders x 24 h = ~58 min/day); RSS ~1 GB.
- Stage 1 intake page + FLAC in the browser (vendored libflac.js), stage 2 worker, stage 3 cutting/retention, stage 4 sync API.
  Upload by managers with login/password for their own institutions' locations; sync/download admin only. Clients: separate repo
  `repositories/pam-audio-sync` (`uploader/` for people, with AGENTS.md for AI assistants; `owner/` for this machine); both write a debug log.
- Tests: tests/test_pam_audio_{ingest,worker,cut,sync}.py (pgserver). Migration 0020 (`scripts.init_pam_audio_ingest`).
- Not verified: worker on the real pam_db; the cron line; BirdNET venv on the server (bench venv is for testing only).

## 2026-12-25 Fill missing Ukrainian species names in pam_db

- Source: `Downloads/common_names_uk_UA 2026.xlsx` (`sci_name` -> `REVISED_ALTERNATE_COM_NAME`).
- `scripts/fill_pam_species_uk_names.py` (dry run by default, `--apply`; fills only empty `common_name_uk`, never overwrites). 102 species were empty, 99 matched by Latin name and filled.
- 3 left unmatched because the Excel uses the newer genus Schoeniclus: Emberiza pusilla / rustica / spodocephala. Filled manually from the Schoeniclus rows (Вівсянка-крихітка, Вівсянка-ремез, Вівсянка сибірська).
- Nothing deployed (data-only change in prod pam_db via tunnel 5433).

## 2026-12-25 Fill missing taxonomy in pam_db.species

- 105 of 448 species had no kingdom/phylum/class/order/family/genus. All filled with `scripts/fill_pam_species_taxonomy.py --apply` (log: `logs/fill_pam_species_taxonomy_20261225.log`). Existing values were not changed.
- Source order: genus already in the table, then family already in the table (family from GBIF species/match), then GBIF alone. Reason: the table uses an older system (hawks in Falconiformes, warblers in Sylviidae), and plain GBIF values would split those groups.
- Side effect: new Charadrius/Pluvialis/Vanellus rows inherit the existing misspelling `Charadridae`, so one UPDATE can fix all rows together.
- Not filled: `establishment_means` (105 rows), it is status in Ukraine, not taxonomy.
- Existing errors found, not changed: Charadridae, Gruide, Certhidae, Coracidae, Hirundidae (misspelled families), Upupiiformes (order); Tetrax in Galliformes/Phasianidae, Remiz in Paridae, Plectrophenax in Fringillidae, Arenaria in Charadridae (wrong family).

## 2026-12-25 Correct old taxonomy errors in pam_db.species

- `scripts/fix_pam_species_taxonomy_errors.py --apply` (log: `logs/fix_pam_species_taxonomy_errors_20261225.log`), confirmed by the user.
- Spelling: Charadriidae, Gruidae, Certhiidae, Coraciidae, Hirundinidae, Upupiformes (18 rows).
- Placement: Tetrax tetrax -> Otidiformes/Otididae, Remiz pendulinus -> Remizidae, Plectrophenax nivalis -> Calcariidae, Arenaria interpres -> Scolopacidae.
- No genus is now split between families and no family between orders. The order list in both `report_kit.py` already knows Upupiformes; the old spelling there is harmless.
- `establishment_means` is still empty for 105 species.

## 2026-12-25 DOCX report: three bird orders added to the sequence

- After the taxonomy fix, `ORDER_SEQUENCE` in both `report_kit.py` lacked Otidiformes, Suliformes and Psittaciformes, so those species sorted after the passerines. Added (Suliformes after Pelecaniformes, Otidiformes after Gruiformes, Psittaciformes after Columbiformes). Tests in `test_ct_report.py` and `test_pam_report.py`.
- myproject gets only the `shared-ct` bump: its `shared-pam` is pinned to a much older version and was left there.
- Deployed 2026-12-25 to biomon and myproject (pull + HUP, log `logs/deploy_report_orders_20261225.log`), pages answer 200/302.
- Four species that entered the table after the first fill (Calidris melanotos, Pluvialis fulva, Poecile lugubris, Psittacula krameri) lacked a Ukrainian name; both fill scripts were run again, nothing is empty now.
- Open: new species are inserted by `audio_worker._resolve_species` and `pam_import_utils._upsert_species` with the Latin and English names only, so gaps will come back. Re-run both fill scripts, or fill on insert.

## 2026-12-25 New species: names and taxonomy stay a manual step

- Automatic filling on insert (a pam_db trigger) was drafted and dropped before any deploy: the user prefers to run `fill_pam_species_uk_names` and `fill_pam_species_taxonomy` by hand from time to time, it is rarely needed. Nothing of it is in pam_db or in the repo.
- Import thresholds: the user keeps `audio_min_confidence` 0.1 for species common in western Ukraine and 0.9 for vagrants and rare ones, and wants 0.1 raised where detections are very few or most listened segments got "no". `scripts/audit_pam_species_thresholds.py` (read only) lists detections and majority verdicts per species, output in `logs/pam_species_thresholds_20261225.csv`. A first list of 20 species was proposed; no threshold changed yet.
- Decision on that list: the user found it poor and raised only three species, `audio_min_confidence` 0.1 -> 0.9 for Tyto alba, Hydroprogne caspia, Cygnus columbianus (applied in pam_db). The other 17 stay at 0.1; do not propose them again on the same grounds.
- Same day: the user asked for a list of rare vagrants instead (scoters, brents and the like), so status in western Ukraine is the criterion, not counts or verdicts. This supersedes the "do not propose again" note above for vagrants. Proposal in `logs/pam_vagrants_threshold_proposal_20261225.csv` (chosen by the agent from general knowledge, not from a checklist); not applied, waiting for approval.
- Approved and applied: 0.1 -> 0.9 for 57 of the 60 vagrants in the proposal. Kept at 0.1 by the user's choice: Platalea leucorodia, Recurvirostra avosetta, Apus melba. The 18 borderline species ("Межові" in the CSV) were not changed.
- Lowest import threshold is now 0.25: all 240 species that had `audio_min_confidence` 0.1 were set to 0.25 (user's request). Existing detections were not deleted.

## 2026-12-25 Nightly cleanup of verified PAM segments

- Until now only the admin button deleted verified segments, all at once. New `flask pam-cleanup-segments`, modelled on the CT cleanup: completed segments whose last vote is older than `PAM_SEGMENT_CLEANUP_DAYS` (1) lose audio and PNG and become `archived`. Flagged segments are kept.
- Same function as the button (`cleanup_completed_verifications`), which now commits per segment: the row is claimed (status and flag checked again) before the file is removed, so a flag set during the run wins and a failed delete leaves the segment `completed`.
- A missing file does not archive the segment (an unmounted volume would archive everything). No "favourite" or other protection: PAM has none.
- Tests: `tests/test_pam_segment_cleanup.py` (real SQL on pgserver).
- Read-only count on prod: 416 completed unflagged segments, all older than a day, 29.6 MB; they go on the first night.
- Deployed 2026-12-25 to biomon (pull + HUP, log `logs/deploy_pam_segment_cleanup_20261225.log`), cron `50 20 * * *` added (old crontab saved in `/home/yura/logs/crontab_before_pam_cleanup_20261225.txt`). First real run: the night of 2026-12-25, log `/home/yura/logs/pam_segment_cleanup.log`.
- Mistake: the shared-pam commit db1d68d (`commit -a`) also took unfinished edits of a parallel session (weekly metric recalculation: `analytics_job.py`, `recalculate_all_metrics(only_new_votes)`), so they were deployed too. Their tests pass; that session was told. In a shared checkout, stage files by name and read the staged diff first.

## 2026-12-25 Weekly refresh of the BirdNET accuracy metrics

- Until now `evaluation` (precision, logistic fit, p0.95 thresholds) changed only by the admin button, last on 2026-12-11, while the weekly
  analytics reads the p0.95 thresholds from it. User's choice: refresh weekly, but only species with new votes.
- `python -m app.pam.analytics_job` (existing cron, Tuesday 02:05 UTC) now first calls `recalculate_all_metrics(None, only_new_votes=True)`.
  Chained rather than a second cron line: the order is guaranteed and the crontab stays as it was. A metric failure does not stop the analytics
  (old thresholds), the job exits with 1. The admin buttons behave as before.
- New = `MAX(verified_at)` of the pair's random segments is later than its last `calculated_at`, or never calculated. A changed vote counts;
  a deleted vote or a new BirdNET score of a segment does not.
- Dry run on production (`scripts/probe_pam_metrics_new_votes.py`, read only): 21 pairs, 51 s through the tunnel, no usable p0.95 threshold
  changed. Sample sizes of some species drop, because the metrics of 2026-12-11 predate the "random segments only" rule of 2026-12-24.
  Species without new votes keep metrics from before that rule until the admin recalculates all.
- The code went live inside shared-pam commit db1d68d (see the entry above), workers reloaded 17:46 UTC. First scheduled run: 2026-12-29.
- Tests: `tests/test_pam_metrics_new_votes.py` (real SQL on pgserver).

## 2026-12-25 PAM administration page redesigned

- `/pam/admin` was a row of oversized buttons and unlabelled forms. Now: four cards (re-review, comments, weights, server audio)
  with counters, then rows "what it does, when it runs by itself, last run | button". Destructive actions are red and last.
- Texts say what an action changes for a person; actions covered by cron carry a tag (every Tuesday, every night).
- New numbers from one query (`segment_counts` in `pam_admin`): WAV segments, segments with files, segments waiting for deletion.
  A button with nothing to do is disabled; if the query fails, no numbers are shown and the buttons stay enabled.
- The species list is split into "enough data" and "too little data" instead of the tick and warning signs.
- Routes and what the actions do did not change. Styles: `.padm-*` in `pam_style.css` (v76).
- Checked: page in uk and en, 1280 and 390 px, real pam_db read only (`hub-ui` harness); no action button was pressed. Deployed 2026-12-25 18:05 UTC (HUP, 25 of 25 probes 200, page rendered as admin on production).
