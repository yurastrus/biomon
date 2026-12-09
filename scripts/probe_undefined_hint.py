"""Read-only probe: what the /identify hint would show for series whose
DeepFaune series answer is 'undefined' (undefined_hint_fallback, 2026-12-09).

Usage: venv/Scripts/python -m scripts.probe_undefined_hint [--limit N]
"""
import argparse
import os
from collections import Counter
from types import SimpleNamespace

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from app.camera_traps.ai_runner import undefined_hint_fallback


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=15)
    args = ap.parse_args()
    load_dotenv('.env')
    url = os.environ.get('CT_DATABASE_URI') or os.environ.get('CT_DATABASE_URL')
    eng = create_engine(url)
    with eng.connect() as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        rows = c.execute(text("""
            SELECT p.observation_id, p.model_id, p.base_label, p.base_score,
                   p.top1_label, p.top1_score, o.status
            FROM ai_predictions p JOIN observations o ON o.id = p.observation_id
            WHERE p.observation_id IN (
                SELECT observation_id FROM ai_predictions
                WHERE lower(prediction_label) = 'undefined' AND prediction_species_id IS NULL)
            ORDER BY p.observation_id, p.model_id, p.photo_id""")).fetchall()
    series = {}
    for r in rows:
        series.setdefault((r.observation_id, r.model_id), []).append(r)
    outcome = Counter()
    pending = Counter()
    examples = []
    for (obs, model), frames in series.items():
        fb = undefined_hint_fallback(frames, frames[0].top1_label, frames[0].top1_score)
        lbl = fb[0] if fb else 'undefined (unchanged)'
        outcome[lbl] += 1
        if frames[0].status != 'completed':
            pending[lbl] += 1
        if len(examples) < args.limit or obs == 147289:
            frame_txt = ', '.join(f"{f.base_label}:{f.base_score or 0:.2f}/{f.top1_label}" for f in frames)
            examples.append(f"obs {obs} m{model} [{frames[0].status}] -> {fb} | {frame_txt}")
    print(f"series x model with 'undefined' answer: {len(series)}")
    print("hint would show (all / not completed):")
    for lbl, n in outcome.most_common():
        print(f"  {lbl:25s} {n:6d} / {pending[lbl]}")
    print("\nexamples:")
    print('\n'.join(examples))


if __name__ == '__main__':
    main()
