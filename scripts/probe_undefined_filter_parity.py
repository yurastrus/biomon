"""Read-only check (2026-12-09): the /identify AI filter (SQL win_eff) gives
'undefined' series the same species as the hint (undefined_hint_fallback),
and how long the filter subquery takes.

Usage: venv/Scripts/python -m scripts.probe_undefined_filter_parity
"""
import os
import time

from dotenv import load_dotenv
from sqlalchemy import create_engine, select, text

from app.camera_traps.ai_runner import (_winning_prediction_subq,
                                        pick_series_prediction,
                                        undefined_hint_fallback)


def main():
    load_dotenv('.env')
    eng = create_engine(os.environ.get('CT_DATABASE_URI') or os.environ.get('CT_DATABASE_URL'))
    win = _winning_prediction_subq()
    with eng.connect() as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        t = time.time()
        sql_species = dict(c.execute(select(win.c.observation_id, win.c.species_id)).fetchall())
        print(f"filter subquery, all series: {len(sql_species)} rows in {time.time() - t:.1f} s")
        label_map = dict(c.execute(text("SELECT label, species_id FROM ai_label_map")).fetchall())
        rows = c.execute(text("""
            SELECT p.observation_id, p.model_id, p.prediction_label, p.prediction_species_id,
                   p.prediction_score, p.base_label, p.base_score, p.top1_label, p.top1_score,
                   COALESCE(lvl.accuracy_rank, 0) AS rank
            FROM ai_predictions p
            JOIN ai_models m ON m.id = p.model_id
            LEFT JOIN ai_model_levels lvl ON lvl.id = m.level_id
            WHERE p.observation_id IN (SELECT observation_id FROM ai_predictions
                                       WHERE lower(prediction_label) = 'undefined')""")).fetchall()
    by_obs = {}
    for r in rows:
        by_obs.setdefault(r.observation_id, []).append(r)
    same = diff = 0
    examples = []
    for obs, preds in by_obs.items():
        win_row = pick_series_prediction((p, p.rank) for p in preds)
        species = win_row.prediction_species_id
        undefined = species is None and any(
            p.model_id == win_row.model_id and p.prediction_species_id is None
            and (p.prediction_label or '').strip().lower() == 'undefined' for p in preds)
        if undefined:
            fb = undefined_hint_fallback([p for p in preds if p.model_id == win_row.model_id])
            species = label_map.get(fb[0]) if fb else None
        if species is None and win_row.prediction_label:
            species = label_map.get(win_row.prediction_label.strip().lower())
        if species == sql_species.get(obs):
            same += 1
        else:
            diff += 1
            if len(examples) < 10:
                examples.append((obs, species, sql_species.get(obs)))
    print(f"series with 'undefined' predictions: {len(by_obs)}; hint == filter: {same}, differ: {diff}")
    for e in examples:
        print("  obs %s: hint species %s, filter species %s" % e)


if __name__ == '__main__':
    main()
