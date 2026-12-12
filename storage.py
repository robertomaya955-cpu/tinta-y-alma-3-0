"""PostgreSQL storage, compatible with existing tienda_documentos."""
import os
from copy import deepcopy
import psycopg
from psycopg.types.json import Jsonb


def _url():
    url = os.environ.get('DATABASE_URL')
    if not url:
        raise RuntimeError('Falta DATABASE_URL: no se guardarán pedidos sin base de datos permanente')
    return url


def _ensure(cur):
    cur.execute('CREATE TABLE IF NOT EXISTS tienda_documentos (nombre TEXT PRIMARY KEY, contenido JSONB NOT NULL)')


def load_document(name, default):
    with psycopg.connect(_url()) as conn, conn.cursor() as cur:
        _ensure(cur)
        cur.execute('SELECT contenido FROM tienda_documentos WHERE nombre = %s', (name,))
        row = cur.fetchone()
        return row[0] if row else deepcopy(default)


def save_document(name, data):
    with psycopg.connect(_url()) as conn, conn.cursor() as cur:
        _ensure(cur)
        cur.execute('INSERT INTO tienda_documentos(nombre, contenido) VALUES (%s, %s) ON CONFLICT(nombre) DO UPDATE SET contenido=EXCLUDED.contenido', (name, Jsonb(data)))


def update_document(name, default, transform):
    """Atomic read/modify/write; transform returns the replacement document."""
    with psycopg.connect(_url()) as conn, conn.cursor() as cur:
        _ensure(cur)
        cur.execute('INSERT INTO tienda_documentos(nombre, contenido) VALUES (%s, %s) ON CONFLICT(nombre) DO NOTHING', (name, Jsonb(default)))
        cur.execute('SELECT contenido FROM tienda_documentos WHERE nombre = %s FOR UPDATE', (name,))
        data = transform(cur.fetchone()[0])
        cur.execute('UPDATE tienda_documentos SET contenido = %s WHERE nombre = %s', (Jsonb(data), name))
        return data


def update_documents(defaults, transform):
    """Lock related documents in consistent order and commit together."""
    with psycopg.connect(_url()) as conn, conn.cursor() as cur:
        _ensure(cur)
        docs={}
        for name in sorted(defaults):
            cur.execute('INSERT INTO tienda_documentos(nombre, contenido) VALUES (%s,%s) ON CONFLICT(nombre) DO NOTHING',(name,Jsonb(defaults[name])))
            cur.execute('SELECT contenido FROM tienda_documentos WHERE nombre=%s FOR UPDATE',(name,))
            docs[name]=cur.fetchone()[0]
        docs=transform(docs)
        for name in sorted(defaults):
            cur.execute('UPDATE tienda_documentos SET contenido=%s WHERE nombre=%s',(Jsonb(docs[name]),name))
        return docs


def _database_clock(cur):
    cur.execute(
        "SELECT EXTRACT(EPOCH FROM clock_timestamp())::double precision"
    )
    return float(cur.fetchone()[0])


def load_document_with_clock(name, default):
    """Read a document and obtain the database clock."""

    with psycopg.connect(_url()) as conn, conn.cursor() as cur:

        _ensure(cur)

        cur.execute(
            "SELECT contenido FROM tienda_documentos WHERE nombre=%s",
            (name,)
        )

        row = cur.fetchone()

        data = row[0] if row else deepcopy(default)

        now = _database_clock(cur)

        return data, now


def update_document_with_clock(name, default, transform):
    """Lock the document before obtaining the database clock."""

    with psycopg.connect(_url()) as conn, conn.cursor() as cur:

        _ensure(cur)

        cur.execute(
            "INSERT INTO tienda_documentos(nombre, contenido) "
            "VALUES (%s,%s) ON CONFLICT(nombre) DO NOTHING",
            (name, Jsonb(default))
        )

        cur.execute(
            "SELECT contenido FROM tienda_documentos "
            "WHERE nombre=%s FOR UPDATE",
            (name,)
        )

        data = cur.fetchone()[0]

        now = _database_clock(cur)

        replacement = transform(data, now)

        cur.execute(
            "UPDATE tienda_documentos SET contenido=%s WHERE nombre=%s",
            (Jsonb(replacement), name)
        )

        return replacement


def update_documents_with_clock(defaults, transform):

    with psycopg.connect(_url()) as conn, conn.cursor() as cur:

        _ensure(cur)

        docs = {}

        for name in sorted(defaults):

            cur.execute(
                "INSERT INTO tienda_documentos(nombre, contenido) "
                "VALUES (%s,%s) "
                "ON CONFLICT(nombre) DO NOTHING",
                (name, Jsonb(defaults[name]))
            )

            cur.execute(
                "SELECT contenido FROM tienda_documentos "
                "WHERE nombre=%s FOR UPDATE",
                (name,)
            )

            docs[name] = cur.fetchone()[0]

        anteriores = deepcopy(docs)

        now = _database_clock(cur)

        docs = transform(docs, now)

        if not isinstance(docs, dict):

            raise ValueError(
                "Resultado transaccional no valido"
            )

        if set(docs) != set(defaults):

            raise ValueError(
                "Documentos transaccionales incorrectos"
            )

        for name in sorted(defaults):

            cur.execute(
                "UPDATE tienda_documentos "
                "SET contenido=%s "
                "WHERE nombre=%s "
                "AND contenido IS DISTINCT FROM %s",
                (
                    Jsonb(docs[name]),
                    name,
                    Jsonb(docs[name])
                )
            )

        return docs



def load_documents_with_clock(defaults):

    if not isinstance(defaults, dict):

        raise ValueError(
            "Documentos no validos"
        )

    if not defaults:

        raise ValueError(
            "No se indicaron documentos"
        )

    if any(
        not isinstance(name, str) or not name
        for name in defaults
    ):

        raise ValueError(
            "Nombre de documento no valido"
        )

    docs = deepcopy(defaults)

    with psycopg.connect(_url()) as conn:

        with conn.cursor() as cur:

            cur.execute(
                "SET TRANSACTION READ ONLY"
            )

            cur.execute(
                "SELECT to_regclass(%s)",
                ("public.tienda_documentos",)
            )

            existe = cur.fetchone()[0]

            if existe is not None:

                cur.execute(
                    "SELECT nombre, contenido "
                    "FROM public.tienda_documentos "
                    "WHERE nombre = ANY(%s)",
                    (list(defaults),)
                )

                for name, contenido in cur.fetchall():

                    docs[name] = contenido

            now = _database_clock(cur)

    return docs, now
