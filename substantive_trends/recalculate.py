"""Recalculate the archived October trend study from the frozen public dataset."""
import calendar
import csv
import hashlib
import json
import os
import tempfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OCTOBER_DATASET = ROOT / 'hosted/site/data/aws-announcements-2026-11-27.parquet'
OCTOBER_DATASET_SHA256 = '842443ddc31de0723c5a2edb58f3b066e4ff8c13d3a0d3a7e5525f3b814b74f7'
# Preserve which full CSV the original study used, although the rebuild needs only public fields.
OCTOBER_SOURCE_CSV_SHA256 = '132d315f2d2aad64a2ab54fe848c975f25f45e27e85e8c9bef3e231116a48307'
GROUPS = {'all': {'1','2','3','4','5','NA','U'}, 'parameter': {'1'},
          'refinement': {'2'}, 'broad': {'2','3','4','5'},
          'strict': {'3','4','5'}, 'outside': {'NA'}, 'unresolved': {'U'}}

def write_csv(name, rows):
    with (HERE/name).open('w', newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

def growth(current, previous):
    return 100*(current/previous-1) if previous else None

def measure(rows, start, end):
    selected=[r for r in rows if start <= r['_date'] <= end]
    counts=Counter(r['product_change_level'] for r in selected)
    result={'start':str(start),'end':str(end),'days':(end-start).days+1}
    for name,levels in GROUPS.items():
        result[name]=sum(counts[level] for level in levels)
        result[name+'_per_30_days']=result[name]*30/result['days']
    assert result['all']==result['parameter']+result['broad']+result['outside']+result['unresolved']
    assert result['broad']==result['refinement']+result['strict']
    return result

def main():
    import duckdb

    assert hashlib.sha256(OCTOBER_DATASET.read_bytes()).hexdigest() == OCTOBER_DATASET_SHA256, 'October dataset changed'
    with duckdb.connect() as db:
        records = db.execute('''
            select announcement_date, source_url, product_change_level, service
            from read_parquet(?) order by announcement_date, source_url
        ''', [str(OCTOBER_DATASET)]).fetchall()
    assert len(records) == 22_588 and len({row[1] for row in records}) == 22_588
    rows = [{'_date': day, 'product_change_level': level, 'service': service}
            for day, _, level, service in records]
    assert all(row['product_change_level'] in GROUPS['all'] for row in rows)
    years=[]
    for year in range(2021,2027):
        m={'year':year,**measure(rows,date(year,1,1),date(year,10,28))}
        for group in ('all','parameter','broad','strict'):
            m[group+'_share_pct']=100*m[group]/m['all']
            m[group+'_yoy_pct']=growth(m[group],years[-1][group]) if years else None
            m[group+'_rate_yoy_pct']=growth(m[group+'_per_30_days'],years[-1][group+'_per_30_days']) if years else None
        for group in ('broad','strict'):
            m[group+'_u_only_yoy_low_pct']=growth(m[group],years[-1][group]+years[-1]['unresolved']) if years else None
            m[group+'_u_only_yoy_high_pct']=growth(m[group]+m['unresolved'],years[-1][group]) if years else None
        years.append(m)
    # Reconcile with the independent period tables for the archived October window.
    archived = {row['year']: row for row in json.loads((HERE/'periods.json').read_text())['annual']}
    for m in years:
        totals = archived[m['year']]
        assert (m['all'], m['strict'], m['broad']) == (totals['announcements'], totals['strict'], totals['broad'])
    months=[]
    for year in range(2021,2027):
        for month in range(1,13 if year<2026 else 11):
            end=date(year,month,28 if (year,month)==(2026,10) else calendar.monthrange(year,month)[1])
            months.append({'month':f'{year}-{month:02}',**measure(rows,date(year,month,1),end)})
    recent=[]
    for year in (2025,2026):
        end=date(year,10,28)
        for label,offset in [('latest_90_days',0),('preceding_90_days',90)]:
            finish=end-timedelta(days=offset)
            recent.append({'year':year,'period':label,**measure(rows,finish-timedelta(days=89),finish)})
    services=[]
    tags=sorted({s for r in rows for s in r['service'].split('; ')})
    for tag in tags:
        srows=[r for r in rows if tag in r['service'].split('; ')]
        a=measure(srows,date(2025,1,1),date(2025,10,28));b=measure(srows,date(2026,1,1),date(2026,10,28))
        services.append({'service':tag,'broad_2025':a['broad'],'broad_2026':b['broad'],'broad_delta':b['broad']-a['broad'],
                         'strict_2025':a['strict'],'strict_2026':b['strict'],'strict_delta':b['strict']-a['strict']})
    services.sort(key=lambda r:(-r['strict_delta'],r['service']))
    for name,data in [('annual_matched.csv',years),('monthly.csv',months),('velocity_90_days.csv',recent),('service_changes.csv',services)]:write_csv(name,data)
    result={'source_sha256':OCTOBER_SOURCE_CSV_SHA256,'definitions':{k:sorted(v) for k,v in GROUPS.items()},'annual':years,'velocity':recent,
            'limits':['Descriptive corpus trends, not exhaustive AWS output.','AI-reviewed labels, not human ground truth.','U-only sensitivity excludes errors among assigned labels.','Broad and strict thresholds are analysis choices, not new taxonomy labels.']}
    (HERE/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    os.environ.setdefault('MPLCONFIGDIR',tempfile.gettempdir()+'/aws-trend-matplotlib')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'svg.hashsalt':'aws-substantive-2026-11-25','font.size':10})
    fig,axes=plt.subplots(2,1,figsize=(11,8),layout='constrained')
    for group,label,color in [('all','All announcements','#a3a9ad'),('broad','Refinements and additions (2–5)','#528f89'),('strict','New capabilities and larger additions (3–5)','#173d57')]:
        axes[0].plot([m['year'] for m in years],[m[group] for m in years],marker='o',label=label,color=color)
    axes[0].set(title='Matched annual periods: 1 January–28 October',ylabel='Announcements',ylim=(0,None));axes[0].legend(loc='upper left',fontsize=9)
    for group,label,color in [('broad','Levels 2–5','#528f89'),('strict','Levels 3–5','#173d57')]:
        axes[1].plot([date.fromisoformat(m['start']) for m in months],[m[group+'_per_30_days'] for m in months],label=label,color=color)
    axes[1].set(title='Monthly publication rate, normalised to 30 calendar days',ylabel='Announcements per 30 days',ylim=(0,None));axes[1].legend()
    for ax in axes:ax.grid(axis='y',alpha=.2)
    fig.suptitle('Reviewed AWS announcements: substantive trend comparisons',fontsize=15)
    fig.supxlabel('Collected corpus only · AI labels · Rare-category trends provisional · October 2026 ends on day 28',fontsize=9)
    fig.savefig(HERE/'trends.svg',metadata={'Date':None});fig.savefig(HERE/'trends.png',dpi=150);plt.close(fig)
    print(json.dumps({'latest_annual':years[-1],'velocity':recent,'top_service_increases':services[:8]},indent=2))

if __name__=='__main__':main()
