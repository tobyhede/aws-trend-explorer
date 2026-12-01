"""Check the revised data through the explorer's query and drilldown entry points."""
import csv
import json
import sys
from pathlib import Path
import duckdb
from build import REVIEWED, BASE
from refresh import BASELINE_COUNT, BASELINE_CUTOFF, check_readings, inputs, load, release
from refresh_collect import check_sources

REFRESH_COUNT = len(inputs())
EXPECTED_COUNT = BASELINE_COUNT + REFRESH_COUNT

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import serve

def verify_chart_labels():
    """Every year has an axis label in each chart, and each annual bar shows its total."""
    import re
    for svg,source,key in [('annual.svg','matched.csv','year'),('annual_full.svg','annual.csv','year'),('monthly.svg','monthly.csv','month')]:
        rows=list(csv.DictReader((HERE/source).open()))
        years=sorted({r[key][:4] for r in rows})
        text=(HERE/svg).read_text()
        labels=re.findall(r'<text [^>]*y="525"[^>]*>(\d{4})</text>',text)
        assert sorted(set(labels))==years and len(labels)==len(years), f'{svg}: year labels {labels} != {years}'
        if key=='year':
            totals={}
            for r in rows:totals[r['year']]=totals.get(r['year'],0)+int(r['announcements'])
            shown=re.findall(r'<text [^>]*font-size="14" text-anchor="middle">([\d,]+)</text>',text)
            assert shown==[f'{totals[y]:,}' for y in years], f'{svg}: bar totals {shown}'

def verify_public_dataset(db):
    """The public dataset holds every record, the nine public fields and no saved announcement text."""
    from public_dataset import FIELDS, PATH
    assert PATH.is_file(), f'Public dataset missing: run product_change/public_dataset.py ({PATH.name})'
    assert [p.name for p in PATH.parent.glob('*.parquet')]==[PATH.name]
    file=str(PATH)
    schema={name:kind for name,kind,*_ in db.execute('describe select * from read_parquet(?)',[file]).fetchall()}
    assert list(schema)==FIELDS and len(FIELDS)==9 and 'announcement_text' not in schema
    assert schema['announcement_date']=='DATE' and all(kind=='VARCHAR' for name,kind in schema.items() if name!='announcement_date')
    assert db.execute('select count(*),count(distinct source_url) from read_parquet(?)',[file]).fetchone()==(EXPECTED_COUNT,EXPECTED_COUNT)
    assert db.execute("select min(announcement_date) from read_parquet(?)",[file]).fetchone()[0].year==2010
    # A record with no service tag carries 'unknown', never an empty or missing tag.
    assert db.execute("select count(*) from read_parquet(?) where service is null or service=''",[file]).fetchone()[0]==0
    columns=','.join(FIELDS)
    for left,right in [('announcements','read_parquet(?)'),('read_parquet(?)','announcements')]:
        assert db.execute(f'select count(*) from (select {columns} from {left} except select {columns} from {right})',[file]).fetchone()[0]==0
    text_fields=" || ' ' || ".join(f"coalesce(p.{name},'')" for name in FIELDS if name not in ['announcement_date','title'])
    leaked=db.execute(f"""select count(*) from read_parquet(?) p join announcements a using (source_url)
        where length(a.announcement_text)>length(a.title) and contains({text_fields},a.announcement_text)""",[file]).fetchone()[0]
    assert leaked==0, f'{leaked} public records contain saved announcement text'
    baseline_version = release()['baseline_version']
    baseline = HERE.parent / 'hosted/site/data' / f'aws-announcements-{baseline_version}.parquet'
    assert baseline.is_file(), 'the previous public release is needed to check that its records are unchanged'
    old_query = f'select {columns} from read_parquet(?)'
    new_query = f"select {columns} from read_parquet(?) where announcement_date <= date '{BASELINE_CUTOFF}'"
    for left, right, args in [(old_query, new_query, [str(baseline), file]), (new_query, old_query, [file, str(baseline)])]:
        assert db.execute(f'select count(*) from ({left} except all {right})', args).fetchone()[0] == 0, 'a baseline public record changed'

