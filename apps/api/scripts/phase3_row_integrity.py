"""Compare original COPY row values with a private backup, without restoring any DB.

Local-only prerequisites: reads docs/verification/PHASE_3_DATA_BASELINE.json and the private
pg_dump it names, both of which live outside the repository. Supply them separately; this
one-off audit cannot run from a fresh clone.

pg_restore is resolved from PATH, or passed explicitly with --pg-restore. The comparison is
read-only and reports counts only, never row values or credentials.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import argparse,hashlib,json,re,shutil,subprocess
from sqlalchemy import text,inspect
from psycopg import sql
from app.db.session import engine

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--pg-restore',dest='pg_restore',help='Path to pg_restore (default: resolved from PATH)')
options=parser.parse_args()
pg_restore=options.pg_restore or shutil.which('pg_restore')
if not pg_restore:raise SystemExit('pg_restore was not found; add the PostgreSQL bin directory to PATH or pass --pg-restore')

root=Path(__file__).resolve().parents[3]
baseline=json.loads((root/'docs/verification/PHASE_3_DATA_BASELINE.json').read_text(encoding='utf-8'))
if hashlib.sha256(Path(baseline['backup_path']).read_bytes()).hexdigest()!=baseline['backup_sha256']:raise RuntimeError('Private baseline backup checksum mismatch')
result=subprocess.run([pg_restore,'--data-only','--file=-',baseline['backup_path']],capture_output=True,check=True)
dump=result.stdout.decode('utf-8').replace('\r\n','\n');report={}
tables=set(inspect(engine).get_table_names())
with engine.connect() as connection:
    connection.execute(text('SET TRANSACTION READ ONLY'));connection.execute(text("SET LOCAL TIME ZONE 'UTC'"))
    if connection.scalar(text('SELECT current_database()'))!='opportunityos':raise RuntimeError('Unexpected database')
    cursor=connection.connection.driver_connection.cursor()
    for match in re.finditer(r'COPY public\."?(\w+)"? \(([^\n]+)\) FROM stdin;\n',dump):
        table,columns=match.groups()
        tail=dump[match.end():]
        data='' if tail.startswith('\\.\n') else tail.split('\n\\.\n',1)[0]
        if table not in tables or table=='alembic_version':continue
        cols=[c.strip().strip('"') for c in columns.split(',')]
        query=sql.SQL('COPY (SELECT {} FROM {}) TO STDOUT').format(sql.SQL(', ').join(map(sql.Identifier,cols)),sql.Identifier(table))
        current=bytearray()
        with cursor.copy(query) as stream:
            for chunk in stream:current.extend(chunk)
        before=[line.split('\t') for line in data.split('\n') if line]
        after=[line.split('\t') for line in current.decode('utf-8').split('\n') if line]
        if 'id' in cols:
            key=cols.index('id');lookup={row[key]:row for row in after};changed={};missing=[]
            for row in before:
                if row[key] not in lookup:missing.append(row[key]);continue
                fields=[cols[i] for i,(a,b) in enumerate(zip(row,lookup[row[key]])) if a!=b]
                for name in fields:changed[name]=changed.get(name,0)+1
            report[table]={'original_rows':len(before),'missing_ids':missing,'changed_column_counts':changed,'unchanged_rows':sum(row==lookup.get(row[key]) for row in before)}
        else:report[table]={'original_rows':len(before),'original_rows_missing':len({tuple(r) for r in before}-{tuple(r) for r in after})}
out={'method':'Read-only COPY comparison against the pre-Phase-3 private pg_dump. No restore or writes. Values and credentials omitted.','backup_hash_verified':True,'tables':report,'schema_version_comparison':'Expected Alembic head change excluded from user-data comparison'}
(root/'docs/verification/PHASE_3_ROW_INTEGRITY.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
print(json.dumps({'tables_checked':len(report),'changed_columns':{t:v['changed_column_counts'] for t,v in report.items() if v.get('changed_column_counts')},'original_rows_missing':sum(len(v.get('missing_ids',[]))+v.get('original_rows_missing',0) for v in report.values())}))
