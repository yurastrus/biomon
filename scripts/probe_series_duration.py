"""Read-only probe: how long do CT series last (first to last frame)?

Splits closed series (completed/archived) by the consensus primary species:
  animal - a real species (id > 0) or a wild animal group (bird, mustelid...)
  empty  - consensus 'empty' (-1)
Humans, vehicles, domestic animals, 'other' and 'not identifiable' are left out.
Frames with the 1900 placeholder time (no EXIF) are ignored.

    venv/Scripts/python -m scripts.probe_series_duration [--institution-id 6] [--year 2025]
"""
import argparse
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from app.camera_traps.consensus import consensus_ctes

# Generic negative ids that are still wild animals.
ANIMAL_GROUP_IDS = [-30, -29, -28, -27, -25, -24, -23, -22, -21, -20, -18,
                    -17, -16, -15, -14, -13, -12, -9, -8]


def plot_density(rows, out_path):
    """KDE of log10(duration) for series longer than 0 s; the 0 s share goes in the legend."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    from scipy.stats import gaussian_kde

    series = {'animal': ('Тварини', '#257de0'), 'empty': ('Пусто', '#f47230')}
    fig, ax = plt.subplots(figsize=(9, 5), dpi=150)
    grid = np.linspace(0, np.log10(20000), 600)
    for kind, (label, color) in series.items():
        sec = np.array([float(s) for k, s in rows if k == kind])
        pos = sec[sec >= 1]
        zero = 100 * (1 - len(pos) / len(sec))
        dens = gaussian_kde(np.log10(pos), bw_method=0.15)(grid)
        ax.plot(10 ** grid, dens, color=color, lw=2,
                label=f'{label}: ' + f'{len(sec):,}'.replace(',', ' ')
                + f' серій, з них {zero:.0f} % тривають 0 с (не на кривій)')
        ax.fill_between(10 ** grid, dens, color=color, alpha=0.12, lw=0)
        med = np.median(pos)
        ax.axvline(med, color=color, lw=1, ls=':')
        ax.text(med, ax.get_ylim()[1] * 0.02, f' медіана серій > 0 с: {med:.0f} с', color='#555',
                fontsize=8, rotation=90, va='bottom')
    ax.set_xscale('log')
    ax.set_xticks([1, 5, 10, 30, 60, 120, 300, 600, 1800, 3600, 14400])
    ax.set_xticklabels(['1 с', '5 с', '10 с', '30 с', '1 хв', '2 хв', '5 хв',
                        '10 хв', '30 хв', '1 год', '4 год'])
    ax.set_xlim(1, 20000)
    ax.set_ylim(bottom=0)
    ax.set_xlabel('Тривалість серії, від першого до останнього кадру (лог. шкала)')
    ax.set_ylabel('Щільність (на лог. шкалі)')
    ax.set_title('Тривалість закритих серій CT, уся база (серії > 0 с)', loc='left')
    for s in ('top', 'right'):
        ax.spines[s].set_visible(False)
    ax.grid(axis='x', color='#e5e5e5', lw=0.8)
    ax.legend(frameon=False, fontsize=9, loc='upper right')
    fig.tight_layout()
    fig.savefig(out_path)
    print('saved', out_path)


def plot_density_linear(rows, out_path, max_s):
    """KDE on a linear axis 0..max_s for series longer than 0 s.

    Reflected at 0 so the curve does not leak below zero. Shares of 0 s and
    of series beyond max_s go in the legend.
    """
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    from scipy.stats import gaussian_kde

    series = {'animal': ('Тварини', '#257de0'), 'empty': ('Пусто', '#f47230')}
    fig, ax = plt.subplots(figsize=(9, 5), dpi=150)
    grid = np.linspace(0, max_s, 800)
    for kind, (label, color) in series.items():
        sec = np.array([float(s) for k, s in rows if k == kind])
        pos = sec[sec >= 1]
        zero = 100 * (1 - len(pos) / len(sec))
        beyond = 100 * np.mean(sec > max_s)
        kde = gaussian_kde(np.concatenate([pos, -pos]), bw_method=0.02)
        dens = 2 * kde(grid)
        ax.plot(grid, dens, color=color, lw=2,
                label=f'{label}: ' + f'{len(sec):,}'.replace(',', ' ')
                + f' серій; 0 с: {zero:.0f} % (не на кривій); понад {max_s} с: {beyond:.1f} %')
        ax.fill_between(grid, dens, color=color, alpha=0.12, lw=0)
    ax.axvline(60, color='#999', lw=1, ls='--')
    ax.text(60, ax.get_ylim()[1] * 0.55, ' 60 с: поріг паузи між серіями', color='#555',
            fontsize=8, va='top')
    ax.set_xlim(0, max_s)
    ax.set_ylim(bottom=0)
    ax.set_xlabel('Тривалість серії, від першого до останнього кадру, с')
    ax.set_ylabel('Щільність')
    ax.set_title('Тривалість закритих серій CT, уся база (серії > 0 с)', loc='left')
    for s in ('top', 'right'):
        ax.spines[s].set_visible(False)
    ax.grid(axis='x', color='#e5e5e5', lw=0.8)
    ax.legend(frameon=False, fontsize=9, loc='upper right')
    fig.tight_layout()
    fig.savefig(out_path)
    print('saved', out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--institution-id', type=int)
    ap.add_argument('--year', type=int)
    ap.add_argument('--plot', metavar='PNG',
                    help='write a density plot (log time axis) instead of the table')
    ap.add_argument('--linear', type=int, metavar='MAX_S',
                    help='with --plot: linear time axis from 0 to MAX_S seconds')
    a = ap.parse_args()

    load_dotenv('.env')
    eng = create_engine(os.environ.get('CT_DATABASE_URI') or os.environ['CT_DATABASE_URL'])

    scope = ["o.status IN ('completed', 'archived')"]
    params = {'groups': ANIMAL_GROUP_IDS}
    if a.institution_id:
        scope.append("EXISTS (SELECT 1 FROM location_institutions li "
                     "WHERE li.location_id = o.location_id AND li.institution_id = :inst)")
        params['inst'] = a.institution_id
    if a.year:
        scope.append("DATE_PART('year', o.series_start_time) = :yr")
        params['yr'] = a.year

    sql = f"""
    WITH Scoped AS (
        SELECT o.id AS observation_id FROM observations o
        JOIN locations l ON l.id = o.location_id
        WHERE l.is_valid IS NOT FALSE AND {' AND '.join(scope)}
    ),
    {consensus_ctes('''FROM identifications i JOIN photos p ON i.photo_id = p.id
                       JOIN Scoped s ON s.observation_id = p.observation_id''',
                    'vote_count DESC, max_quantity DESC, species_id')},
    Dur AS (
        SELECT p.observation_id,
               EXTRACT(EPOCH FROM MAX(p.captured_at) - MIN(p.captured_at)) AS sec,
               COUNT(*) AS n_photos
        FROM photos p JOIN Scoped s ON s.observation_id = p.observation_id
        WHERE p.captured_at > '1901-01-01'
        GROUP BY p.observation_id
    ),
    Cls AS (
        SELECT d.*, CASE WHEN rc.species_id = -1 THEN 'empty'
                         WHEN rc.species_id > 0 OR rc.species_id = ANY(:groups) THEN 'animal'
                    END AS kind
        FROM Dur d JOIN RankedConsensus rc
          ON rc.observation_id = d.observation_id AND rc.rn = 1
    )
    SELECT kind, COUNT(*) n,
           ROUND(AVG(sec)::numeric, 1) mean_s,
           PERCENTILE_CONT(ARRAY[0.25, 0.5, 0.75, 0.9, 0.95, 0.99])
               WITHIN GROUP (ORDER BY sec) pct,
           MAX(sec) max_s,
           ROUND(100.0 * AVG((sec = 0)::int), 1) pct_zero,
           ROUND(100.0 * AVG((sec > 60)::int), 1) pct_gt_1min,
           ROUND(100.0 * AVG((sec > 300)::int), 1) pct_gt_5min,
           ROUND(100.0 * AVG((sec > 1800)::int), 1) pct_gt_30min,
           PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY n_photos) med_photos,
           ROUND(AVG(n_photos)::numeric, 1) mean_photos
    FROM Cls WHERE kind IS NOT NULL GROUP BY kind ORDER BY kind
    """
    if a.plot:
        raw_sql = sql.split('SELECT kind, COUNT(*) n')[0] + \
            "SELECT kind, sec FROM Cls WHERE kind IS NOT NULL"
        with eng.connect() as c:
            c.execute(text("SET TRANSACTION READ ONLY"))
            rows = c.execute(text(raw_sql), params).all()
        if a.linear:
            plot_density_linear(rows, a.plot, a.linear)
        else:
            plot_density(rows, a.plot)
        return

    with eng.connect() as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        for r in c.execute(text(sql), params).mappings():
            p = [round(x) for x in r['pct']]
            print(f"{r['kind']}: n={r['n']}, mean={r['mean_s']} s, "
                  f"p25/50/75/90/95/99 = {p} s, max={int(r['max_s'])} s, "
                  f"0 s: {r['pct_zero']}%, >1 min: {r['pct_gt_1min']}%, "
                  f">5 min: {r['pct_gt_5min']}%, >30 min: {r['pct_gt_30min']}%, "
                  f"photos median {r['med_photos']}, mean {r['mean_photos']}")


if __name__ == '__main__':
    main()
