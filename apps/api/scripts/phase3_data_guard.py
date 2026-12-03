"""Snapshot and verify development IDs; backups are private and never restored here.

Local-only prerequisites: the verify path reads docs/verification/PHASE_3_DATA_BASELINE.json,
which records a private pg_dump path and its hash. That baseline and archive are machine-local
and are not in the repository, so supply them separately before verifying. The default path is
read-only and prints aggregate counts only; --baseline writes the private archive and refuses
to replace an existing baseline.

pg_dump is resolved from PATH, or passed explicitly with --pg-dump, instead of a hard-coded
PostgreSQL install path.
"""
import argparse,hashlib,json,os,shutil,subprocess
from datetime import datetime,timezone
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import inspect,text
from app.db.session import engine

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'docs/verification/PHASE_3_DATA_BASELINE.json'

def tool(name,override=None):
    path=override or shutil.which(name)
    if not path:raise RuntimeError(name+' was not found; add the PostgreSQL bin directory to PATH or pass an explicit override')
    return path

def snapshot():
    result={}
    with engine.connect() as c:
        c.execute(text('SET TRANSACTION READ ONLY'))
        if c.execute(text('SELECT current_database()')).scalar()!='opportunityos':raise RuntimeError('Wrong development database identity')
        for table in inspect(engine).get_table_names():
            pk=inspect(engine).get_pk_constraint(table)['constrained_columns']
            entry={'count':c.execute(text(f'SELECT count(*) FROM "{table}"')).scalar()}
            if pk==['id']:
                ids=list(c.execute(text(f'SELECT id FROM "{table}" ORDER BY id')).scalars());entry.update(ids=ids,fingerprint=hashlib.sha256(','.join(map(str,ids)).encode()).hexdigest())
            result[table]=entry
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline',action='store_true',help='Create the private pre-Phase-3 archive and ID baseline; refuses to replace an existing baseline')
    parser.add_argument('--pg-dump',dest='pg_dump',help='Path to pg_dump (default: resolved from PATH)')
    args=parser.parse_args()
    now=datetime.now(timezone.utc).isoformat()
    if args.baseline:
        if BASE.exists():raise RuntimeError('Baseline already exists; refusing to replace it')
        directory=Path.home()/'.codex/backups/opportunityos';directory.mkdir(parents=True,exist_ok=True)
        backup=directory/('phase3-before-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.dump')
        u=engine.url;env={**os.environ,'PGPASSWORD':u.password or '', 'PGCONNECT_TIMEOUT':'5'}
        cmd=[tool('pg_dump',args.pg_dump),'--format=custom','--host',u.host,'--port',str(u.port or 5432),'--username',u.username,'--dbname',u.database,'--file',str(backup)]
        subprocess.run(cmd,env=env,capture_output=True,check=True)
        data={'checked_at':now,'backup_path':str(backup),'backup_sha256':hashlib.sha256(backup.read_bytes()).hexdigest(),'tables':snapshot()}
        BASE.parent.mkdir(exist_ok=True);BASE.write_text(json.dumps(data,indent=2),encoding='utf-8');print('Private pre-Phase-3 backup and ID baseline created.')
    else:
        baseline=json.loads(BASE.read_text(encoding='utf-8'));current=snapshot();missing={}
        for table,old in baseline['tables'].items():
            if old.get('ids'):
                lost=sorted(set(old['ids'])-set(current.get(table,{}).get('ids',[])))
                if lost:missing[table]=lost
        data={'checked_at':now,'original_ids_preserved':not missing,'missing_ids':missing,'backup_available':Path(baseline['backup_path']).is_file(),'counts':{t:{'before':baseline['tables'].get(t,{}).get('count',0),'now':v['count']} for t,v in current.items()}}
        (BASE.parent/'PHASE_3_DATA_INTEGRITY.json').write_text(json.dumps(data,indent=2),encoding='utf-8');print(json.dumps({'original_ids_preserved':not missing,'backup_available':data['backup_available']}))
        if missing:raise SystemExit(1)

if __name__=='__main__':main()
