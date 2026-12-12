"""Exportación de solo lectura de los documentos PostgreSQL. No restaura ni modifica datos."""
import argparse, json, os
from datetime import datetime, timezone
from pathlib import Path

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destino',type=Path)
    args=parser.parse_args()
    import psycopg
    with psycopg.connect(os.environ['DATABASE_URL']) as conn:
        with conn.cursor() as cur:
            cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            cur.execute('SELECT nombre, contenido FROM tienda_documentos ORDER BY nombre')
            docs=dict(cur.fetchall())
    payload=json.dumps({'fecha':datetime.now(timezone.utc).isoformat(),'documentos':docs},ensure_ascii=False,indent=2)
    fd=os.open(args.destino,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as f: f.write(payload)
    print(f'Respaldo creado: {len(docs)} documentos. Guardar en lugar privado.')
if __name__=='__main__': main()