def verify():
    from historical import load_initial, verify_recent_baseline
    check_sources()
    check_readings()
    with duckdb.connect(str(HERE.parent/'announcements.duckdb'),read_only=True) as db:
        data=serve.overview(db,{})
        for row in data['magnitude']:
            q={'scope':row['scope'],'magnitude':row['rating'],'magnitude_matched':'1','from':f"{row['year']}-01-01",'to':f"{row['year']}-{serve.LAST:%m-%d}"}
            where,args=serve.filters(q);drill,extra=serve.drill(q)
            if row['scope'] is None:
                where += ' AND primary_scope IS NULL'
            actual=db.execute('select count(*) from announcements where '+where+drill,args+extra).fetchone()[0]
            assert actual==row['n']
        for y in [2025, 2026]:
            total = db.execute(f"select count(*) from announcements where year(announcement_date)=? and {serve.MATCHED_PERIOD}", [y]).fetchone()[0]
            assert sum(r['n'] for r in data['magnitude']+data['magnitude_excluded'] if r['year']==y)==total
        for row in data['product_annual']:
            q={'magnitude':row['level'],'from':f"{row['year']}-01-01",'to':f"{row['year']}-{serve.LAST:%m-%d}"}
            where,args=serve.filters(q);drill,extra=serve.drill(q)
            assert db.execute('select count(*) from announcements where '+where+drill,args+extra).fetchone()[0]==row['n']
        for row in data['product_monthly']:
            assert db.execute("select count(*) from announcements where strftime(announcement_date,'%Y-%m')=? and product_change_level=?",[row['month'],row['level']]).fetchone()[0]==row['n']
        decisions=db.sql('select * from product_change_decisions').fetchall()
        expected={r[0]:r[1] for r in decisions}
        assert len(expected)==EXPECTED_COUNT
        verify_recent_baseline(decisions)
        from historical import load_historical
        from early_label import load_early, apply_corrections
        decision_map={r[0]:tuple(r[1:]) for r in decisions}
        assert all(decision_map[url]==row for url,row in load_historical(db).items()), 'a 2021–2024 decision changed'
        refresh_rows, refresh_decisions = load()
        assert all(decision_map[url] == rating for url, rating in refresh_decisions.items())
        assert {row[0] for row in db.execute("select source_url from announcements where announcement_date > ?", [BASELINE_CUTOFF]).fetchall()} == {r['source_url'] for r in refresh_rows}
        early=load_early()
        early=apply_corrections(early,{k:v for k,v in REVIEWED.items() if BASE+k in early})
        assert len(early)==8421 and all(decision_map[url]==row for url,row in early.items()), 'a 2010–2020 decision does not replay its saved evidence and recorded corrections'
        assert db.sql("select count(*) from announcements where announcement_date < '2021-01-01'").fetchone()[0]==8421
        for column in ['primary_scope','title_stage','release_type','enhancement_facets','legacy_category','magnitude','affected_workload','magnitude_reason','magnitude_review']:
            assert db.sql(f"select count(*) from announcements where announcement_date < '2021-01-01' and {column} is not null").fetchone()[0]==0, column
        sources, initial=load_initial(db)
        assert len(sources)==9247
        assert db.sql("select count(*) from announcements where announcement_date < '2025-01-01' and primary_scope is not null").fetchone()[0]==0
        assert dict(db.sql('select year(announcement_date),count(*) from announcements group by 1').fetchall())=={2010:66,2011:82,2012:91,2013:185,2014:295,2015:452,2016:640,2017:1023,2018:1433,2019:1860,2020:2294,
            2021:2084,2022:2103,2023:2715,2024:2345,2025:2663,2026:2257 + REFRESH_COUNT}
        report=json.loads((HERE/'review_report.json').read_text())
        assert report['source_records']==4920 and report['sample_size']==120
        assert dict(db.sql(f"select product_change_level,count(*) from announcements where announcement_date between '2025-01-01' and '{BASELINE_CUTOFF}' group by 1").fetchall())==report['counts']
        audit=json.loads((HERE/'sample_audit.json').read_text())
        assert len(audit)==120 and len({r['source_url'] for r in audit})==120
        assert sum(r['first_level']==r['independent_level'] for r in audit)==report['independent_exact_agreement']
        assert all(expected[r['source_url']]==r['final_level'] for r in audit)
        for name in ['annual','monthly','service_matched']:
            aggregate=list(csv.DictReader((HERE/(name+'.csv')).open()))
            assert aggregate and all(int(r['announcements'])>0 for r in aggregate)
            if name in ['annual','monthly']:assert sum(int(r['announcements']) for r in aggregate)==EXPECTED_COUNT
            else:
                actual={(str(y),service,level):n for y,service,level,n in db.sql(f"select year(announcement_date),tag,product_change_level,count(*) from announcements,unnest(string_split(service,'; ')) tags(tag) where {serve.MATCHED_PERIOD} group by 1,2,3").fetchall()}
                assert {(r['year'],r['service'],r['level']):int(r['announcements']) for r in aggregate}==actual
        for name in ['matched.svg','annual.svg','annual_full.svg','monthly.svg']:
            assert '<svg' in (HERE/name).read_text()
        verify_chart_labels()
        for path,(level,_) in REVIEWED.items():assert expected[BASE+path]==level
        for ext in ['csv','json']:
            with (HERE/('announcements.'+ext)).open() as f:
                rows=list(csv.DictReader(f)) if ext=='csv' else json.load(f)
            assert len(rows)==EXPECTED_COUNT and {r['source_url']:r['product_change_level'] for r in rows}==expected
            assert not any('magnitude' in key for key in rows[0])
            for row in rows:
                assert decision_map[row['source_url']]==(row['product_change_level'],row['product_change_reason'],row['product_change_basis'])
        verify_public_dataset(db)
    html=(HERE.parent/'index.html').read_text()
    assert 'architectureTitle' not in html and '/architecture.js' not in html
    print(f'Verified source coverage, unchanged baseline ratings, refresh ratings, chart counts, and all {EXPECTED_COUNT:,} CSV/JSON records.')
if __name__=='__main__':verify()
