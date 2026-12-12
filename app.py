import os
import io
import json
import secrets
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from flask import abort, send_file
from itsdangerous import URLSafeSerializer, BadSignature
from werkzeug.utils import secure_filename
from pypdf import PdfReader
from flask import Flask, request, render_template_string, redirect, url_for, session, flash
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from storage import load_document, save_document, update_documents

import club
from seguridad_drive import pertenece_catalogo
import seguridad_admin as seguridad
import sesiones_admin as sesiones_seguras
from urllib.parse import urlsplit, unquote
from copy import deepcopy
from promociones import aplicar, activa, TZ
from cupones import crear as crear_cupon, calcular as calcular_cupones
from storage import update_document
from novedades import renovar, ventas_por_libro
from clientes import bp as clientes_bp, actual as cliente_actual, datos as datos_clientes

app = Flask(__name__)
app.register_blueprint(clientes_bp)
app.secret_key = os.environ["TINTA_ALMA_SECRET"]
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.environ.get("RENDER", "").lower() == "true" or os.environ.get("TINTA_ALMA_HTTPS") == "1")
# Uso local de prueba. Antes de publicar, configurar una clave segura y HTTPS.

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TOKEN_FILE = os.path.join(BASE_DIR, "token.json")
FOLDER_ID = "1IbFgn383EZkib2XiVOGxofpwDINYDiM1"
SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
BOOK_PRICES_FILE = os.path.join(BASE_DIR, "precios_libros.json")
ORDERS_FILE = os.path.join(BASE_DIR, "pedidos.json")
BOOK_META_FILE = os.path.join(BASE_DIR, "datos_libros.json")

HTML = '\n<!doctype html>\n<html lang="es">\n<head>\n<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n<title>Tinta y Alma | Biblioteca digital</title>\n<style>\n:root{--bg:#0d0b10;--panel:#1c1620;--panel2:#261c28;--rose:#f2bfd3;--muted:#d3c0ce;--line:#664458;--accent:#b56c93}\n*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 85% 0%,#301c30 0%,transparent 45%),var(--bg);color:#f9f4f7;font-family:Arial,Helvetica,sans-serif;line-height:1.5}\na{color:inherit;text-decoration:none}.shell{max-width:1240px;margin:auto;padding:0 22px}\nheader{border-bottom:1px solid #3b2939;background:#151019}.header-row{display:flex;align-items:center;justify-content:space-between;gap:20px;flex-wrap:wrap;padding:19px 0}\n.brand{font-family:Georgia,serif;font-size:29px;color:var(--rose);font-weight:bold;letter-spacing:1px}.brand small{display:block;font:12px Arial,sans-serif;color:var(--muted);letter-spacing:2px;text-transform:uppercase}\nnav{display:flex;gap:8px;flex-wrap:wrap}nav a{padding:10px 14px;border-radius:22px;color:#f2dce7}nav a:hover,nav a:first-child{background:#372237}\n.hero{margin:28px 0 20px;padding:43px 42px;border:1px solid #68435d;border-radius:24px;background:linear-gradient(115deg,#402238 0%,#221722 62%,#17141d 100%)}\n.kicker{color:#f4bdd2;font-size:12px;font-weight:bold;letter-spacing:3px;text-transform:uppercase}.hero h1{font:clamp(32px,5vw,57px) Georgia,serif;margin:10px 0 8px}.hero p{color:#e7d7e0;max-width:600px;font-size:17px;margin:0}\n.searchbar{display:flex;gap:10px;margin:22px 0 0;max-width:710px}.searchbar input{flex:1;min-width:0;padding:15px 19px;border:1px solid #9b728b;border-radius:14px;background:#fff;color:#241722;font-size:16px}.btn,button{display:inline-block;border:0;border-radius:13px;background:var(--accent);color:#fff;padding:12px 16px;font-weight:bold;cursor:pointer;font-size:14px}.btn:hover,button:hover{background:#bf759b}\n.section-head{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin:30px 0 15px}.section-head h2{font:27px Georgia,serif;color:#f4c9d9;margin:0}.subtle{color:var(--muted);font-size:14px}\n.categories{display:flex;gap:9px;flex-wrap:wrap;margin:15px 0 25px}.category{border:1px solid #79536d;background:#2b1e2b;padding:9px 13px;border-radius:30px;font-size:13px}.category.active{background:#b26b91;color:#fff;border-color:#e4a9c5}.tag{font-size:12px;color:#f2b9d4;margin-top:8px}.folders{display:flex;flex-wrap:wrap;gap:10px}.folder{background:#2c2030;border:1px solid #69465f;padding:12px 17px;border-radius:12px;color:#f6dbe7}.folder:hover{background:#483047}\n.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(185px,1fr));gap:18px}.book{min-width:0;background:var(--panel);border:1px solid #473044;border-radius:17px;padding:15px;display:flex;flex-direction:column;box-shadow:0 8px 25px #0003;transition:transform .2s,border-color .2s,box-shadow .2s}.book:hover{transform:translateY(-5px);border-color:#e0a0c1;box-shadow:0 14px 34px #0006}\n.cover-wrap{display:flex;align-items:center;justify-content:center;background:#302531;border-radius:11px;height:235px;overflow:hidden}.cover{max-width:100%;width:100%;height:100%;object-fit:contain}.missing{font-size:53px;color:#f0bfd1}\n.book-title{font-size:14px;font-weight:700;margin:13px 0 8px;overflow-wrap:anywhere;min-height:42px}.price{color:#f3b9d2;font-weight:bold;font-size:17px;margin:5px 0 10px}.pending{color:#c8b4c0;font-size:13px;margin:6px 0 12px}.book form{margin-top:auto}.book form button{width:100%;padding:11px 8px}.admin-price{margin-top:10px!important}.admin-price input{width:100%;padding:9px;border-radius:8px;border:1px solid #aa8ca0;margin:0 0 7px}\n.nuevo{align-self:flex-start;background:#b65b88;color:white;border:1px solid #e6c36a;border-radius:8px;padding:4px 9px;font-weight:bold;animation:brillo 3s infinite alternate}@keyframes brillo{to{box-shadow:0 0 9px #e6c36a}}@media(prefers-reduced-motion:reduce){.nuevo{animation:none}}.notice{background:#342233;border:1px solid #80516f;padding:16px;border-radius:12px}.pagination{display:flex;justify-content:center;align-items:center;gap:18px;flex-wrap:wrap;margin:34px 0 55px}.pagination a{background:#3a2637;border:1px solid #77506a;border-radius:12px;padding:10px 17px}.pagination a:hover{background:#58334e}\nfooter{border-top:1px solid #342535;padding:22px 0;color:#bba7b6;text-align:center;font-size:13px}\n@media(max-width:650px){.shell{padding:0 14px}.header-row{justify-content:center}.brand{text-align:center}nav{justify-content:center}.hero{padding:27px 20px}.searchbar{flex-direction:column}.grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.book{padding:10px}.cover-wrap{height:190px}.book-title{font-size:13px}nav a{padding:8px 10px}}\n\n.grid.grid-destacados {\n    grid-template-columns: repeat(4,minmax(0,1fr));\n}\n\n@media(max-width:850px) {\n    .grid.grid-destacados {\n        grid-template-columns: repeat(2,minmax(0,1fr));\n    }\n}\n\n</style></head>\n<body>\n<header><div class="shell header-row"><a class="brand" href="/">Tinta y Alma<small>Tu próxima lectura comienza aquí</small></a><nav><a href="/">📚 Libros</a><a href="/novedades">✨ Novedades</a><a href="/ofertas">🔥 Ofertas</a><a href="/club">🎁 Club</a><a href="/clientes/alertas">🔔 Avisos</a><a href="/packs">🎁 Packs</a><a href="/carrito">🛒 Carrito</a><a href="/clientes/perfil">👤 Mi cuenta</a><a href="/admin/pedidos">📦 Pedidos</a><a href="/admin/panel">⚙️ Administración</a></nav></div></header>\n<main class="shell">\n<section class="hero"><div class="kicker">Biblioteca digital</div><h1>Historias para llevar en el alma</h1><p>Explorá nuestra colección de libros digitales, descubrí nuevas lecturas y prepará tu pedido de forma sencilla.</p>\n<form method="get" class="searchbar"><input name="q" value="{{ q }}" placeholder="Buscar libros o carpetas..." aria-label="Buscar libros"><input type="hidden" name="folder" value="{{ folder_id }}"><input type="hidden" name="categoria" value="{{ categoria }}"><button type="submit">🔎 Buscar</button></form></section>\n<div class="section-head"><h2>📚 Elegí una categoría</h2></div>\n<div class="categories">{% for c in categorias %}<a class="category {% if categoria == c %}active{% endif %}" href="/?folder={{ folder_id|urlencode }}&q={{ q|urlencode }}&categoria={{ c|urlencode }}">{{ c }}</a>{% endfor %}</div>\n<p class="subtle">Categorías sugeridas automáticamente según el título. Pueden existir errores; el filtro se aplica a la carpeta abierta.</p>\n{% if parent_id %}<p><a class="btn" href="/?folder={{ parent_id }}">← Volver a la carpeta anterior</a></p>{% endif %}\n{% if error %}<p class="notice">{{ error }}</p>{% endif %}\n{% set carpetas = items | selectattr(\'type\',\'equalto\',\'folder\') | list %}\n{% set libros = items | selectattr(\'type\',\'equalto\',\'pdf\') | list %}\n{% if carpetas %}<div class="section-head"><h2>📂 Explorá por carpetas</h2></div><div class="folders">{% for item in carpetas %}<a class="folder" href="/?folder={{ item.id }}">📁 {{ item.name }}</a>{% endfor %}</div>{% endif %}\n{% if destacados %}<div class="section-head"><h2>✨ Novedades</h2><a href="/novedades">Ver todas las novedades →</a></div><div class="grid grid-destacados">{% for item in destacados %}<article class="book"><span class="nuevo">NUEVO</span><a href="/libro/{{ item.id }}"><div class="cover-wrap">{% if item.thumbnailLink %}<img class="cover" loading="lazy" src="{{ item.thumbnailLink }}" alt="Portada de {{ item.name }}">{% else %}<span class="missing">📖</span>{% endif %}</div><div class="book-title">{{ item.name }}</div><div class="tag">{{ item.categoria }}</div></a>{% if item.precio is not none %}<div class="price">{{ item.precio_texto }}</div><form method="post" action="/carrito/agregar/libro:{{ item.id }}"><input type="hidden" name="csrf" value="{{ obtener_csrf_general(\'csrf_carrito\') }}"><button type="submit" name="comprar_ahora" value="1" style="margin-bottom:6px;background:#b56c93;color:white;border:1px solid #e6c36a">Comprar ahora</button><button>🛒 Agregar al carrito</button></form>{% else %}<div class="pending">Próximamente</div>{% endif %}{% if admin_activo %}<form class="admin-price" method="post" action="/admin/precio-libro/{{ item.id }}"><input type="hidden" name="csrf_precios" value="{{ session.get(\'csrf_precios\', \'\') }}"><input type="hidden" name="nombre" value="{{ item.name }}"><input type="number" name="precio" min="0" step="0.01" placeholder="Precio" required><button>Guardar precio</button></form>{% endif %}</article>{% endfor %}</div>{% endif %}<div class="section-head"><h2>📚 {% if q or categoria != "Todas" %}Resultados: {{ categoria }}{% else %}Nuestro catálogo{% endif %}</h2><span class="subtle">{{ total_items }} elementos · Página {{ page }} de {{ total_pages }}</span></div>\n{% if libros %}<div class="grid">{% for item in libros %}<article class="book"><a href="/libro/{{ item.id }}"><div class="cover-wrap">{% if item.thumbnailLink %}<img class="cover" loading="lazy" src="{{ item.thumbnailLink }}" alt="Portada de {{ item.name }}">{% else %}<span class="missing">📖</span>{% endif %}</div><div class="book-title">{{ item.name }}</div><div class="tag">{{ item.categoria }}</div></a>{% if item.precio is not none %}<div class="price">{{ item.precio_texto }}</div><form method="post" action="/carrito/agregar/libro:{{ item.id }}"><input type="hidden" name="csrf" value="{{ obtener_csrf_general(\'csrf_carrito\') }}"><button type="submit" name="comprar_ahora" value="1" style="margin-bottom:6px;background:#b56c93;color:white;border:1px solid #e6c36a">Comprar ahora</button><button>🛒 Agregar al carrito</button></form>{% else %}<div class="pending">Próximamente</div>{% endif %}{% if admin_activo %}<form class="admin-price" method="post" action="/admin/precio-libro/{{ item.id }}"><input type="hidden" name="csrf_precios" value="{{ session.get(\'csrf_precios\', \'\') }}"><input type="hidden" name="nombre" value="{{ item.name }}"><input type="number" name="precio" min="0" step="0.01" placeholder="Precio" required><button>Guardar precio</button></form>{% endif %}</article>{% endfor %}</div>{% elif not carpetas %}<p class="notice">No hay carpetas ni libros para mostrar en esta página.</p>{% endif %}\n<div class="pagination">{% if page > 1 %}<a href="/?folder={{ folder_id }}&q={{ q|urlencode }}&categoria={{ categoria|urlencode }}&page={{ page-1 }}">← Anterior</a>{% endif %}<span>Página {{ page }} de {{ total_pages }}</span>{% if page < total_pages %}<a href="/?folder={{ folder_id }}&q={{ q|urlencode }}&categoria={{ categoria|urlencode }}&page={{ page+1 }}">Siguiente →</a>{% endif %}</div>\n</main><a href="/club" aria-label="Club de Recompensas" style="position:fixed;bottom:20px;right:20px;z-index:20;background:#a45c82;color:white;border:2px solid #e6c36a;border-radius:50%;padding:14px;font-size:26px;text-decoration:none">🎁</a><footer>© Tinta y Alma · Biblioteca digital</footer></body></html>\n'

def cargar_datos_libros():
    return load_document("datos_libros", {})


def guardar_datos_libros(datos):
    save_document("datos_libros", datos)


def titulo_y_autor(nombre):
    limpio = re.sub(r"\.pdf$", "", nombre, flags=re.I).replace("_", " ").strip()
    partes = re.split(r"\s+[-–—]\s+", limpio, maxsplit=1)
    return partes[0].strip(), partes[1].strip() if len(partes) == 2 else ""


def cargar_precios_libros():
    return load_document("precios_libros", {})


def guardar_precios_libros(datos):
    save_document("precios_libros", datos)


def nombre_libro_drive(file_id):
    service = get_drive()
    if not pertenece_catalogo(service, file_id, FOLDER_ID):
        raise ValueError('Libro fuera del catalogo')
    archivo = service.files().get(fileId=file_id, fields="id,name,mimeType").execute()
    if archivo.get("mimeType") != "application/pdf":
        raise ValueError("El archivo no es un PDF")
    return archivo["name"]

def get_drive():
    token_json = os.environ.get("TINTA_ALMA_GOOGLE_TOKEN_JSON")
    if token_json:
        creds = Credentials.from_authorized_user_info(json.loads(token_json), SCOPES)
    else:
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    return build("drive", "v3", credentials=creds)

# Clasificación orientativa por palabras del título (sin modificar Google Drive).
CATEGORIAS = [
    "Todas", "Romance", "Misterio y suspenso", "Novelas y literatura",
    "Autoayuda y desarrollo personal", "Psicología", "Historia",
    "Ciencia ficción y fantasía", "Infantil y juvenil",
    "Negocios y emprendimientos", "Otros libros"
]
PALABRAS_CATEGORIA = {
    "Romance": ["amor", "enamorad", "romance", "beso", "corazon", "pasión", "pasion", "novia", "duque", "boda"],
    "Misterio y suspenso": ["misterio", "asesin", "crimen", "detective", "suspenso", "thriller", "secreto", "homicidio", "policial"],
    "Autoayuda y desarrollo personal": ["autoayuda", "habitos", "ansiedad", "autoestima", "felicidad", "motivacion", "superacion", "crecimiento personal", "karma"],
    "Psicología": ["psicologia", "psicoanalisis", "mente", "trauma", "terapia", "emociones", "depresion"],
    "Historia": ["historia", "historico", "guerra mundial", "revolucion", "imperio", "civilizacion", "biografia"],
    "Ciencia ficción y fantasía": ["fantasia", "magia", "dragon", "hechizo", "narnia", "galaxia", "espacial", "ciencia ficcion", "distopia"],
    "Infantil y juvenil": ["infantil", "cuentos para niños", "adolescentes", "juvenil", "princesa", "hada"],
    "Negocios y emprendimientos": ["negocios", "emprend", "marketing", "ventas", "finanzas", "inversion", "liderazgo", "empresa", "dinero"],
    "Novelas y literatura": ["novela", "poesia", "poemas", "cuentos", "literatura", "relatos", "cronicas"],
}

def normalizar_titulo(texto):
    texto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in texto if not unicodedata.combining(c))

def clasificar_libro(titulo):
    titulo = normalizar_titulo(titulo.rsplit(".", 1)[0])
    for categoria, palabras in PALABRAS_CATEGORIA.items():
        for palabra in palabras:
            palabra = normalizar_titulo(palabra)
            if re.search(r"(?<![a-z])" + re.escape(palabra) + r"[a-z]*(?![a-z])", titulo):
                return categoria
    return "Otros libros"

@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    categoria = request.args.get("categoria", "Todas")
    if categoria not in CATEGORIAS:
        categoria = "Todas"
    folder_id = request.args.get("folder", FOLDER_ID)
    page = request.args.get("page", 1, type=int)
    page = max(page, 1)
    per_page = 25
    items = []
    error = None
    parent_id = None
    total_items = 0
    total_pages = 1
    precios = cargar_precios_libros()
    metadatos = cargar_datos_libros()

    try:
        service = get_drive()
    except Exception:
        service = None

    if service is not None and not pertenece_catalogo(service, folder_id, FOLDER_ID):
        abort(404)
    if service is None and folder_id != FOLDER_ID:
        abort(404)

    try:
        if service is None:
            raise RuntimeError('Google Drive no disponible')
        folder = service.files().get(
            fileId=folder_id,
            fields="id,name,mimeType,parents"
        ).execute()

        if folder.get("mimeType") != "application/vnd.google-apps.folder":
            raise ValueError("El elemento seleccionado no es una carpeta.")

        parents = folder.get("parents", [])
        if folder_id != FOLDER_ID and parents:
            parent_id = parents[0]

        page_token = None
        while True:
            response = service.files().list(
                q=f"'{folder_id}' in parents and trashed = false",
               fields="nextPageToken,files(id,name,mimeType,thumbnailLink)", 
                pageSize=100,
                pageToken=page_token,
                orderBy="name"
            ).execute()

            for item in response.get("files", []):
                name = item.get("name", "")
                mime = item.get("mimeType", "")

                if q and q.casefold() not in name.casefold():
                    continue

                if mime == "application/vnd.google-apps.folder":
                    items.append({"id": item["id"], "name": name, "type": "folder"})
                elif mime == "application/pdf":
                    datos = metadatos.get(item["id"], {})
                    categoria_libro = datos.get("categoria") or clasificar_libro(name)
                    if categoria != "Todas" and categoria_libro != categoria:
                        continue
                    precio = precios.get(item["id"])
                    items.append({
                        "id": item["id"],
                        "name": datos.get("titulo") or titulo_y_autor(name)[0],
                        "type": "pdf",
                        "categoria": categoria_libro,
                        "thumbnailLink": item.get("thumbnailLink"),
                        "precio": precio,
                        "precio_texto": precio_formateado(precio) if precio is not None else ""
                    })

            page_token = response.get("nextPageToken")
            if not page_token:
                break

        items.sort(key=lambda item: (item["type"] != "folder", item["name"].casefold()))
        total_items = len(items)
        total_pages = max(1, (total_items + per_page - 1) // per_page)
        page = min(page, total_pages)
        start = (page - 1) * per_page
        items = items[start:start + per_page]

    except Exception:
        items = []
        parent_id = None
        total_items = 0
        total_pages = 1
        app.logger.warning('Catalogo de Google Drive temporalmente no disponible')
        error = 'El catálogo de libros se encuentra temporalmente fuera de servicio. Podés continuar navegando por las demás secciones de nuestra tienda.'

   
    return render_template_string(
        HTML,
        items=items,
        q=q,
        categoria=categoria,
        categorias=CATEGORIAS,
        error=error,
        folder_id=folder_id,
        parent_id=parent_id,
        page=page,
        total_pages=total_pages,
        total_items=total_items,
        destacados=obtener_novedades()[0][:4] if folder_id == FOLDER_ID and page == 1 and not q and categoria == "Todas" else [],
        admin_activo=admin_requerido()
    )



@app.route("/libro/<file_id>")
def ver_libro(file_id):
    if not pertenece_catalogo(get_drive(), file_id, FOLDER_ID):
        abort(404)
    try:
        service = get_drive()
        archivo = service.files().get(
            fileId=file_id, fields="id,name,mimeType,thumbnailLink"
        ).execute()
        if archivo.get("mimeType") != "application/pdf":
            return "Este archivo no es un PDF.", 404

        titulo_archivo = archivo["name"]
        datos = cargar_datos_libros().get(file_id, {})
        titulo_base, autor_base = titulo_y_autor(titulo_archivo)
        titulo = datos.get("titulo") or titulo_base
        autor = datos.get("autor") or autor_base or "Autor no especificado"
        precio = cargar_precios_libros().get(file_id)
        categoria = datos.get("categoria") or clasificar_libro(titulo_archivo)
        portada = archivo.get("thumbnailLink", "")
        resena = "Todavía no hay una descripción disponible para este libro."
        if datos.get("descripcion"):
            resena = datos["descripcion"]
        else:
          try:
            contenido = service.files().get_media(fileId=file_id).execute()
            lector = PdfReader(io.BytesIO(contenido))
            texto = " ".join(" ".join((pagina.extract_text() or "").split()) for pagina in lector.pages[:12]).strip()
            if texto:
                # Vista previa textual, no una reseña editorial inventada.
                resena = texto[:850] + ("…" if len(texto) > 850 else "")
            else:
                resena = "Este PDF no tiene texto extraíble para generar una vista previa."
          except Exception:
              resena = "La vista previa del contenido no está disponible por el momento."

        return render_template_string('<!doctype html>\n<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n<title>{{ titulo }} | Tinta y Alma</title><style>\n:root{--bg:#0d0b10;--panel:#1c1620;--rose:#e9b2c7;--muted:#c7b8c5;--accent:#a35c81}\n*{box-sizing:border-box}body{margin:0;background:var(--bg);color:#f9f4f7;font:16px/1.6 Arial,Helvetica,sans-serif}\na{color:var(--rose);text-decoration:none}.shell{max-width:1080px;margin:auto;padding:22px}\nheader{background:#151019;border-bottom:1px solid #3b2939}.brand{font:28px Georgia,serif;font-weight:bold}\n.back{display:inline-block;margin:22px 0}.detail{display:grid;grid-template-columns:minmax(210px,320px) 1fr;gap:36px;align-items:start}\n.coverbox{background:#302531;border:1px solid #65445d;border-radius:20px;padding:20px;min-height:360px;display:grid;place-items:center}\n.coverbox img{max-width:100%;max-height:420px;object-fit:contain;border-radius:8px}.placeholder{font-size:70px}\n.info{background:var(--panel);border:1px solid #473044;border-radius:20px;padding:30px;min-width:0}\nh1{font:clamp(28px,4vw,42px) Georgia,serif;color:var(--rose);line-height:1.2;margin:10px 0 18px;overflow-wrap:anywhere}\n.label{color:var(--muted);font-size:14px}.tag{display:inline-block;background:#3c283a;color:#f3c7da;padding:7px 12px;border-radius:22px;font-size:13px}\n.price{font-size:27px;color:#f3b9d2;font-weight:bold;margin:20px 0}.btn{background:var(--accent);color:#fff;border:0;border-radius:13px;padding:14px 22px;font-size:16px;font-weight:bold;cursor:pointer}\n.description{margin-top:26px;border-top:1px solid #543b50;padding-top:18px;overflow-wrap:anywhere;white-space:pre-wrap}\n@media(max-width:680px){.detail{grid-template-columns:1fr;gap:18px}.info{padding:22px}.coverbox{min-height:280px}}\n</style></head><body>\n<header><div class="shell"><a class="brand" href="/">Tinta y Alma</a></div></header>\n<main class="shell"><a class="back" href="/">← Volver al catálogo</a>\n<section class="detail"><div class="coverbox">{% if portada %}<img src="{{ portada }}" alt="Portada de {{ titulo }}">{% else %}<span class="placeholder">📚</span>{% endif %}</div>\n<div class="info"><span class="tag">{{ categoria }}</span><h1>{{ titulo }}</h1>\n<p><span class="label">Autor:</span> {{ autor }}</p>\n{% if precio is not none %}<p class="price">{{ precio_texto }}</p>\n<form method="post" action="{{ url_for(\'packs_agregar_carrito\', producto_id=\'libro:\' + file_id) }}"><input type="hidden" name="csrf" value="{{ obtener_csrf_general(\'csrf_carrito\') }}"><button type="submit" name="comprar_ahora" value="1" style="margin-bottom:6px;background:#b56c93;color:white;border:1px solid #e6c36a">Comprar ahora</button><button class="btn" type="submit">🛒 Agregar al carrito</button></form>\n{% else %}<p class="label">Próximamente</p>{% endif %}\n<div class="description"><h2>📖 Descripción / vista previa</h2><p>{{ resena }}</p></div>\n{% if admin_activo %}<p><a class="btn" href="{{ url_for(\'editar_datos_libro\', file_id=file_id) }}">✏️ Editar datos del libro</a></p>{% endif %}\n</div></section></main></body></html>', titulo=titulo, autor=autor, categoria=categoria,
            portada=portada, precio=precio,
            precio_texto=precio_formateado(precio) if precio is not None else "",
            resena=resena, file_id=file_id, admin_activo=admin_requerido())
    except Exception as exc:
        return "No se pudo abrir la ficha del libro: {}.".format(exc), 500


@app.route("/admin/libro/<file_id>", methods=["GET", "POST"])
def editar_datos_libro(file_id):
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    if request.method == "POST":
        exigir_csrf_general("csrf_admin_general")
    if not pertenece_catalogo(get_drive(), file_id, FOLDER_ID):
        abort(404)
    try:
        archivo = get_drive().files().get(fileId=file_id, fields="id,name,mimeType").execute()
        if archivo.get("mimeType") != "application/pdf":
            return "No es un PDF.", 404
    except Exception:
        return "No se pudo consultar el libro en Drive.", 404
    todos = cargar_datos_libros()
    datos = todos.get(file_id, {})
    titulo_base, autor_base = titulo_y_autor(archivo["name"])
    if request.method == "POST":
        categoria = request.form.get("categoria", "")
        if categoria and categoria not in CATEGORIAS[1:]:
            flash("Categoría no válida.")
            return redirect(url_for("editar_datos_libro", file_id=file_id))
        nuevos = {
            "titulo": request.form.get("titulo", "").strip()[:200],
            "autor": request.form.get("autor", "").strip()[:200],
            "categoria": categoria,
            "descripcion": request.form.get("descripcion", "").strip()[:5000],
        }
        if any(nuevos.values()):
            todos[file_id] = nuevos
        else:
            todos.pop(file_id, None)
        guardar_datos_libros(todos)
        flash("Datos del libro guardados.")
        return redirect(url_for("ver_libro", file_id=file_id))
    return render_template_string("""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Editar libro | Tinta y Alma</title>
<style>body{background:#0d0b10;color:#f9f4f7;font:16px Arial,sans-serif;max-width:720px;margin:35px auto;padding:20px}
h1{color:#e9b2c7;font-family:Georgia,serif}label{display:block;margin-top:18px}input,select,textarea{display:block;width:100%;box-sizing:border-box;padding:12px;margin-top:6px;background:#fff;color:#222;border:0;border-radius:9px;font:inherit}
button{background:#a35c81;color:#fff;padding:13px 22px;border:0;border-radius:10px;margin-top:20px;cursor:pointer}a{color:#e9b2c7}p{line-height:1.6}</style></head><body>
<h1>✏️ Editar ficha del libro</h1><p>Archivo en Drive: {{ nombre_original }}</p>
<p>Los cambios se guardan solo en Tinta y Alma. No modifican el PDF de Google Drive.</p>
<form method="post"><input type="hidden" name="csrf" value="{{ obtener_csrf_general('csrf_admin_general') }}"><label>Título<input name="titulo" maxlength="200" value="{{ datos.get('titulo') or titulo_base }}"></label>
<label>Autor<input name="autor" maxlength="200" value="{{ datos.get('autor') or autor_base }}"></label>
<label>Categoría<select name="categoria"><option value="">Automática</option>{% for cat in categorias %}<option value="{{ cat }}" {% if datos.get('categoria') == cat %}selected{% endif %}>{{ cat }}</option>{% endfor %}</select></label>
<label>Descripción<textarea name="descripcion" rows="9" maxlength="5000" placeholder="Escribí una descripción del libro...">{{ datos.get('descripcion', '') }}</textarea></label>
<button type="submit">💾 Guardar cambios</button></form>
<p><a href="{{ url_for('ver_libro', file_id=file_id) }}">← Volver a la ficha</a></p></body></html>""",
        nombre_original=archivo["name"], datos=datos, titulo_base=titulo_base,
        autor_base=autor_base, categorias=CATEGORIAS[1:], file_id=file_id)


# ===================== TIENDA DE PACKS =====================
PACKS_FILE = os.path.join(BASE_DIR, "packs.json")
UPLOAD_DIR = os.path.join(BASE_DIR, "static", "packs")
os.makedirs(UPLOAD_DIR, exist_ok=True)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # 8 MB por archivo
WHATSAPP_NUMBER = os.environ.get("TINTA_ALMA_WHATSAPP", "")  # WhatsApp de Tinta y Alma: formato internacional, solo dígitos.
ADMIN_PASSWORD = os.environ["TINTA_ALMA_ADMIN_PASSWORD"]
UALA_ALIAS = os.environ.get("TINTA_ALMA_UALA_ALIAS", "")
MEDIOS_PAGO = {"uala": "Ualá (transferencia)", "transferencia": "Transferencia bancaria", "efectivo": "Efectivo"}

def cargar_packs():
    return load_document("packs", [])


def guardar_packs(packs):
    save_document("packs", packs)


def precio_formateado(valor):
    try:
        return "$" + format(float(valor), ",.2f").replace(",", "X").replace(".", ",").replace("X", ".")
    except (ValueError, TypeError):
        return "$0,00"

@app.route("/packs")
def packs_tienda():
    packs = cargar_packs()
    carrito = session.get("carrito_packs", {})
    cantidad = sum(int(v) for v in carrito.values())
    return render_template_string('<!doctype html>\n<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">\n<title>Packs - Tinta y Alma</title><style>\nbody{background:#000;color:#fff;font-family:Georgia,serif;max-width:1100px;margin:auto;padding:25px}\nh1{color:#d9a0b5;text-align:center}a{color:#f0b8ce}.nav{text-align:center;margin:20px}\n.grid{display:flex;flex-wrap:wrap;gap:18px;justify-content:center}\n.card{width:220px;background:#171014;border:1px solid #70354b;border-radius:14px;padding:15px;text-align:center}\n.card img{width:100%;height:210px;object-fit:contain;background:#241820;border-radius:8px}\nbutton{background:#986d82;color:white;border:0;border-radius:20px;padding:10px 16px;cursor:pointer}\n.price{color:#f0b8ce;font-size:1.2em}.desc{white-space:pre-wrap;overflow-wrap:anywhere}\n.notice{background:#321b26;padding:12px;border-radius:10px;margin:12px 0}\n</style></head><body>\n<h1>🎁 Packs de Tinta y Alma</h1><div class="nav"><a href="/">📚 Volver a libros</a> · <a href="/carrito">🛒 Carrito ({{ cantidad }})</a> · <a href="/admin">Administrar packs</a></div>\n{% with mensajes=get_flashed_messages() %}{% for mensaje in mensajes %}<div class="notice">{{ mensaje }}</div>{% endfor %}{% endwith %}\n{% if packs %}<div class="grid">{% for pack in packs %}\n<div class="card">\n{% if pack.foto %}<img src="{{ url_for(\'static\', filename=\'packs/\' + pack.foto) }}" alt="{{ pack.nombre }}">{% else %}<div style="height:210px;display:grid;place-items:center;font-size:60px">🎁</div>{% endif %}\n<h2>{{ pack.nombre }}</h2><div class="desc">{{ pack.descripcion }}</div><p class="price">{{ pack.precio_texto }}</p>\n<form method="post" action="/carrito/agregar/pack:{{ pack.id }}"><input type="hidden" name="csrf" value="{{ obtener_csrf_general(\'csrf_carrito\') }}"><button type="submit" name="comprar_ahora" value="1" style="margin-bottom:6px;background:#b56c93;color:white;border:1px solid #e6c36a">Comprar ahora</button><button type="submit">Agregar al carrito</button></form>\n</div>{% endfor %}</div>\n{% else %}<div class="notice">Todavía no hay packs publicados. Entrá en “Administrar packs” para agregar el primero. 💗</div>{% endif %}\n</body></html>', packs=[{**p, "precio_texto": precio_formateado(p.get("precio"))} for p in packs], cantidad=cantidad)

@app.route("/admin/login", methods=["GET", "POST"])
def packs_login():
    import seguridad_admin as seguridad
    from flask import make_response

    session.setdefault(
        "csrf_admin_login",
        secrets.token_hex(32)
    )

    error = ""
    segundos = 0
    estado = 200

    if request.method in ("GET", "HEAD"):
        try:
            segundos = seguridad.estado_bloqueo(
                request.remote_addr
            )

            if segundos:
                estado = 429
                error = (
                    "Acceso temporalmente bloqueado "
                    "por intentos fallidos."
                )

        except Exception:
            app.logger.error(
                "Fallo de consulta del bloqueo administrativo"
            )

            segundos = 0
            estado = 503
            error = (
                "Acceso temporalmente no disponible. "
                "Intentá nuevamente más tarde."
            )

    if request.method == "POST":

        if not seguridad.validar_csrf(
            request.form.get("csrf", ""),
            session.get("csrf_admin_login", "")
        ):
            error = "Solicitud inválida. Volvé a intentarlo."
            estado = 400

        else:
            try:
                resultado = seguridad.autenticar(
                    request.remote_addr,
                    request.form.get("password", ""),
                    ADMIN_PASSWORD
                )

            except Exception:
                app.logger.error(
                    "Fallo del control de acceso administrativo"
                )

                resultado = None
                error = (
                    "Acceso temporalmente no disponible. "
                    "Intentá nuevamente más tarde."
                )
                estado = 503

            if resultado is not None:

                if resultado["autorizado"]:

                    try:

                        anterior_sid = session.get(
                            "admin_sid"
                        )

                        if sesiones_seguras.identificador_valido(
                            anterior_sid
                        ):

                            import seguridad_propuestas_admin as coordinacion

                            coordinacion.revocar_sesion_y_propuesta(
                                anterior_sid,
                                session.get("csrf_precios")
                            )

                        nuevo_sid = sesiones_seguras.crear()

                    except Exception:

                        app.logger.error(
                            "Fallo creando sesion administrativa"
                        )

                        abort(503)

                    session["admin_sid"] = nuevo_sid

                    session["packs_admin"] = True
                    session["csrf_admin_general"] = secrets.token_hex(32)

                    session["csrf_admin_login"] = secrets.token_hex(32)
                    session["csrf_admin_pedido"] = secrets.token_hex(32)
                    session["csrf_admin_cupon"] = secrets.token_hex(32)
                    session["csrf_novedades"] = secrets.token_hex(32)
                    session["csrf_precios"] = secrets.token_hex(32)
                    session["csrf_medios_pago"] = secrets.token_hex(32)
                    session["csrf_ofertas"] = secrets.token_hex(32)
                    session["csrf_club"] = secrets.token_hex(32)
                    session["csrf_com_admin"] = secrets.token_hex(32)
                    session["csrf_tpl"] = secrets.token_hex(32)
                    session["csrf_alertas"] = secrets.token_hex(32)

                    respuesta = redirect(
                        url_for("panel_admin")
                    )

                    respuesta.headers["Cache-Control"] = (
                        "no-store"
                    )

                    respuesta.headers["Referrer-Policy"] = "no-referrer"
                    return respuesta

                if resultado["bloqueado"]:
                    segundos = resultado["segundos"]
                    estado = 429
                    error = (
                        "Acceso temporalmente bloqueado "
                        "por intentos fallidos."
                    )

                else:
                    restantes = resultado["restantes"]

                    error = (
                        "La contraseña no es correcta. "
                        f"Intentos restantes: {restantes}."
                    )

                    estado = 401

    respuesta = make_response(
        render_template_string(
            '\n<!DOCTYPE html>\n<html lang="es-AR">\n<head>\n<meta charset="utf-8">\n<meta name="viewport"\n      content="width=device-width, initial-scale=1">\n\n<title>Acceso administrativo | Tinta y Alma</title>\n\n<style>\n* {\n    box-sizing: border-box;\n}\n\nbody {\n    margin: 0;\n    min-height: 100vh;\n    display: grid;\n    place-items: center;\n    padding: 20px;\n    background: #fff0f5;\n    color: #482c3b;\n    font-family: Arial, sans-serif;\n}\n\n.tarjeta {\n    width: 100%;\n    max-width: 460px;\n    background: white;\n    border: 2px solid #d4af37;\n    border-radius: 26px;\n    padding: 32px;\n    box-shadow: 0 12px 40px #96305f18;\n}\n\n.marca {\n    text-align: center;\n    color: #92691e;\n    font-weight: bold;\n    letter-spacing: 3px;\n}\n\n.icono {\n    font-size: 44px;\n    text-align: center;\n    margin-top: 22px;\n}\n\nh1 {\n    color: #96305f;\n    font-size: 28px;\n    text-align: center;\n    margin: 14px 0;\n}\n\n.subtitulo {\n    text-align: center;\n    color: #765766;\n    line-height: 1.5;\n    margin-bottom: 28px;\n}\n\nlabel {\n    display: block;\n    font-weight: bold;\n    margin-bottom: 8px;\n}\n\ninput[type=password],\ninput[type=text] {\n    width: 100%;\n    min-height: 50px;\n    border: 1px solid #cda7b8;\n    border-radius: 12px;\n    padding: 14px;\n    font-size: 16px;\n    color: #482c3b;\n}\n\n.mostrar {\n    display: flex;\n    align-items: center;\n    gap: 8px;\n    margin-top: 12px;\n    font-size: 14px;\n    font-weight: normal;\n    cursor: pointer;\n}\n\n[hidden] {\n    display: none !important;\n}\n\nbutton {\n    width: 100%;\n    min-height: 50px;\n    margin-top: 22px;\n    padding: 14px;\n    background: #96305f;\n    color: white;\n    border: 2px solid #d4af37;\n    border-radius: 14px;\n    font-size: 17px;\n    font-weight: bold;\n    cursor: pointer;\n}\n\nbutton:hover {\n    background: #78234a;\n}\n\n.error {\n    background: #fff0f0;\n    color: #912020;\n    border: 1px solid #d98a8a;\n    padding: 14px;\n    border-radius: 12px;\n    margin-bottom: 20px;\n    line-height: 1.5;\n}\n\n.volver {\n    display: block;\n    text-align: center;\n    margin-top: 24px;\n    padding: 12px;\n    color: #96305f;\n    text-decoration: none;\n    border: 1px solid #dca6be;\n    border-radius: 12px;\n}\n\n.seguridad {\n    text-align: center;\n    font-size: 13px;\n    color: #765766;\n    margin-top: 24px;\n}\n\ninput:focus-visible,\nbutton:focus-visible,\na:focus-visible {\n    outline: 3px solid #92691e;\n    outline-offset: 3px;\n}\n\n@media (max-width: 480px) {\n    body {\n        padding: 12px;\n    }\n\n    .tarjeta {\n        padding: 22px;\n    }\n\n    h1 {\n        font-size: 24px;\n    }\n}\n</style>\n</head>\n\n<body>\n\n<main class="tarjeta">\n\n    <div class="marca">TINTA Y ALMA</div>\n\n    <div class="icono" aria-hidden="true">\n        &#128274;\n    </div>\n\n    <h1>Acceso administrativo</h1>\n\n    <p class="subtitulo">\n        Panel de administración de Tinta y Alma\n    </p>\n\n    {% if error %}\n    <div class="error" role="alert">\n        {{ error }}\n\n        {% if segundos %}\n        <p>\n            Tiempo restante al recibir esta página:\n            <strong id="tiempo"\n                    data-segundos="{{ segundos }}">\n                {{ segundos }} segundos\n            </strong>\n        </p>\n        {% endif %}\n    </div>\n    {% endif %}\n\n    <form method="post">\n\n        <input type="hidden"\n               name="csrf"\n               value="{{ csrf }}">\n\n        <label for="password">\n            Contraseña de administración\n        </label>\n\n        <input type="password"\n               id="password"\n               name="password"\n               autocomplete="current-password"\n               required>\n\n        <label class="mostrar" id="opcion-mostrar" hidden>\n            <input type="checkbox" id="mostrar">\n            Mostrar contraseña\n        </label>\n\n        <button type="submit">\n            Ingresar\n        </button>\n\n    </form>\n\n    <a class="volver" href="/">\n        Volver a la tienda\n    </a>\n\n    <p class="seguridad">\n        Acceso exclusivo para administración.\n    </p>\n\n</main>\n\n<script>\nconst campo = document.getElementById("password");\nconst mostrar = document.getElementById("mostrar");\n\nmostrar.addEventListener("change", function () {\n    campo.type = mostrar.checked ? "text" : "password";\n});\n\ndocument.getElementById("opcion-mostrar").hidden = false;\n\nconst tiempo = document.getElementById("tiempo");\n\nif (tiempo) {\n    const fin = Date.now() +\n        Number(tiempo.dataset.segundos) * 1000;\n\n    function actualizar() {\n        const segundos = Math.max(\n            0, Math.ceil((fin - Date.now()) / 1000)\n        );\n\n        const minutos = Math.floor(segundos / 60);\n        const resto = segundos % 60;\n\n        tiempo.textContent =\n            minutos + " min " + resto + " s";\n    }\n\n    actualizar();\n    setInterval(actualizar, 1000);\n}\n</script>\n\n</body>\n</html>\n',
            csrf=session["csrf_admin_login"],
            error=error,
            segundos=segundos
        ),
        estado
    )

    respuesta.headers["Cache-Control"] = "no-store"
    respuesta.headers["Referrer-Policy"] = "no-referrer"

    if segundos:
        respuesta.headers["Retry-After"] = str(segundos)

    return respuesta




def destino_interno_seguro(alternativa):
    referencia = request.referrer or ""

    if not referencia or len(referencia) > 4096:
        return alternativa

    if any(ord(c) < 32 or ord(c) == 127
           for c in referencia):
        return alternativa

    try:
        destino = urlsplit(referencia)
        origen = urlsplit(request.host_url)

        if destino.scheme or destino.netloc:
            if destino.scheme not in ("http", "https"):
                return alternativa

            if destino.netloc.lower() != origen.netloc.lower():
                return alternativa

            if destino.username or destino.password:
                return alternativa

        camino = destino.path or "/"
        decodificado = unquote(camino)

        if not camino.startswith("/"):
            return alternativa

        if camino.startswith("//"):
            return alternativa

        if decodificado.startswith("//"):
            return alternativa

        if chr(92) in decodificado:
            return alternativa

        if any(ord(c) < 32 or ord(c) == 127
               for c in decodificado):
            return alternativa

        # Solo permitimos paginas publicas de la tienda.
        if camino not in (
            "/", "/packs", "/carrito",
            "/novedades", "/ofertas"
        ) and not camino.startswith("/libro/"):
            return alternativa

        resultado = camino

        if destino.query:
            resultado += "?" + destino.query

        return resultado

    except (ValueError, UnicodeError):
        return alternativa


def obtener_csrf_general(clave):
    if clave not in (
        "csrf_admin_general",
        "csrf_carrito"
    ):
        raise ValueError("Token desconocido")

    token = session.get(clave)

    if (
        not isinstance(token, str)
        or len(token) != 64
        or any(
            c not in "0123456789abcdef"
            for c in token
        )
    ):
        token = secrets.token_hex(32)
        session[clave] = token

    return token


def exigir_csrf_general(clave):
    if not seguridad.validar_csrf(
        request.form.get("csrf", ""),
        session.get(clave, "")
    ):
        abort(400)


@app.context_processor
def contexto_csrf_general():
    return {
        "obtener_csrf_general":
            obtener_csrf_general
    }


def limpiar_sesion_administrativa():

    claves = (
        "packs_admin",
        "admin_sid",
        "csrf_admin_general",
        "csrf_admin_login",
        "csrf_admin_pedido",
        "csrf_admin_cupon",
        "csrf_novedades",
        "csrf_precios",
        "csrf_medios_pago",
        "csrf_ofertas",
        "csrf_club",
        "csrf_com_admin",
        "csrf_tpl",
        "csrf_alertas"
    )

    for clave in claves:

        session.pop(clave, None)


def admin_requerido():

    if session.get("packs_admin") is not True:

        return False

    token = session.get("admin_sid")

    if not sesiones_seguras.identificador_valido(token):

        limpiar_sesion_administrativa()

        return False

    try:

        autorizada = sesiones_seguras.activa(token)

    except Exception:

        app.logger.error(
            "Fallo verificando sesion administrativa"
        )

        abort(503)

    if not autorizada:

        limpiar_sesion_administrativa()

        return False

    return True

@app.route("/admin/logout", methods=["POST"])
def packs_logout():

    import seguridad_propuestas_admin as coordinacion

    if not admin_requerido():

        return redirect(
            url_for("packs_tienda")
        )

    exigir_csrf_general(
        "csrf_admin_general"
    )

    token = session.get("admin_sid")

    token_anterior = session.get(
        "csrf_precios"
    )

    try:

        coordinacion.revocar_sesion_y_propuesta(
            token,
            token_anterior
        )

    except Exception:

        app.logger.error(
            "Fallo revocando sesion administrativa"
        )

        abort(503)

    limpiar_sesion_administrativa()

    respuesta = redirect(
        url_for("packs_tienda"),
        code=303
    )

    respuesta.headers["Cache-Control"] = "no-store"

    respuesta.headers["Referrer-Policy"] = "no-referrer"

    return respuesta


@app.route("/admin", methods=["GET", "POST"])
def packs_admin():
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    if request.method == "POST":
        exigir_csrf_general("csrf_admin_general")
    packs = cargar_packs()
    return render_template_string("""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Administrar Packs</title>
<style>body{background:#000;color:#fff;font-family:Georgia,serif;max-width:900px;margin:auto;padding:25px}h1,h2{color:#d9a0b5}a{color:#f0b8ce}input,textarea{display:block;width:100%;max-width:600px;padding:10px;margin:8px 0;box-sizing:border-box}button{background:#986d82;color:white;border:0;border-radius:15px;padding:10px 15px;cursor:pointer}.fila{border:1px solid #70354b;padding:15px;margin:12px 0;border-radius:10px}.fila img{max-width:80px;max-height:90px;vertical-align:middle}.aviso{background:#321b26;padding:12px;border-radius:10px}</style></head><body>
<h1>Administrar Packs</h1><div style="display:flex;align-items:center;flex-wrap:wrap;gap:12px;margin:15px 0"><a href="/packs">Ver tienda</a> · <a href="/">Configurar precios de libros</a> · <a href="/admin/pedidos">📦 Administrar pedidos</a><form method="post" action="{{ url_for('packs_logout') }}" style="display:inline-block;margin:0"><input type="hidden" name="csrf" value="{{ session.get('csrf_admin_general', '') }}"><button type="submit">Cerrar sesión</button></form></div>
{% with mensajes=get_flashed_messages() %}{% for mensaje in mensajes %}<p class="aviso">{{ mensaje }}</p>{% endfor %}{% endwith %}
<p><a href="/admin/packs/importar-drive" style="display:inline-block;background:#a45c82;color:white;padding:12px 16px;border-radius:10px;text-decoration:none">☁️ Importar packs desde Google Drive</a></p>
 <h2>Agregar un pack</h2><form method="post" action="/admin/guardar" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{{ obtener_csrf_general('csrf_admin_general') }}">
<label>Nombre del pack</label><input name="nombre" required maxlength="120">
<label>Descripción</label><textarea name="descripcion" rows="4" maxlength="2000"></textarea>
<label>Precio (solo números; por ejemplo 12000)</label><input name="precio" type="number" min="0" step="0.01" required>
<label>Foto (opcional; JPG, PNG, WEBP o GIF, máximo 8 MB)</label><input name="foto" type="file" accept=".jpg,.jpeg,.png,.webp,.gif">
<button type="submit">Guardar pack</button></form>
<h2>Packs existentes</h2>{% if packs %}{% for p in packs %}<div class="fila">
{% if p.foto %}<img src="{{ url_for('static', filename='packs/' + p.foto) }}" alt="">{% endif %}<strong>{{ p.nombre }}</strong> — {{ p.precio_texto }}<p>{{ p.descripcion }}</p>
<a href="/admin/editar/{{ p.id }}">Modificar</a>
<form method="post" action="/admin/eliminar/{{ p.id }}" style="display:inline" onsubmit="return confirm('¿Eliminar este pack?');"><input type="hidden" name="csrf" value="{{ obtener_csrf_general('csrf_admin_general') }}"><button type="submit">Eliminar</button></form></div>{% endfor %}{% else %}<p>Todavía no hay packs.</p>{% endif %}
</body></html>""", packs=[{**p, "precio_texto": precio_formateado(p.get("precio"))} for p in packs])

@app.route("/admin/guardar", methods=["POST"])
def packs_guardar():
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    if request.method == "POST":
        exigir_csrf_general("csrf_admin_general")
    nombre = request.form.get("nombre", "").strip()
    descripcion = request.form.get("descripcion", "").strip()
    try:
        precio = float(request.form.get("precio", ""))
        if precio < 0:
            raise ValueError
    except ValueError:
        flash("Ingresá un precio válido.")
        return redirect(url_for("packs_admin"))
    if not nombre:
        flash("El nombre es obligatorio.")
        return redirect(url_for("packs_admin"))
    foto = guardar_foto(request.files.get("foto"))
    packs = cargar_packs()
    packs.append({"id": secrets.token_hex(8), "nombre": nombre, "descripcion": descripcion, "precio": precio, "foto": foto})
    guardar_packs(packs)
    flash("¡Pack guardado! 💗")
    return redirect(url_for("packs_admin"))

def guardar_foto(archivo):
    if not archivo or not archivo.filename:
        return ""
    nombre_original = secure_filename(archivo.filename)
    extension = os.path.splitext(nombre_original)[1].lower()
    if extension not in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        raise ValueError("Formato de foto no permitido.")
    nombre = secrets.token_hex(8) + extension
    archivo.save(os.path.join(UPLOAD_DIR, nombre))
    return nombre

@app.route("/admin/editar/<pack_id>", methods=["GET", "POST"])
def packs_editar(pack_id):
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    if request.method == "POST":
        exigir_csrf_general("csrf_admin_general")
    packs = cargar_packs()
    pack = next((p for p in packs if p["id"] == pack_id), None)
    if not pack:
        return "Pack no encontrado.", 404
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        try:
            precio = float(request.form.get("precio", ""))
            if not nombre or precio < 0:
                raise ValueError
        except ValueError:
            flash("Revisá el nombre y el precio.")
            return redirect(url_for("packs_editar", pack_id=pack_id))
        pack["nombre"] = nombre
        pack["descripcion"] = request.form.get("descripcion", "").strip()
        pack["precio"] = precio
        try:
            foto_nueva = guardar_foto(request.files.get("foto"))
        except ValueError as exc:
            flash(str(exc))
            return redirect(url_for("packs_editar", pack_id=pack_id))
        if foto_nueva:
            foto_anterior = pack.get("foto")
            pack["foto"] = foto_nueva
            if foto_anterior:
                try:
                    os.remove(os.path.join(UPLOAD_DIR, foto_anterior))
                except OSError:
                    pass
        guardar_packs(packs)
        flash("Pack actualizado.")
        return redirect(url_for("packs_admin"))
    return render_template_string("""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Modificar pack</title>
<style>body{background:#000;color:#fff;font-family:Georgia,serif;max-width:650px;margin:auto;padding:25px}h1{color:#d9a0b5}input,textarea{display:block;width:100%;padding:10px;margin:8px 0;box-sizing:border-box}button{background:#986d82;color:white;padding:10px;border:0;border-radius:12px}</style>
<h1>Modificar pack</h1><form method="post" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{{ obtener_csrf_general('csrf_admin_general') }}"><label>Nombre</label><input name="nombre" value="{{ p.nombre }}" required><label>Descripción</label><textarea name="descripcion" rows="4">{{ p.descripcion }}</textarea><label>Precio</label><input type="number" name="precio" min="0" step="0.01" value="{{ p.precio }}" required><label>Cambiar foto (opcional)</label><input type="file" name="foto" accept=".jpg,.jpeg,.png,.webp,.gif"><button>Guardar cambios</button></form><p><a href="/admin">Volver</a></p></html>""", p=pack)

@app.route("/admin/eliminar/<pack_id>", methods=["POST"])
def packs_eliminar(pack_id):
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    if request.method == "POST":
        exigir_csrf_general("csrf_admin_general")
    packs = cargar_packs()
    pack = next((p for p in packs if p["id"] == pack_id), None)
    if pack:
        packs = [p for p in packs if p["id"] != pack_id]
        guardar_packs(packs)
        if pack.get("foto"):
            try:
                os.remove(os.path.join(UPLOAD_DIR, pack["foto"]))
            except OSError:
                pass
        flash("Pack eliminado.")
    return redirect(url_for("packs_admin"))

@app.route("/admin/precio-libro/<file_id>", methods=["POST"])
def admin_precio_libro(file_id):
    import math
    from storage import update_document

    if not admin_requerido():
        return redirect(url_for("packs_login"))

    esperado = session.get("csrf_precios", "")
    recibido = request.form.get("csrf_precios", "")

    if (
        not esperado
        or not recibido
        or not esperado.isascii()
        or not recibido.isascii()
        or not seguridad.validar_csrf(esperado, recibido)
    ):
        abort(400)

    try:
        nombre = nombre_libro_drive(file_id)
        precio = float(request.form.get("precio", ""))

        if not math.isfinite(precio):
            raise ValueError

        if precio < 0 or precio >= 1000000000:
            raise ValueError

    except Exception:
        flash("No se pudo guardar el precio. Revisá el importe.")
        return redirect(url_for("panel_precios"))

    def actualizar(precios):
        precios[file_id] = precio
        return precios

    update_document(
        "precios_libros", {}, actualizar
    )

    flash("Precio guardado para: " + nombre)
    return redirect(url_for("panel_precios"))

@app.route("/carrito")
def packs_carrito():
    carrito = session.get("carrito", {})
    productos, total = obtener_productos_carrito(carrito)
    codigos = session.get('cupones_carrito', [])
    error_cupon = ''
    descuento = 0
    try:
        neto, usados = vista_cupones(productos,total,codigos)
        descuento = sum(c['descuento'] for c in usados)/100
        total = neto/100
    except ValueError as exc:
        error_cupon = str(exc)
    session.setdefault('csrf_cupon',secrets.token_hex(24))
    for p in productos:
        p['key'] = 'libro:' + p['drive_id'] if p.get('drive_id') else 'pack:' + p['pack_id']
        p['subtotal_texto'] = precio_formateado(p['subtotal'])
    return render_template_string('<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Carrito</title>\n<style>body{background:#000;color:#fff;font-family:Georgia,serif;max-width:800px;margin:auto;padding:25px}h1{color:#d9a0b5}a{color:#f0b8ce}button{background:#986d82;color:white;border:0;border-radius:12px;padding:8px 12px;cursor:pointer}.fila{border-bottom:1px solid #70354b;padding:12px 0}</style><h1>🛒 Tu carrito</h1><p><a href="/">Seguir viendo libros</a> · <a href="/packs">Seguir viendo packs</a></p>\n{% if productos %}{% for p in productos %}<div class="fila"><strong>{{ p.nombre }}</strong> × {{ p.cantidad }} — {% if p.promocion_id %}<del>{{ (p.precio_original * p.cantidad)|precio }}</del> {% endif %}{{ p.subtotal_texto }} <form method="post" action="/carrito/quitar/{{ p.key }}" style="display:inline"><input type="hidden" name="csrf" value="{{ obtener_csrf_general(\'csrf_carrito\') }}"><button>Quitar</button></form></div>{% endfor %}<form method="post" action="/carrito/cupon"><input type="hidden" name="csrf" value="{{ csrf }}"><label>Códigos de cupón (separados por espacios) <input name="codigos" value="{{ codigos }}" maxlength="500"></label><button>Aplicar / quitar</button></form><p>{{ error_cupon }}</p>{% if descuento %}<p>Descuento: {{ descuento|precio }}</p>{% endif %}<h2>Total: {{ total_texto }}</h2><p><a href="/pedido-whatsapp"><button>Finalizar compra</button></a></p>{% else %}<p>Tu carrito está vacío.</p>{% endif %}</html>', productos=productos, csrf=session['csrf_cupon'], codigos=' '.join(codigos), error_cupon=error_cupon, descuento=descuento, total_texto=precio_formateado(total))

@app.route("/carrito/agregar/<path:producto_id>", methods=["POST"])
def packs_agregar_carrito(producto_id):
    exigir_csrf_general("csrf_carrito")
    carrito = session.get("carrito", {})
    if producto_id.startswith("libro:"):
        file_id = producto_id.split(":", 1)[1]
        if file_id not in cargar_precios_libros():
            flash("Este libro todavía no tiene precio.")
            return redirect(destino_interno_seguro(url_for("index")))
    elif producto_id.startswith("pack:"):
        pack_id = producto_id.split(":", 1)[1]
        if not any(p["id"] == pack_id for p in cargar_packs()):
            return "Pack no encontrado.", 404
    else:
        # Compatibilidad con botones antiguos de packs
        pack_id = producto_id
        if not any(p["id"] == pack_id for p in cargar_packs()):
            return "Producto no encontrado.", 404
        producto_id = "pack:" + pack_id
    carrito[producto_id] = int(carrito.get(producto_id, 0)) + 1
    session["carrito"] = carrito

    if request.form.get("comprar_ahora") == "1":
        return redirect(url_for("packs_pedido_whatsapp"))

    flash("Producto agregado al carrito. 💗")
    return redirect(destino_interno_seguro(url_for("packs_carrito")))

@app.route("/carrito/quitar/<path:producto_id>", methods=["POST"])
def packs_quitar_carrito(producto_id):
    exigir_csrf_general("csrf_carrito")
    carrito = session.get("carrito", {})
    carrito.pop(producto_id, None)
    session["carrito"] = carrito
    return redirect(url_for("packs_carrito"))

def cargar_pedidos():
    return load_document("pedidos", [])


def guardar_pedido_seguro(original, modificado, accion):
    def aplicar(docs):
        lista = docs['pedidos']
        historial = docs['recompensas_v1']
        pid = original['id']
        actual = next((x for x in lista if x.get('id') == pid), None)
        if actual is None or actual != original:
            raise ValueError('El pedido cambio. Actualiza la pagina y reintenta.')
        if accion not in ('recepcion', 'renovacion'):
            import acciones_admin
            acciones_admin.validar_accion(actual, historial, accion)
        if accion in ('marcar_prueba', 'marcar_real', 'eliminar_pedido') and pid in historial.get('compras_procesadas', {}):
            raise ValueError('Pedido con historial protegido del Club.')
        if accion == 'eliminar_pedido':
            if pid in historial.get('compras_no_elegibles', {}) or actual.get('cupones') or actual.get('pago_confirmado_en') or actual.get('estado_pago') == 'Pagado' or actual.get('estado', '').casefold() in ('pagado', 'enviado', 'entregado'):
                raise ValueError('No se puede eliminar un pedido con historial protegido.')
            docs['pedidos'] = [x for x in lista if x.get('id') != pid]
        else:
            docs['pedidos'] = [modificado if x.get('id') == pid else x for x in lista]
        return docs
    return update_documents({'pedidos': [], 'recompensas_v1': club.estado_inicial()}, aplicar)




def normalizar_telefono(valor):
    return "".join(caracter for caracter in valor if caracter.isdigit())


def url_whatsapp(telefono, texto):
    from urllib.parse import quote
    return "https://wa.me/{}?text={}".format(telefono, quote(texto))



def enlace_asistencia_entrega(pedido, libro=None):
    nombre = str(pedido.get("nombre", "Cliente"))
    numero = str(pedido.get("id", ""))

    mensaje = (
        "¡Hola, Tinta y Alma!\n\n"
        "Necesito ayuda con mis libros digitales.\n\n"
        f"Cliente: {nombre}\n"
        f"Pedido: {numero}\n"
    )

    if libro is not None:
        mensaje += f"Libro: {str(libro.get('nombre', 'Libro digital')).removeprefix('Libro: ')}\n"

    mensaje += (
        "\nTengo un problema con la descarga. "
        "¿Podrían ayudarme? Muchas gracias."
    )

    return url_whatsapp(WHATSAPP_NUMBER, mensaje)


def obtener_productos_carrito(carrito):
    packs = cargar_packs()
    precios_libros = cargar_precios_libros()
    productos = []
    total = 0.0
    for pack in packs:
        clave = "pack:" + pack["id"]
        cantidad = int(carrito.get(clave, 0))
        if cantidad > 0:
            precio = float(pack.get("precio", 0))
            subtotal = precio * cantidad
            productos.append({"nombre": "Pack: " + pack["nombre"], "cantidad": cantidad,
                              "precio": precio, "subtotal": subtotal, "pack_id": pack["id"]})
            total += subtotal
    for clave, cantidad_raw in carrito.items():
        if not clave.startswith("libro:"):
            continue
        file_id = clave.split(":", 1)[1]
        cantidad = int(cantidad_raw)
        precio = precios_libros.get(file_id)
        if cantidad <= 0 or precio is None:
            continue
        try:
            nombre = nombre_libro_drive(file_id)
        except Exception:
            nombre = "Libro"
        precio = float(precio)
        subtotal = precio * cantidad
        productos.append({"nombre": "Libro: " + nombre, "cantidad": cantidad,
                          "precio": precio, "subtotal": subtotal, "drive_id": file_id})
        total += subtotal
    return aplicar(productos, load_document("promociones_v1", []))


@app.route("/pedido-whatsapp", methods=["GET", "POST"])
def packs_pedido_whatsapp():
    session.setdefault("csrf_checkout", secrets.token_hex(32))
    session.setdefault("csrf_cupon", secrets.token_hex(24))

    if request.method == "POST":
        recibido = request.form.get("csrf_checkout", "")
        esperado = session["csrf_checkout"]
        if not recibido or not recibido.isascii() or not seguridad.validar_csrf(recibido, esperado):
            abort(400)

    import medios_pago as mp
    configuracion = mp.validar(mp.cargar())
    disponibles = {k: MEDIOS_PAGO[k] for k in ("uala", "transferencia") if configuracion[k]["activo"]}
    if not disponibles:
        return render_template_string('<h1>Compras temporalmente no disponibles</h1><p>No hay medios de pago habilitados.</p><a href="/carrito">Volver al carrito</a>'), 503
    datos_compra = cliente_actual() or {}
    carrito = session.get("carrito", {})
    productos, total = obtener_productos_carrito(carrito)
    if not productos:
        flash("El carrito está vacío o los productos no tienen precio.")
        return redirect(url_for("packs_carrito"))

    base_total = total
    codigos = session.get('cupones_carrito', [])
    try:
        neto, usados = vista_cupones(productos,total,codigos)
        total = neto/100
    except ValueError as exc:
        flash(str(exc)); return redirect(url_for('packs_carrito'))
    if request.method == "POST":
        nombre_cliente = request.form.get("nombre", "").strip()
        if not nombre_cliente or len(nombre_cliente) > 120:
            flash("Por favor, escribí tu nombre.")
            return redirect(url_for("packs_pedido_whatsapp"))
        telefono = normalizar_telefono(request.form.get("whatsapp", ""))
        correo = request.form.get("email", "").strip().lower()
        if not 10 <= len(telefono) <= 15:
            flash("Ingresá un número de WhatsApp válido, con código de país (10 a 15 dígitos).")
            return redirect(url_for("packs_pedido_whatsapp"))
        if correo and (len(correo) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", correo)):
            flash("Revisá el correo electrónico o dejalo vacío.")
            return redirect(url_for("packs_pedido_whatsapp"))
        pedidos = cargar_pedidos()
        numero = secrets.token_hex(3).upper()
        medio_pago = request.form.get("medio_pago", "")
        if medio_pago not in disponibles:
            flash("Seleccioná un medio de pago válido.")
            return redirect(url_for("packs_pedido_whatsapp"))
        pedido = {
            "medio_pago": MEDIOS_PAGO[medio_pago],
            "datos_cobro": {**deepcopy(configuracion[medio_pago]), "whatsapp": configuracion["whatsapp"], "medio": medio_pago},
            "estado_pago": "Pendiente",
            "id": numero,
            "nombre": nombre_cliente,
            "whatsapp": telefono,
            "email": correo,
            "productos": productos,
            "total": total,
            "estado": "Pendiente de confirmación",
            "creado": __import__("datetime").datetime.now().strftime("%d/%m/%Y %H:%M"),
        }
        cliente = cliente_actual()
        if cliente:
            pedido["cliente_id"] = cliente["id"]
        def registrar(docs):
            if docs[mp.DOC] != configuracion:
                raise ValueError('Cambió la configuración de pagos. Volvé a finalizar la compra.')
            lista = docs['pedidos']
            historial = docs['recompensas_v1']
            if any(p.get('id')==numero for p in lista) or numero in historial.get('compras_procesadas', {}) or numero in historial.get('compras_no_elegibles', {}):
                raise ValueError('Reintentá el pedido.')
            neto, aplicados = calcular_cupones(codigos, pedido.get('cliente_id'), productos, base_total, docs['cupones_v1'], lista)
            if neto/100 != total: raise ValueError('Cambió el descuento; revisá el carrito.')
            pedido.update(cupones=aplicados, descuento_cupon=sum(c['descuento'] for c in aplicados)/100, total_antes_cupon=base_total)
            docs['pedidos'] = [pedido]+lista
            return docs
        try: update_documents({'pedidos': [], 'cupones_v1': [], 'recompensas_v1': club.estado_inicial(), mp.DOC: deepcopy(mp.DEFAULT)}, registrar)
        except ValueError as exc:
            flash(str(exc)); return redirect(url_for('packs_carrito'))
        session.pop('cupones_carrito',None)

        session["carrito"] = {}
        session["ultimo_pedido"] = numero
        session.pop("csrf_checkout", None)
        return redirect(url_for("pedido_confirmacion"))

    return render_template_string("""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Pedido - Tinta y Alma</title>
<style>body{background:#000;color:#fff;font-family:Georgia,serif;max-width:720px;margin:auto;padding:24px}h1,h2{color:#d9a0b5}a{color:#f0b8ce}.panel{background:#171014;border:1px solid #70354b;border-radius:14px;padding:18px;margin:18px 0}.fila{padding:10px 0;border-bottom:1px solid #492633}button{background:#986d82;color:white;border:0;border-radius:22px;padding:13px 20px;font-size:16px;cursor:pointer;margin-top:16px}.aviso{background:#321b26;padding:12px;border-radius:8px}</style></head><body>
<h1>💗 Finalizar compra</h1><p>Completá tus datos. Guardaremos el pedido y después podrás enviar el aviso por WhatsApp.</p>
{% with mensajes=get_flashed_messages() %}{% for mensaje in mensajes %}<div class="aviso">{{ mensaje }}</div>{% endfor %}{% endwith %}
<div class="panel"><h2>Resumen del pedido</h2>{% for p in productos %}<div class="fila">{{ p.nombre }} × {{ p.cantidad }} — {{ p.subtotal_texto }}</div>{% endfor %}{% if descuento %}<p>Descuento por cupones: {{ descuento|precio }}</p>{% endif %}<h2>Total: {{ total_texto }}</h2></div>
<div class="panel"><h2>💳 Cómo pagar</h2><p>Elegí el medio de pago. Los datos de transferencia aparecerán después de registrar el pedido. No transfieras antes de confirmar la compra.</p></div>
    <form method="post" action="{{ url_for('carrito_cupon') }}">
<input type="hidden" name="csrf" value="{{ csrf_cupon }}">
<input type="hidden" name="destino" value="checkout">
<label for="codigos">Cupones de descuento (opcional)</label>
<input id="codigos" name="codigos" value="{{ codigos }}" maxlength="500" style="width:100%;box-sizing:border-box;padding:12px;margin:10px 0">
<button type="submit">Aplicar / quitar cupones</button>
</form>
<form method="post">
<input type="hidden" name="csrf_checkout" value="{{ csrf_checkout }}">
<label for="medio_pago">Medio de pago</label><select id="medio_pago" name="medio_pago" required style="display:block;width:100%;padding:12px;margin:10px 0">{% for clave, nombre in disponibles.items() %}<option value="{{ clave }}">{{ nombre }}</option>{% endfor %}</select><label for="nombre">Nombre y apellido</label><input id="nombre" name="nombre" type="text" maxlength="120" value="{{ datos_compra.get('nombre', '') }}" required autocomplete="name" placeholder="Escribí tu nombre y apellido" style="display:block;width:100%;box-sizing:border-box;padding:13px;margin:10px 0;background:#171014;color:#fff;border:1px solid #986d82;border-radius:8px"><label for="whatsapp" style="display:block;margin-top:14px">WhatsApp (con código de país, obligatorio)</label><input id="whatsapp" name="whatsapp" type="tel" maxlength="25" value="{{ datos_compra.get('telefono', '') }}" required placeholder="Ej.: 5491123456789" style="display:block;width:100%;box-sizing:border-box;padding:13px;margin:10px 0;background:#171014;color:#fff;border:1px solid #986d82;border-radius:8px"><label for="email" style="display:block;margin-top:14px">Correo electrónico (opcional)</label><input id="email" name="email" type="email" maxlength="254" value="{{ datos_compra.get('email', '') }}" placeholder="tu@correo.com" style="display:block;width:100%;box-sizing:border-box;padding:13px;margin:10px 0;background:#171014;color:#fff;border:1px solid #986d82;border-radius:8px"><button type="submit">📦 Confirmar compra</button></form><p><a href="/carrito">Volver al carrito</a></p></body></html>""",
        productos=[{**p, "subtotal_texto": precio_formateado(p["subtotal"])} for p in productos],
        descuento=sum(c['descuento'] for c in usados)/100, total_texto=precio_formateado(total),
        disponibles=disponibles,
        datos_compra=datos_compra,
        csrf_checkout=session["csrf_checkout"],
        csrf_cupon=session["csrf_cupon"],
        codigos=" ".join(codigos))


@app.route("/pedido-confirmado")
def pedido_confirmacion():
    numero = session.get("ultimo_pedido")
    pedido = next((p for p in cargar_pedidos() if p.get("id") == numero), None)
    if not pedido:
        return redirect(url_for("index"))
    datos = pedido.get("datos_cobro") or {}
    pendiente = pedido.get("estado_pago") == "Pendiente" and pedido.get("estado") != "Cancelado"
    telefono = datos.get("whatsapp", "")
    enlace = url_whatsapp(telefono, "Hola, envío el comprobante del pedido N.º " + numero) if pendiente and re.fullmatch(r"[0-9]{10,15}", telefono) else ""
    return render_template_string("""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Pedido | Tinta y Alma</title><style>body{background:#100d13;color:#f8eff5;font:17px/1.6 Arial;max-width:680px;margin:auto;padding:24px}section{background:#241a27;border:1px solid #80546d;border-radius:18px;padding:24px}h1,h2,a{color:#f4b9d1}button{padding:12px;background:#ae628a;color:white;border:0;border-radius:10px}input{max-width:100%;font:inherit}</style><section><h1>💗 ¡Gracias por tu compra!</h1><p>Pedido N.º <strong>{{ pedido.id }}</strong></p><p>Total: <strong>{{ total }}</strong></p><p>Medio: {{ pedido.medio_pago }}</p><p>Estado del pago: {{ pedido.estado_pago }}</p>{% if pendiente %}{% if datos.alias %}<h2>Datos para transferir</h2><p>Titular: {{ datos.titular }}</p>{% if datos.banco %}<p>Banco: {{ datos.banco }}</p>{% endif %}<label>Alias <input id="alias" readonly value="{{ datos.alias }}"></label> <button type="button" onclick="navigator.clipboard.writeText(document.getElementById('alias').value).catch(()=>document.getElementById('alias').select())">Copiar alias</button>{% if datos.cbu or datos.cvu %}<p>CBU/CVU: {{ datos.cbu or datos.cvu }}</p>{% endif %}<p>Verificá el titular antes de transferir. La tienda confirma el pago después de verificar la acreditación.</p>{% else %}<p>Pedido anterior sin datos de cobro registrados. Consultá a la tienda antes de transferir.</p>{% endif %}{% if enlace %}<p><a href="{{ enlace }}" target="_blank" rel="noopener noreferrer">📲 Enviar comprobante por WhatsApp</a></p>{% endif %}{% endif %}<p><a href="/">Volver al catálogo</a></p></section></html>""", pedido=pedido, datos=datos, pendiente=pendiente, enlace=enlace, total=precio_formateado(pedido.get("total",0)))




@app.template_filter("fecha_argentina")
def fecha_argentina(valor):
    from zoneinfo import ZoneInfo

    if not valor:
        return "Sin registrar"

    try:
        fecha = datetime.fromisoformat(str(valor))

        if fecha.tzinfo is None:
            return "Fecha sin zona horaria"

        zona = ZoneInfo("America/Argentina/Buenos_Aires")
        fecha = fecha.astimezone(zona)

        return fecha.strftime("%d/%m/%Y a las %H:%M hs. (Argentina)")

    except (ValueError, TypeError):
        return "Fecha no disponible"



@app.template_filter("fecha_oferta_argentina")
def fecha_oferta_argentina(valor):
    from zoneinfo import ZoneInfo

    if not valor:
        return "Sin registrar"

    try:
        fecha = datetime.fromisoformat(str(valor))

        if fecha.tzinfo is None:
            fecha = fecha.replace(
                tzinfo=ZoneInfo(
                    "America/Argentina/Buenos_Aires"
                )
            )

        return fecha_argentina(fecha.isoformat())

    except (ValueError, TypeError):
        return "Fecha no disponible"


@app.template_filter("precio")
def filtro_precio(valor):
    return precio_formateado(valor)


@app.route("/admin/pedidos")
def admin_pedidos():
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    pedidos = cargar_pedidos()
    return render_template_string("""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Pedidos - Tinta y Alma</title><style>
body{background:#000;color:#fff;font-family:Georgia,serif;max-width:1000px;margin:auto;padding:22px}h1,h2{color:#d9a0b5}a{color:#f0b8ce}.pedido{background:#171014;border:1px solid #70354b;border-radius:12px;padding:16px;margin:16px 0;overflow-wrap:anywhere}.estado{color:#f0b8ce;font-weight:bold}button{background:#986d82;color:white;border:0;border-radius:18px;padding:10px 14px;cursor:pointer;margin:5px 4px 5px 0}</style></head><body>
<h1>📦 Pedidos de Tinta y Alma</h1><p><a href="/admin/ventas">💰 Resumen de ventas</a> · <a href="/admin">Administrar packs</a> · <a href="/packs">Ver tienda</a></p>
{% if not pedidos %}<p>Todavía no hay pedidos guardados. Los pedidos nuevos aparecerán aquí.</p>{% endif %}
{% for p in pedidos %}<section class="pedido"><h2>Pedido N.º {{ p.id }}</h2><p class="estado">Estado: {{ p.estado_pago if p.estado_pago is defined and p.estado_pago|lower == \x27cancelado\x27 else p.estado }}</p><p><strong>Nombre:</strong> {{ p.nombre or 'No informado' }}<br><strong>Fecha:</strong> {{ p.creado }}<br><strong>Medio de pago:</strong> {{ p.get('medio_pago', 'Sin registrar') }}<br><strong>Pago:</strong> {{ p.get('estado_pago', 'Sin registrar') }}<br><strong>Tipo:</strong> {% if p.get("es_prueba") %}🧪 Prueba{% else %}Real{% endif %}</p><h3>Productos</h3>{% for producto in p.productos %}<p>{{ producto.nombre }} × {{ producto.cantidad }} — {{ producto.subtotal|precio }}</p>{% endfor %}<h3>Total: {{ p.total|precio }}</h3><a href="{{ url_for('admin_detalle_pedido', pedido_id=p.id) }}"><button type="button">📋 Ver detalles / actualizar estado</button></a></section>{% endfor %}
</body></html>""", pedidos=pedidos)


@app.route("/admin/pedidos/<pedido_id>", methods=["GET", "POST"])
def admin_detalle_pedido(pedido_id):
    if not admin_requerido():
        return redirect(url_for("packs_login"))

    if request.method == "POST":
        csrf_esperado = session.get("csrf_admin_pedido", "")
        csrf_recibido = request.form.get("csrf", "")
        if (
            not isinstance(csrf_esperado, str)
            or not csrf_esperado
            or not csrf_recibido
            or not csrf_esperado.isascii()
            or not csrf_recibido.isascii()
            or not seguridad.validar_csrf(csrf_esperado, csrf_recibido)
        ):
            abort(400)
    else:
        csrf_actual = session.get("csrf_admin_pedido")
        if not isinstance(csrf_actual, str) or not csrf_actual or not csrf_actual.isascii():
            session["csrf_admin_pedido"] = secrets.token_hex(32)

    pedidos = cargar_pedidos()
    pedido = next((p for p in pedidos if p.get("id") == pedido_id), None)
    if not pedido:
        return "Pedido no encontrado.", 404
    estados = {
        "confirmado": ("Confirmado", "¡Hola {nombre}! 💗 Confirmamos tu pedido N.º {id} de Tinta y Alma. Total: {total}. ¡Gracias por tu compra!"),
        "pagado": ("Pagado", "¡Hola {nombre}! 💗 Registramos el pago de tu pedido N.º {id} de Tinta y Alma. ¡Muchas gracias!"),
        "enviado": ("Enviado", "¡Hola {nombre}! 📦 Tu pedido N.º {id} de Tinta y Alma ya fue enviado. ¡Gracias por comprar con nosotros! 💗"),
        "entregado": ("Entregado", "¡Hola {nombre}! 📚 Tu pedido N.º {id} de Tinta y Alma figura como entregado. ¡Esperamos que disfrutes tu lectura! 💗"),
    }
    if request.method == "POST":
        accion = request.form.get("estado", "")
        import acciones_admin
        try:
            acciones_admin.validar_accion(pedido, club.estado(), accion)
        except ValueError as exc:
            flash(str(exc))
            return redirect(url_for("admin_detalle_pedido", pedido_id=pedido_id))
        pedido_original = deepcopy(pedido)
        def guardar_cambio():
            try:
                guardar_pedido_seguro(pedido_original, pedido, accion)
                return True
            except ValueError as exc:
                flash(str(exc))
                return False
        if accion == "vincular_pdf":
            try:
                indice = int(request.form.get("indice", "-1"))
                productos = pedido.get("productos", [])
                if indice < 0 or indice >= len(productos):
                    raise ValueError("Producto no válido.")
                producto = productos[indice]
                if not producto.get("nombre", "").startswith("Libro:"):
                    raise ValueError("Solo se pueden vincular libros individuales.")
                esperado = producto["nombre"].split(":", 1)[1].strip()
                servicio = get_drive()
                identificador = request.form.get("drive_id", "").strip()
                if identificador:
                    archivo = servicio.files().get(fileId=identificador, fields="id,name,mimeType,trashed").execute()
                    if archivo.get("mimeType") != "application/pdf" or archivo.get("trashed"):
                        raise ValueError("El identificador no corresponde a un PDF disponible.")
                    if archivo.get("name", "").casefold() != esperado.casefold():
                        raise ValueError("El nombre del PDF no coincide con el libro comprado. No se vinculó.")
                else:
                    nombre_escapado = esperado.replace("\\", "\\\\").replace("'", "\\'")
                    encontrados = servicio.files().list(
                        q="name = '{}' and mimeType = 'application/pdf' and trashed = false".format(nombre_escapado),
                        fields="nextPageToken,files(id,name,mimeType)", pageSize=100).execute()
                    archivos = encontrados.get("files", [])
                    if len(archivos) != 1 or encontrados.get("nextPageToken"):
                        raise ValueError("Se encontraron {} coincidencias exactas. Ingresá el ID de Drive del PDF correcto.".format(len(archivos)))
                    archivo = archivos[0]
                if not pertenece_catalogo(servicio, archivo["id"], FOLDER_ID):
                    raise ValueError("PDF fuera del catalogo")
                producto["drive_id"] = archivo["id"]
                if not guardar_cambio(): return redirect(url_for('admin_detalle_pedido', pedido_id=pedido_id))
                flash("PDF vinculado correctamente. El enlace privado ahora muestra el botón de descarga.")
            except Exception as exc:
                flash("No se pudo vincular el PDF: {}".format(exc))
            return redirect(url_for("admin_detalle_pedido", pedido_id=pedido_id))
        historial_club = club.estado()
        if (accion in ("marcar_prueba", "marcar_real", "eliminar_pedido") and pedido_id in historial_club.get("compras_procesadas", {})) or (accion == "eliminar_pedido" and pedido_id in historial_club.get("compras_no_elegibles", {})):
            flash("Pedido con historial del Club: conservá el registro y usá cancelar pago."); return redirect(url_for("admin_detalle_pedido", pedido_id=pedido_id))
        if accion == "marcar_prueba":
            pedido["es_prueba"] = True
            if not guardar_cambio(): return redirect(url_for('admin_detalle_pedido', pedido_id=pedido_id))
            flash("Pedido marcado como prueba. No se incluirá en las estadísticas ni informes.")
            return redirect(url_for("admin_detalle_pedido", pedido_id=pedido_id))
        if accion == "marcar_real":
            pedido["es_prueba"] = False
            if not guardar_cambio(): return redirect(url_for('admin_detalle_pedido', pedido_id=pedido_id))
            flash("Pedido marcado como real. Se incluirá en las estadísticas.")
            return redirect(url_for("admin_detalle_pedido", pedido_id=pedido_id))
        if pedido.get("cupones") and (accion == "eliminar_pedido" or (accion == "pagado" and pedido.get("estado_pago") == "Cancelado")):
            flash("Pedido con cupón: conservá el historial; si fue cancelado, creá un pedido nuevo.")
            return redirect(url_for("admin_detalle_pedido", pedido_id=pedido_id))
        if accion == "eliminar_pedido":
            if request.form.get("confirmacion", "") != "ELIMINAR":
                flash("Para eliminar, escribí ELIMINAR en el campo de confirmación.")
                return redirect(url_for("admin_detalle_pedido", pedido_id=pedido_id))
            if not guardar_cambio(): return redirect(url_for('admin_detalle_pedido', pedido_id=pedido_id))
            flash("Pedido eliminado definitivamente.")
            return redirect(url_for("admin_pedidos"))
        if accion == "cancelar_pago":
            pedido["estado_pago"] = "Cancelado"
            pedido["estado"] = "Cancelado"
            pedido["token_descarga"] = ""
            pedido["descarga_vence_en"] = ""
            try:
                club.guardar_pago(pedido, cancelar=True, esperado=pedido_original)
            except ValueError as exc:
                flash(str(exc))
                return redirect(url_for('admin_detalle_pedido', pedido_id=pedido_id))
            flash("Pago cancelado. Enlace de descarga invalidado.")
            return redirect(url_for("admin_detalle_pedido", pedido_id=pedido_id))
        if accion == "pagado" and pedido.get("estado_pago") == "Pagado":
            flash("Este pago ya fue confirmado. No se generó otro enlace.")
            return redirect(url_for("admin_detalle_pedido", pedido_id=pedido_id))
        if accion == "pagado":
            medio = request.form.get("medio_pago", "")
            if medio not in MEDIOS_PAGO or (medio == "efectivo" and pedido.get("medio_pago") != MEDIOS_PAGO["efectivo"]):
                flash("Seleccioná el medio de pago antes de confirmar.")
                return redirect(url_for("admin_detalle_pedido", pedido_id=pedido_id))
            pedido["medio_pago"] = MEDIOS_PAGO[medio]
            pedido["estado_pago"] = "Pagado"
            pedido["pago_confirmado_en"] = datetime.now(timezone.utc).isoformat()
            pedido["descarga_vence_en"] = (datetime.now(timezone.utc) + timedelta(hours=48)).isoformat()
            pedido["renovaciones_usadas"] = 0
            pedido["recepcion_cliente"] = "Pendiente de confirmación"
            for campo in ("recepcion_confirmada_en", "recepcion_actualizada_en", "problema_entrega_en"):
                pedido.pop(campo, None)
            pedido["token_descarga"] = secrets.token_urlsafe(32)
        if accion not in estados:
            flash("Estado no válido.")
            return redirect(url_for("admin_detalle_pedido", pedido_id=pedido_id))
        nombre_estado, plantilla = estados[accion]
        pedido["estado"] = nombre_estado
        if accion == "pagado":
            try: club.guardar_pago(pedido, esperado=pedido_original)
            except ValueError as exc:
                flash(str(exc)); return redirect(url_for("admin_detalle_pedido", pedido_id=pedido_id))
        else:
            if not guardar_cambio(): return redirect(url_for('admin_detalle_pedido', pedido_id=pedido_id))
        flash(f"Estado actualizado correctamente: {nombre_estado}")
        return redirect(url_for("admin_detalle_pedido", pedido_id=pedido_id))

    import acciones_admin
    historial_visual = club.estado()
    acciones_visibles = acciones_admin.acciones_permitidas(pedido, historial_visual)
    motivos_visibles = acciones_admin.motivos_proteccion(pedido, historial_visual)
    entrega_activa = acciones_admin.entrega_vigente(pedido)
    estado_actual = acciones_admin.estado_administrativo(pedido)

    # WhatsApp se abre con un mensaje prearmado: el administrador decide si lo envía.
    # Para entregas fuera de esta PC se necesita una URL pública HTTPS configurada.
    whatsapp_cliente = normalizar_telefono(str(pedido.get("whatsapp", "")))
    public_url = os.environ.get("TINTA_ALMA_PUBLIC_URL", "").strip().rstrip("/")
    if public_url and not public_url.startswith("https://"):
        public_url = ""  # No ofrecer como enlace público una dirección sin HTTPS.
    enlace_entrega_publico = (
        public_url + url_for("entrega_pedido", token=pedido["token_descarga"])
        if public_url and pedido.get("token_descarga") else ""
    )
    mensaje_entrega = (
        "¡Hola, {}! 💗\nTu pago del pedido N.º {} de Tinta y Alma fue confirmado.\n"
        "Descargá tus libros y confirmá su recepción desde este enlace privado (descargas vigentes 48 horas):\n{}\n"
        "No compartas el enlace con otras personas. ¡Gracias por tu compra! 📚"
    ).format(pedido.get("nombre", ""), pedido.get("id", ""), enlace_entrega_publico)
    enlace_whatsapp_entrega = (
        url_whatsapp(whatsapp_cliente, mensaje_entrega)
        if entrega_activa and enlace_entrega_publico and 10 <= len(whatsapp_cliente) <= 15
        and pedido.get("estado_pago") == "Pagado" else ""
    )
    return render_template_string("""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Detalle del pedido</title><style>
*{box-sizing:border-box}body{background:#080608;color:#fff5f8;font:16px/1.6 Arial,sans-serif;max-width:1100px;margin:auto;padding:28px;overflow-wrap:anywhere}h1{color:#e8c77d;font: bold 32px Georgia,serif}h2{color:#edb8d1;font-size:23px}h3{color:#e8c77d}a{color:#f0b8ce}.panel{background:linear-gradient(145deg,#21151d,#140e14);border:1px solid #80546d;border-radius:20px;padding:25px;margin:22px 0;box-shadow:0 8px 25px #0006}.estado{background:#39212f;color:#f5c4dc;font-weight:bold;border-radius:12px;padding:14px}.fila{background:#281b25;border:1px solid #80546d;border-radius:10px;padding:16px;margin:8px 0}button{background:linear-gradient(135deg,#a45c82,#70354b);color:white;border:1px solid #b77b99;border-radius:12px;padding:14px 20px;font-weight:bold;cursor:pointer;margin:6px 0;font-size:14px}button:hover{background:#bd779b}.acciones form{display:inline-block;margin:6px}input,select{background:#30212c;color:white;border:1px solid #80546d;border-radius:9px;padding:12px;max-width:100%;font:inherit}small{color:#d5b6c9}a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid #e8c77d;outline-offset:3px}.total{color:#e8c77d;font-size:30px;background:#2b2020;border:1px solid #8b7043;padding:16px;border-radius:12px}.pago{display:inline-block;padding:4px 12px;border-radius:20px;font-weight:bold;background:#57431d;color:#ffe1a0}.pago.pagado{background:#194b36;color:#b5f5d3}.pago.cancelado{background:#64283b;color:#ffd0db}.acciones form:has(input[value="cancelar_pago"]) button{background:#8c3045}.entrega{border:1px solid #80546d;border-radius:14px;padding:18px;margin:16px 0;background:#1e1520}.datos{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 24px}.datos p{margin:0}.aviso{padding:12px;background:#38263a;border-radius:10px;color:#f2bfd3}@media(max-width:600px){body{padding:12px}.panel,.entrega{padding:16px}h1{font-size:25px}.acciones form{display:block;margin:10px 0}button{width:100%}.datos{grid-template-columns:1fr}select{width:100%}}
</style></head><body><h1>📦 Detalles del pedido</h1><section class="panel"><h2>Pedido N.º {{ p.id }}</h2><p class="estado">Estado: {{ p.estado_pago if p.estado_pago is defined and p.estado_pago|lower == \x27cancelado\x27 else p.estado }}</p><div class="datos"><p><strong>Nombre:</strong> {{ p.nombre or 'No informado' }}</p><p><strong>Fecha:</strong> {{ p.creado }}</p><p><strong>Medio de pago:</strong> {{ p.get('medio_pago', 'Sin registrar') }}</p><p><strong>Pago:</strong> <span class="pago {{ p.get('estado_pago','')|lower }}">{{ p.get('estado_pago', 'Sin registrar') }}</span></p><p><strong>WhatsApp:</strong> {{ p.get('whatsapp') or 'No informado' }}</p></div>{% if motivos_visibles %}<div role="status" style="background:#39212f;border:1px solid #e8c77d;color:#fff5f8;padding:18px;border-radius:14px;margin:18px 0"><h3 style="color:#e8c77d;margin-top:0">Protecci&oacute;n administrativa</h3>{% for motivo in motivos_visibles.values() %}<p>{{ motivo }}</p>{% endfor %}</div>{% endif %}<h3>Productos</h3>{% for producto in p.productos %}<div class="fila">{{ producto.nombre }} × {{ producto.cantidad }} — {{ producto.subtotal|precio }}</div>{% endfor %}<h2 class="total">Total: {{ p.total|precio }}</h2><div style="background:#2c2030;border:1px solid #80546d;border-radius:12px;padding:15px"><h3>📚 Vincular libros antiguos a Google Drive</h3>{% if 'vincular_pdf' in acciones_visibles %}<p>Si un libro no tiene descarga, vinculalo aquí. Primero se busca por nombre exacto. Si hay varias coincidencias, ingresá el ID correcto de Drive.</p>{% endif %}{% for producto in p.productos %}{% if producto.nombre.startswith('Libro:') %}<p><strong>{{ producto.nombre }}</strong> — {% if producto.get('drive_id') %}✅ Vinculado{% else %}⚠️ Sin vincular{% endif %}</p>{% if 'vincular_pdf' in acciones_visibles and not producto.get('drive_id') %}<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}"><input type="hidden" name="estado" value="vincular_pdf"><input type="hidden" name="indice" value="{{ loop.index0 }}"><input name="drive_id" placeholder="ID de Google Drive (opcional)" style="width:100%;max-width:390px;padding:10px;margin:6px 0"><button type="submit">🔗 Vincular PDF</button></form>{% endif %}{% endif %}{% endfor %}</div>{% with mensajes=get_flashed_messages() %}{% for mensaje in mensajes %}<p class="aviso">{{ mensaje }}</p>{% endfor %}{% endwith %}{% if 'integridad' not in motivos_visibles and estado_actual in ('pagado', 'enviado', 'entregado') and p.get('estado_pago') == 'Pagado' and p.get('token_descarga') %}<div class="entrega"><h3>📚 Entrega digital</h3><p><strong>Enlace privado de entrega:</strong><br><input style="width:100%;padding:9px" readonly value="{{ url_for('entrega_pedido', token=p.token_descarga, _external=True) }}" onclick="this.select()"><br><a href="{{ url_for('entrega_pedido', token=p.token_descarga) }}" target="_blank" rel="noopener" style="display:inline-block;background:#a45c82;color:white;padding:13px 18px;border-radius:11px;text-decoration:none;margin:12px 0 5px;font-weight:bold">{% if entrega_activa %}📚 ABRIR PÁGINA DE DESCARGA{% else %}🔄 CONSULTAR RENOVACIÓN DE DESCARGA{% endif %}</a>{% for libro in p.productos %}{% if entrega_activa and libro.get('drive_id') %}<br><a href="{{ url_for('descargar_libro', token=p.token_descarga, drive_id=libro.drive_id) }}" style="display:inline-block;background:#b46b93;color:white;padding:13px 18px;border-radius:11px;text-decoration:none;margin:7px 0;font-weight:bold">📥 DESCARGAR LIBRO PDF — {{ libro.nombre }}</a>{% endif %}{% endfor %}</p><div style="margin:16px 0;padding:16px;background:#241b28;border:1px solid #7b526c;border-radius:12px"><h3>📲 Entregar por WhatsApp</h3>{% if not entrega_activa %}<p role="status" style="background:#39212f;border:1px solid #e8c77d;color:#fff5f8;padding:16px;border-radius:12px"><strong>Descargas no vigentes.</strong><br>El envio por WhatsApp y las descargas directas no estan disponibles. Consulta la pagina privada para verificar si corresponde una renovacion.</p>{% elif enlace_whatsapp_entrega %}<p>Se abrirá el chat del comprador con el mensaje y el enlace privado preparados. <strong>Revisá el texto antes de enviarlo.</strong></p><a href="{{ enlace_whatsapp_entrega }}" target="_blank" rel="noopener noreferrer" style="display:inline-block;background:#28805b;color:white;padding:13px 18px;border-radius:11px;text-decoration:none;font-weight:bold">📲 PREPARAR ENVÍO POR WHATSAPP</a>{% elif not enlace_entrega_publico %}<p>Para enviar un enlace que el comprador pueda abrir desde su celular, primero hay que publicar Tinta y Alma con HTTPS y configurar la variable <code>TINTA_ALMA_PUBLIC_URL</code>. Los enlaces <code>127.0.0.1</code> solo funcionan en esta computadora.</p><p>Por seguridad, el botón de envío permanece desactivado hasta contar con una dirección pública válida.</p>{% else %}<p>Este pedido no tiene un número de WhatsApp válido (10 a 15 dígitos). Podés consultarlo con el comprador antes de enviar.</p>{% endif %}<p style="font-size:13px;color:#d5b6c9">Esta función no envía mensajes automáticamente ni requiere WhatsApp Business API.</p></div><br><small>Vence: {{ p.get('descarga_vence_en','')|fecha_argentina }}. Compartí solamente el enlace privado con el comprador; el botón de descarga directa es para usar desde este panel. Funciona desde esta computadora; para acceso externo se necesita publicación segura.</small></div>{% endif %}<p><strong>Tipo:</strong> {% if p.get("es_prueba") %}🧪 Pedido de prueba (excluido de informes){% else %}Venta real{% endif %}</p></section><section class="panel"><h2>Seguimiento de recepción</h2><p>Cliente: <strong>{{ p.get('recepcion_cliente','Pendiente de confirmación') }}</strong></p>{% if p.get('recepcion_confirmada_en') %}<p>Confirmación: {{ p.recepcion_confirmada_en|fecha_argentina }}</p>{% endif %}{% if p.get('problema_entrega_en') %}<p>Último problema informado: {{ p.problema_entrega_en|fecha_argentina }}</p>{% endif %}</section>{% if 'pagado' in acciones_visibles or 'confirmado' in acciones_visibles or 'enviado' in acciones_visibles or 'entregado' in acciones_visibles or 'cancelar_pago' in acciones_visibles %}<section class="panel"><h2>Actualizar estado</h2><p>Al elegir un estado, se guardará en el pedido.</p><div class="acciones">{% if "pagado" in acciones_visibles %}<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}"><input type="hidden" name="estado" value="pagado"><label>Medio de pago <select name="medio_pago" required>{% for clave, etiqueta in [('uala','Ualá (transferencia)'),('transferencia','Transferencia bancaria'),('efectivo','Efectivo')] %}{% if clave != 'efectivo' or p.get('medio_pago') == 'Efectivo' %}<option value="{{ clave }}" {% if p.get('medio_pago') == etiqueta %}selected{% endif %}>{{ etiqueta }}</option>{% endif %}{% endfor %}</select></label><button type="submit" onclick="return confirm('¿Verificaste que recibiste el importe COMPLETO?')">💰 Confirmar pago completo</button></form>{% endif %}{% for clave, etiqueta in [('confirmado','✅ Confirmar pedido'),('enviado','📦 Marcar como enviado'),('entregado','🏡 Marcar como entregado')] %}{% if clave in acciones_visibles %}<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}"><input type="hidden" name="estado" value="{{ clave }}"><button type="submit">{{ etiqueta }}</button></form>{% endif %}{% endfor %}{% if "cancelar_pago" in acciones_visibles %}<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}"><input type="hidden" name="estado" value="cancelar_pago"><button type="submit" onclick="return confirm('{% if estado_actual in ('pagado', 'enviado', 'entregado') %}¿Cancelar el pago?{% else %}¿Cancelar el pedido?{% endif %}')">❌ {% if estado_actual in ('pagado', 'enviado', 'entregado') %}Cancelar pago{% else %}Cancelar pedido{% endif %}</button></form>{% endif %}</div></section>{% endif %}<section class="panel"><h2>🧪 Pruebas y eliminación</h2>
<p>Los pedidos de prueba se conservan, pero no cuentan en ventas, cobros ni informes.</p>
{% if "marcar_real" in acciones_visibles %}<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}"><input type="hidden" name="estado" value="marcar_real"><button type="submit">✅ Volver a marcar como venta real</button></form>
{% elif "marcar_prueba" in acciones_visibles %}<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}"><input type="hidden" name="estado" value="marcar_prueba"><button type="submit">🧪 Marcar como prueba</button></form>{% endif %}
{% if "eliminar_pedido" in acciones_visibles %}<p><strong>Eliminar definitivamente:</strong> esta acción no se puede deshacer. Escribí ELIMINAR para confirmar.</p>
<form method="post" onsubmit="return confirm('¿Eliminar definitivamente este pedido?')"><input type="hidden" name="csrf" value="{{ csrf }}"><input type="hidden" name="estado" value="eliminar_pedido"><input name="confirmacion" placeholder="Escribí ELIMINAR" required autocomplete="off"><button type="submit" style="background:#9c3046">🗑️ Eliminar pedido</button></form>{% endif %}
</section><p><a href="{{ url_for('admin_pedidos') }}">← Volver a todos los pedidos</a></p></body></html>""", p=pedido, enlace_whatsapp_entrega=enlace_whatsapp_entrega, enlace_entrega_publico=enlace_entrega_publico, acciones_visibles=acciones_visibles, motivos_visibles=motivos_visibles, entrega_activa=entrega_activa, estado_actual=estado_actual, csrf=session["csrf_admin_pedido"])



# ===================== PANEL UNIFICADO =====================
PANEL_HTML = """<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ titulo }} · Administración Tinta y Alma</title><style>
:root{--bg:#100d14;--side:#211725;--card:#281d2c;--rose:#edb8d1;--line:#60455c;--text:#fff5fb}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 Arial,sans-serif}
a{color:var(--rose);text-decoration:none}.layout{display:flex;min-height:100vh}.sidebar{width:240px;flex-shrink:0;background:var(--side);border-right:1px solid var(--line);padding:25px 16px}.logo{font:25px Georgia,serif;color:var(--rose);margin-bottom:6px}.subtitle{font-size:12px;color:#cbb6c8;margin-bottom:28px}.sidebar a{display:block;color:#f5dbe9;padding:12px;border-radius:10px;margin:3px 0}.sidebar a:hover,.sidebar a.active{background:#55364e}.sidebar .logout-form{margin:3px 0}.sidebar .logout-button{display:block;width:100%;text-align:left;background:transparent;color:#f5dbe9;padding:12px;border-radius:10px;font:inherit;border:0;cursor:pointer}.sidebar .logout-button:hover{background:#55364e}.main{flex:1;min-width:0;padding:34px;max-width:1500px}h1{font:34px Georgia,serif;color:var(--rose);margin:0 0 8px}h2{font:24px Georgia,serif;color:var(--rose)}.muted{color:#cbb6c8}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:16px;margin:25px 0}.card,.box{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:22px}.number{font-size:30px;font-weight:bold;color:var(--rose)}.actions{display:flex;flex-wrap:wrap;gap:12px;margin:22px 0}.button,button{background:#a45c82;border:0;border-radius:10px;color:white;padding:10px 15px;cursor:pointer;display:inline-block;font:inherit}.button:hover,button:hover{background:#c0789f}.tablewrap{overflow-x:auto}.table{width:100%;border-collapse:collapse;text-align:left}.table th,.table td{padding:12px;border-bottom:1px solid var(--line);vertical-align:top}.table th{color:var(--rose)}input,select{padding:10px;border:1px solid #aa86a1;border-radius:8px;max-width:100%}.search{display:flex;gap:8px;flex-wrap:wrap;margin:20px 0}.search input{min-width:230px}.notice{padding:14px;background:#3b2939;border-radius:10px}.pager{display:flex;gap:15px;align-items:center;margin:25px 0}.badge{border-radius:20px;padding:4px 9px;background:#503449;color:#f9d8e8;font-size:12px}
@media(max-width:760px){.layout{display:block}.sidebar{width:auto}.sidebar a{display:inline-block}.main{padding:20px}.table th,.table td{padding:8px}}
</style></head><body><div class="layout"><aside class="sidebar"><div class="logo">Tinta y Alma</div><div class="subtitle">Panel de administración</div>

{% for etiqueta,ruta,clave in menu %}
    {% if clave == "salir" %}
        <form method="post" action="{{ ruta }}"
              class="logout-form">
            <input type="hidden" name="csrf"
                   value="{{ session.get('csrf_admin_general', '') }}">
            <button type="submit"
                    class="logout-button">
                {{ etiqueta }}
            </button>
        </form>
    {% else %}
        <a class="{% if actual == clave %}active{% endif %}"
           href="{{ ruta }}">{{ etiqueta }}</a>
    {% endif %}
{% endfor %}

</aside><main class="main"><h1>{{ titulo }}</h1><p class="muted">{{ subtitulo }}</p>
{% with mensajes=get_flashed_messages() %}{% for m in mensajes %}<p class="notice">{{ m }}</p>{% endfor %}{% endwith %}
{{ contenido|safe }}</main></div></body></html>"""

from markupsafe import Markup



@app.route("/admin/medios-pago", methods=["GET", "POST"])
def admin_medios_pago():
    import medios_pago

    if not admin_requerido():
        return redirect(url_for("packs_login"))

    session.setdefault(
        "csrf_medios_pago", secrets.token_hex(32)
    )

    datos = medios_pago.cargar()

    if request.method == "POST":
        recibido = request.form.get("csrf", "")
        esperado = session["csrf_medios_pago"]

        if (
            not recibido
            or not recibido.isascii()
            or not seguridad.validar_csrf(recibido, esperado)
        ):
            abort(400)

        nuevos = {
            "uala": {
                "activo": "uala_activo" in request.form,
                "alias": request.form.get("uala_alias", "").strip(),
                "cvu": request.form.get("uala_cvu", "").strip(),
                "titular": request.form.get("uala_titular", "").strip()
            },
            "transferencia": {
                "activo": "banco_activo" in request.form,
                "banco": request.form.get("banco_nombre", "").strip(),
                "alias": request.form.get("banco_alias", "").strip(),
                "cbu": request.form.get("banco_cbu", "").strip(),
                "titular": request.form.get("banco_titular", "").strip()
            },
            "whatsapp": request.form.get("whatsapp", "").strip()
        }

        try:
            medios_pago.guardar(nuevos)
            flash("Configuracion de pagos guardada correctamente.")
        except ValueError as exc:
            flash(str(exc))

        return redirect(url_for("admin_medios_pago"))

    contenido = render_template_string("""
    {% for mensaje in get_flashed_messages() %}
        <p>{{ mensaje }}</p>
    {% endfor %}

    <form method="post" autocomplete="off">
    <input type="hidden" name="csrf" value="{{ csrf }}">

    <section class="card">
        <h2>Uala</h2>

        <p><label>
        <input type="checkbox" name="uala_activo"
        {% if d.uala.activo %}checked{% endif %}>
        Habilitar Uala
        </label></p>

        <p>Alias<br>
        <input name="uala_alias" maxlength="20"
        value="{{ d.uala.alias }}"></p>

        <p>CVU (opcional)<br>
        <input name="uala_cvu" maxlength="22"
        value="{{ d.uala.cvu }}"></p>

        <p>Titular<br>
        <input name="uala_titular" maxlength="120"
        value="{{ d.uala.titular }}"></p>
    </section>

    <section class="card">
        <h2>Transferencia bancaria</h2>

        <p><label>
        <input type="checkbox" name="banco_activo"
        {% if d.transferencia.activo %}checked{% endif %}>
        Habilitar transferencia bancaria
        </label></p>

        <p>Nombre del banco<br>
        <input name="banco_nombre" maxlength="120"
        value="{{ d.transferencia.banco }}"></p>

        <p>Alias bancario<br>
        <input name="banco_alias" maxlength="20"
        value="{{ d.transferencia.alias }}"></p>

        <p>CBU (opcional)<br>
        <input name="banco_cbu" maxlength="22"
        value="{{ d.transferencia.cbu }}"></p>

        <p>Titular<br>
        <input name="banco_titular" maxlength="120"
        value="{{ d.transferencia.titular }}"></p>
    </section>

    <section class="card">
        <h2>WhatsApp para comprobantes</h2>
        <p>Numero internacional, solo digitos.</p>

        <input name="whatsapp" maxlength="15"
        value="{{ d.whatsapp }}">
    </section>

    <p>Los pagos se verifican manualmente.</p>

    <button type="submit">
        GUARDAR CONFIGURACION
    </button>

    </form>
    """, d=datos, csrf=session["csrf_medios_pago"])

    return mostrar_panel(
        "Medios de pago",
        "Configuracion de cobros",
        "medios_pago",
        contenido
    )


def mostrar_panel(titulo, subtitulo, actual, contenido):
    menu = [
        ("🏠 Inicio", url_for("panel_admin"), "inicio"),
        ("🔔 Alertas", "/admin/alertas", "alertas"),
        ("📚 Libros", url_for("panel_libros"), "libros"),
        ("💰 Precios", url_for("panel_precios"), "precios"),
        ("Precios automáticos", url_for("panel_precios_automaticos"), "precios_auto"),
        ("🎁 Packs", url_for("packs_admin"), "packs"),
        ("☁️ Importar packs de Drive", url_for("packs_importar_drive"), "importar"),
        ("🛒 Pedidos", url_for("admin_pedidos"), "pedidos"),
        ("✨ Novedades", url_for("admin_novedades"), "novedades"),
        ("🔥 Ofertas", url_for("admin_ofertas"), "ofertas"),
        ("🎟️ Cupones", url_for("admin_cupones"), "cupones"),
        ("👥 Clientes", url_for("panel_clientes"), "clientes"),
        ("📊 Estadísticas", "/admin/estadisticas", "estadisticas"),
        ("📊 Ventas", url_for("panel_ventas"), "ventas"),
        ("📈 Panel avanzado", url_for("panel_avanzado"), "avanzado"),
        ("💸 Gastos", url_for("panel_gastos"), "gastos"),
        ("🎁 Club", url_for("admin_club"), "club"),
        ("💳 Medios de pago", url_for("admin_medios_pago"), "medios_pago"),
        ("⚙️ Configuración", url_for("panel_configuracion"), "configuracion"),
        ("📖 Ver tienda", url_for("index"), "tienda"),
        ("🚪 Cerrar sesión", url_for("packs_logout"), "salir"),
    ]
    return render_template_string(PANEL_HTML, titulo=titulo, subtitulo=subtitulo,
                                  actual=actual, menu=menu, contenido=Markup(contenido))


def estadisticas_pedidos():
    pedidos = [p for p in cargar_pedidos() if not p.get("es_prueba", False)]
    pagados = [p for p in pedidos if pago_confirmado(p)]
    total = sum(float(p.get("total") or 0) for p in pagados)
    return pedidos, pagados, total


@app.route("/admin/panel")
def panel_admin():
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    pedidos, pagados, total = estadisticas_pedidos()
    datos = dict(pedidos=len(pedidos), pendientes=sum(1 for p in pedidos if p.get("estado") == "Pendiente de confirmación" and not pago_confirmado(p) and str(p.get("estado_pago", "")).casefold() != "cancelado"),
                 cancelados=sum(1 for p in pedidos if str(p.get("estado_pago", "")).casefold() == "cancelado"),
                 cobrados=len(pagados), ingresos=precio_formateado(total),
                 libros=len(cargar_datos_libros()), precios=len(cargar_precios_libros()), packs=len(cargar_packs()))
    contenido = render_template_string("""
    <div class="cards"><div class="card"><div>📦 Pedidos registrados</div><div class="number">{{ d.pedidos }}</div></div>
    <div class="card"><div>⏳ Pedidos pendientes</div><div class="number">{{ d.pendientes }}</div></div>
    <div class="card"><div>❌ Pedidos cancelados</div><div class="number">{{ d.cancelados }}</div></div>
    <div class="card"><div>💳 Pedidos pagados o posteriores</div><div class="number">{{ d.cobrados }}</div></div>
    <div class="card"><div>💗 Total registrado como pagado*</div><div class="number">{{ d.ingresos }}</div></div></div>
    <div class="box"><h2>Tu biblioteca y tienda</h2><p>Fichas personalizadas: <b>{{ d.libros }}</b> · Libros con precio: <b>{{ d.precios }}</b> · Packs: <b>{{ d.packs }}</b></p>
    <div class="actions"><a class="button" href="{{ url_for('panel_libros') }}">📚 Gestionar libros</a><a class="button" href="{{ url_for('panel_precios') }}">💰 Gestionar precios</a><a class="button" href="{{ url_for('admin_pedidos') }}">🛒 Ver pedidos</a><a class="button" href="{{ url_for('packs_admin') }}">🎁 Gestionar packs</a></div>
    <p class="muted">*Son importes de pedidos marcados como Pagado, Enviado o Entregado. No verifica depósitos bancarios ni descuenta gastos.</p></div>
    """,d=datos)
    return mostrar_panel("🏠 Inicio", "Resumen de la actividad de Tinta y Alma", "inicio", contenido)


def consultar_libros_panel():
    carpeta = request.args.get("folder", FOLDER_ID)
    buscar = request.args.get("q", "").strip().casefold()
    pagina = max(1, request.args.get("page", 1, type=int))
    metadatos = cargar_datos_libros()
    precios = cargar_precios_libros()
    service = get_drive()
    if not pertenece_catalogo(service, carpeta, FOLDER_ID):
        raise ValueError('Carpeta fuera del catalogo')
    carpeta_info = service.files().get(fileId=carpeta, fields="id,name,mimeType,parents").execute()
    if carpeta_info.get("mimeType") != "application/vnd.google-apps.folder":
        raise ValueError("El elemento no es una carpeta")
    padre = (carpeta_info.get("parents") or [None])[0] if carpeta != FOLDER_ID else None
    elementos = []
    token = None
    while True:
        respuesta = service.files().list(q=f"'{carpeta}' in parents and trashed = false",
                                         fields="nextPageToken,files(id,name,mimeType)", pageSize=100,
                                         pageToken=token, orderBy="name").execute()
        for f in respuesta.get("files", []):
            if f.get("mimeType") == "application/vnd.google-apps.folder":
                tipo = "carpeta"
            elif f.get("mimeType") == "application/pdf":
                tipo = "libro"
            else:
                continue
            titulo = metadatos.get(f["id"], {}).get("titulo") or titulo_y_autor(f["name"])[0]
            if buscar and buscar not in titulo.casefold() and buscar not in f["name"].casefold():
                continue
            elementos.append(dict(id=f["id"], titulo=titulo, tipo=tipo,
                                  precio=precios.get(f["id"]), nombre=f["name"]))
        token = respuesta.get("nextPageToken")
        if not token:
            break
    elementos.sort(key=lambda x: (x["tipo"] != "carpeta", x["titulo"].casefold()))
    paginas = max(1, (len(elementos)+24)//25)
    pagina = min(pagina, paginas)
    return elementos[(pagina-1)*25:pagina*25], carpeta, padre, buscar, pagina, paginas, len(elementos)


def pagina_listado_libros(es_precios=False):
    session.setdefault("csrf_precios", secrets.token_hex(32))
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    try:
        libros, carpeta, padre, buscar, pagina, paginas, total = consultar_libros_panel()
        error = None
    except Exception as exc:
        libros, carpeta, padre, buscar, pagina, paginas, total = [], FOLDER_ID, None, "", 1, 1, 0
        error = "No se pudo consultar Drive: " + str(exc)
    contenido = render_template_string("""
    {% if error %}<p class="notice">{{ error }}</p>{% endif %}
    <form class="search" method="get"><input type="hidden" name="folder" value="{{ carpeta }}"><input name="q" placeholder="Buscar en esta carpeta" value="{{ buscar }}"><button>🔎 Buscar</button></form>
    {% if padre %}<p><a class="button" href="{{ url_for(destino, folder=padre) }}">← Carpeta anterior</a></p>{% endif %}
    <div class="box"><p class="muted">{{ total }} elementos · Página {{ pagina }} de {{ paginas }}. Se muestran los libros de la carpeta abierta.</p>
    <div class="tablewrap"><table class="table"><thead><tr><th>Libro o carpeta</th><th>Precio</th><th>Acciones</th></tr></thead><tbody>
    {% for l in libros %}<tr><td>{% if l.tipo == 'carpeta' %}📁{% else %}📖{% endif %} {{ l.titulo }}</td>
    <td>{% if l.tipo == 'libro' %}{{ l.precio|precio if l.precio is not none else 'Sin precio' }}{% else %}—{% endif %}</td>
    <td>{% if l.tipo == 'carpeta' %}<a href="{{ url_for(destino, folder=l.id) }}">Abrir carpeta →</a>
    {% else %}<a href="{{ url_for('editar_datos_libro', file_id=l.id) }}">✏️ Editar ficha</a> · <a href="{{ url_for('ver_libro', file_id=l.id) }}">Ver libro</a>
    <form action="{{ url_for('admin_precio_libro', file_id=l.id) }}" method="post" style="margin-top:8px;display:flex;gap:5px;flex-wrap:wrap"><input type="hidden" name="csrf_precios" value="{{ session.get('csrf_precios', '') }}"><input type="number" name="precio" min="0" step="0.01" placeholder="Nuevo precio" required style="width:135px"><button>Guardar precio</button></form>{% endif %}</td></tr>{% endfor %}
    </tbody></table></div><div class="pager">{% if pagina > 1 %}<a href="{{ url_for(destino, folder=carpeta, q=buscar, page=pagina-1) }}">← Anterior</a>{% endif %}<span>{{ pagina }} / {{ paginas }}</span>{% if pagina < paginas %}<a href="{{ url_for(destino, folder=carpeta, q=buscar, page=pagina+1) }}">Siguiente →</a>{% endif %}</div></div>
    """,libros=libros, carpeta=carpeta, padre=padre, buscar=buscar, pagina=pagina,
        paginas=paginas,total=total,error=error, destino="panel_precios" if es_precios else "panel_libros")
    return mostrar_panel("💰 Precios" if es_precios else "📚 Libros", "Gestioná los libros de Google Drive sin modificar los PDF.",
                         "precios" if es_precios else "libros", contenido)


@app.route("/admin/panel/libros")
def panel_libros():
    return pagina_listado_libros()


@app.route("/admin/panel/precios")
def panel_precios():
    return pagina_listado_libros(True)


@app.route("/admin/precios-automaticos", methods=["GET", "POST"])
def panel_precios_automaticos():

    if not admin_requerido():

        return redirect(
            url_for("packs_login")
        )

    from asignacion_precios import (
        analizar_lote,
        confirmar_propuesta_segura
    )

    import propuestas_precios as pp
    import seguridad_propuestas_admin as coordinacion

    from flask import make_response

    token_admin = session.get("admin_sid")

    csrf = session.get("csrf_precios")

    if (
        not isinstance(csrf, str)
        or not re.fullmatch(
            r"[0-9a-f]{64}",
            csrf
        )
    ):

        if request.method == "POST":

            abort(400)

        csrf = secrets.token_hex(32)

        session["csrf_precios"] = csrf

    resultado = None
    mensaje = None
    error = None
    lote = {}
    estado = 200

    if request.method == "POST":

        if not seguridad.validar_csrf(
            request.form.get("csrf", ""),
            csrf
        ):

            abort(400)

        accion = request.form.get("accion")

        if accion not in (
            "analizar",
            "reintentar",
            "confirmar"
        ):

            abort(400)

        try:

            if accion in (
                "analizar",
                "reintentar"
            ):

                resultado = analizar_lote(
                    get_drive(),
                    FOLDER_ID,
                    limite=25,
                    reintentar=(
                        accion == "reintentar"
                    )
                )

                coordinacion.crear_propuesta(
                    token_admin,
                    resultado
                )

                mensaje = (
                    "Analisis completado. "
                    "Revisa los precios sugeridos."
                )

            elif accion == "confirmar":

                lote_id = request.form.get(
                    "lote",
                    ""
                )

                if not re.fullmatch(
                    r"[0-9a-f]{32}",
                    lote_id
                ):

                    raise ValueError(
                        "Propuesta no valida"
                    )

                pendiente = pp.consultar(token_admin)

                if (
                    not pendiente
                    or pendiente.get("id") != lote_id
                ):

                    raise ValueError(
                        "Propuesta no disponible"
                    )

                confirmacion = confirmar_propuesta_segura(
                    get_drive(),
                    FOLDER_ID,
                    token_admin,
                    lote_id
                )

                mensaje = (
                    "Precios guardados: "
                    + str(
                        confirmacion["asignados"]
                    )
                    + " | Omitidos: "
                    + str(
                        confirmacion["omitidos"]
                    )
                )

        except ValueError:

            estado = 409

            error = (
                "La operacion no pudo completarse. "
                "Revisa la propuesta o realiza "
                "un nuevo analisis."
            )

        except Exception:

            app.logger.error(
                "Fallo procesando propuestas de precios"
            )

            estado = 503

            error = (
                "Servicio temporalmente no disponible. "
                "Intenta nuevamente."
            )

    try:

        lote = pp.consultar(token_admin)

        resultado = lote.get("resultado")

    except Exception:

        app.logger.error(
            "Fallo consultando propuestas de precios"
        )

        lote = {}
        resultado = None
        estado = 503

        error = (
            "No se pudo consultar la propuesta. "
            "Intenta nuevamente."
        )

    contenido = render_template_string("""
    <div class="box">
        <h2>Precios automaticos del catalogo</h2>

        <table class="table">
            <tr><th>Paginas</th><th>Precio</th></tr>
            <tr><td>1 a 200</td><td>$2.000</td></tr>
            <tr><td>201 a 400</td><td>$3.000</td></tr>
            <tr><td>401 a 700</td><td>$4.000</td></tr>
            <tr><td>701 a 1.000</td><td>$5.000</td></tr>
            <tr><td>1.001 en adelante</td><td>$6.000</td></tr>
            <tr><td>Novedades</td><td>Precio manual</td></tr>
        </table>

        <p>Los precios existentes seran respetados.</p>
        <p>Se analizaran hasta 25 libros por operacion.</p>\n        <p>Las propuestas tienen una vigencia de 30 minutos.</p>\n        <p>Cada sesion conserva su propia propuesta.</p>

        <form method="post">
            <input type="hidden" name="csrf" value="{{ csrf }}">

            <button name="accion" value="analizar">
                ANALIZAR CATALOGO
            </button>

            <button name="accion" value="reintentar">
                REINTENTAR ARCHIVOS
            </button>
        </form>
    </div>

    {% if mensaje %}
        <div class="box">{{ mensaje }}</div>
    {% endif %}

    {% if error %}
        <div class="box">{{ error }}</div>
    {% endif %}

    {% if resultado %}
    <div class="box">
        <h2>Vista previa de precios</h2>

        <p>Analizados: {{ resultado.analizados }}</p>
        <p>Precios existentes: {{ resultado.con_precio }}</p>
        <p>Novedades excluidas: {{ resultado.novedades }}</p>
        <p>Pendientes: {{ resultado.pendientes }}</p>
        <p>Errores: {{ resultado.errores|length }}</p>

        {% if resultado.propuestas %}
        <div class="tablewrap">
        <table class="table">
            <tr>
                <th>Libro</th>
                <th>Paginas</th>
                <th>Precio sugerido</th>
            </tr>

            {% for libro in resultado.propuestas %}
            <tr>
                <td>{{ libro.nombre }}</td>
                <td>{{ libro.paginas }}</td>
                <td>{{ libro.precio|precio }}</td>
            </tr>
            {% endfor %}
        </table>
        </div>

        <form method="post">
            <input type="hidden" name="csrf" value="{{ csrf }}">
            <input type="hidden" name="lote" value="{{ lote.id }}">

            <button name="accion" value="confirmar">
                CONFIRMAR PRECIOS
            </button>
        </form>

        {% else %}
            <p>No hay precios nuevos para confirmar.</p>
        {% endif %}

        {% if resultado.errores %}
            <h3>Archivos pendientes de revision</h3>
            {% for nombre in resultado.errores %}
                <p>{{ nombre }}</p>
            {% endfor %}
        {% endif %}
    </div>
    {% endif %}

    <p>
        <a class="button" href="{{ url_for('panel_precios') }}">
            PRECIOS MANUALES
        </a>
        <a class="button" href="{{ url_for('admin_novedades') }}">
            NOVEDADES
        </a>
    </p>
    """, csrf=csrf, resultado=resultado,
         lote=lote, mensaje=mensaje, error=error)

    respuesta = make_response(
        mostrar_panel(
            "Precios automaticos",
            "Analisis y confirmacion de precios",
            "precios_auto",
            contenido
        )
    )

    respuesta.status_code = estado

    respuesta.headers["Cache-Control"] = "no-store"

    respuesta.headers["Referrer-Policy"] = "no-referrer"

    return respuesta


@app.route("/admin/panel/ventas")
def panel_ventas():
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    pedidos, pagados, total = estadisticas_pedidos()
    contenido = render_template_string("""<div class="cards"><div class="card">Pedidos registrados<div class="number">{{ pedidos|length }}</div></div><div class="card">Pedidos pagados, enviados o entregados<div class="number">{{ pagados|length }}</div></div><div class="card">Importe registrado<div class="number">{{ total|precio }}</div></div></div>
    <div class="box"><h2>Últimos pedidos</h2><div class="tablewrap"><table class="table"><tr><th>N.º</th><th>Fecha</th><th>Estado</th><th>Total</th><th>Acción</th></tr>
    {% for p in pedidos[:30] %}<tr><td>{{ p.id }}</td><td>{{ p.creado }}</td><td><span class="badge">{{ p.estado_pago if p.estado_pago is defined and p.estado_pago|lower == \x27cancelado\x27 else p.estado }}</span>{% if p.get("es_prueba") %} 🧪 Prueba{% endif %}</td><td>{{ p.total|precio }}</td><td><a href="{{ url_for('admin_detalle_pedido', pedido_id=p.id) }}">Ver pedido</a></td></tr>{% endfor %}</table></div>
    <p class="muted">Los importes se basan en los estados guardados manualmente, no en pagos bancarios confirmados automáticamente.</p></div>""", pedidos=pedidos,pagados=pagados,total=total)
    return mostrar_panel("📊 Ventas", "Resumen de pedidos e importes registrados", "ventas", contenido)


@app.route("/admin/panel/configuracion")
def panel_configuracion():
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    contenido = render_template_string("""<div class="box"><h2>Archivos de la tienda</h2>
    <p>Los datos de la tienda se guardan en PostgreSQL, según DATABASE_URL.</p>
    <p>Realizá respaldos de la base de datos y conservá las credenciales por separado. respaldo.py exporta documentos; no sustituye un respaldo completo de PostgreSQL.</p>
    <p>Configurá TINTA_ALMA_ADMIN_PASSWORD para cambiar la contraseña. No compartas credenciales ni token.json.</p>
    <p>Usá una base independiente para pruebas locales. En Render, verificá la configuración antes de publicar.</p>
    <p><a href="/admin/club">Administrar Club</a></p>
    <form method="post" action="{{ url_for('packs_logout') }}" style="display:inline-block;margin:0"><input type="hidden" name="csrf" value="{{ session.get('csrf_admin_general', '') }}"><button type="submit">Cerrar sesión</button></form></div>""")
    return mostrar_panel("⚙️ Configuración", "Información y mantenimiento de tu tienda", "configuracion", contenido)



@app.route("/admin/ventas")
def admin_ventas():
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    pedidos = cargar_pedidos()
    pagados = [p for p in pedidos if p.get("estado_pago") == "Pagado" or ("estado_pago" not in p and p.get("estado") == "Pagado")]
    total = sum(float(p.get("total", 0)) for p in pagados)
    contenido = render_template_string("""
    <div class="box"><h2>📊 Resumen de ventas</h2>
    <p>Pedidos registrados: <strong>{{ cantidad }}</strong></p>
    <p>Pedidos pagados: <strong>{{ pagados }}</strong></p>
    <p>Total cobrado: <strong>{{ total }}</strong></p>
    <p class="muted">Los pedidos antiguos marcados como Pagado se incluyen en el resumen. Las transferencias no se verifican automáticamente.</p>
    <p><a class="button" href="{{ url_for('admin_pedidos') }}">📦 Ver pedidos y registrar pagos</a></p></div>
    """, cantidad=len(pedidos), pagados=len(pagados), total=precio_formateado(total))
    return mostrar_panel("💰 Ventas y pagos", "Control de cobros confirmados", "ventas", contenido)

# ===================== IMPORTAR PACKS DESDE DRIVE =====================
# La conexión es de solo lectura: se guarda una referencia a la carpeta.
def carpetas_drive_para_packs():
    servicio = get_drive()
    resultado = []
    pendientes = [(FOLDER_ID, 0)]
    visitadas = set()
    # Permite localizar packs en subcarpetas, con un límite de seguridad.
    while pendientes and len(visitadas) < 300:
        carpeta, nivel = pendientes.pop(0)
        if carpeta in visitadas:
            continue
        visitadas.add(carpeta)
        token = None
        while True:
            respuesta = servicio.files().list(
                q=f"'{carpeta}' in parents and trashed = false and mimeType = 'application/vnd.google-apps.folder'",
                fields="nextPageToken,files(id,name)", pageSize=100,
                pageToken=token, orderBy="name").execute()
            for elemento in respuesta.get("files", []):
                resultado.append(elemento)
                if nivel < 4:
                    pendientes.append((elemento["id"], nivel + 1))
            token = respuesta.get("nextPageToken")
            if not token:
                break
    return resultado


def contar_pdfs_carpeta(servicio, folder_id):
    if not pertenece_catalogo(servicio, folder_id, FOLDER_ID):
        raise ValueError('Carpeta fuera del catalogo')
    cantidad = 0
    token = None
    while True:
        respuesta = servicio.files().list(
            q=f"'{folder_id}' in parents and trashed = false and mimeType = 'application/pdf'",
            fields="nextPageToken,files(id)", pageSize=1000,
            pageToken=token).execute()
        cantidad += len(respuesta.get("files", []))
        token = respuesta.get("nextPageToken")
        if not token:
            return cantidad


@app.route("/admin/packs/importar-drive", methods=["GET", "POST"])
def packs_importar_drive():
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    if request.method == "POST":
        exigir_csrf_general("csrf_admin_general")
    existentes = cargar_packs()
    ids_importados = {p.get("drive_folder_id") for p in existentes if p.get("drive_folder_id")}
    if request.method == "POST":
        folder_id = request.form.get("folder_id", "").strip()
        nombre = request.form.get("nombre", "").strip()[:120]
        descripcion = request.form.get("descripcion", "").strip()[:2000]
        try:
            precio = float(request.form.get("precio", ""))
            if not nombre or not folder_id or not (0 <= precio < 1000000000):
                raise ValueError()
            if folder_id in ids_importados:
                flash("Esta carpeta ya fue importada. No se creó un duplicado.")
                return redirect(url_for("packs_importar_drive"))
            servicio = get_drive()
            if not pertenece_catalogo(servicio, folder_id, FOLDER_ID):
                raise ValueError('Carpeta fuera del catalogo')
            carpeta = servicio.files().get(fileId=folder_id, fields="id,name,mimeType").execute()
            if carpeta.get("mimeType") != "application/vnd.google-apps.folder":
                raise ValueError("El elemento no es una carpeta")
            # Solo permitimos carpetas descubiertas dentro de la biblioteca configurada.
            permitidas = {c["id"] for c in carpetas_drive_para_packs()}
            if folder_id not in permitidas:
                raise ValueError("La carpeta no pertenece a la biblioteca configurada")
            cantidad = contar_pdfs_carpeta(servicio, folder_id)
            if cantidad == 0:
                flash("La carpeta no contiene PDF directamente. No se importó.")
                return redirect(url_for("packs_importar_drive"))
            existentes.append({"id": secrets.token_hex(8), "nombre": nombre,
                               "descripcion": descripcion, "precio": precio,
                               "foto": "", "drive_folder_id": folder_id})
            guardar_packs(existentes)
            flash(f"Pack importado: {nombre} ({cantidad} PDF). Los archivos de Drive no se modificaron.")
            return redirect(url_for("packs_admin"))
        except (ValueError, TypeError) as exc:
            flash("Revisá los datos del pack. " + str(exc))
        except Exception as exc:
            flash("No se pudo importar la carpeta: " + str(exc))
        return redirect(url_for("packs_importar_drive"))
    try:
        carpetas = carpetas_drive_para_packs()
        error = None
    except Exception as exc:
        carpetas = []
        error = "No se pudieron consultar las carpetas de Google Drive: " + str(exc)
    contenido = render_template_string("""
    <div class="box"><h2>☁️ Importar un pack desde Google Drive</h2>
    <p>Seleccioná una carpeta que contenga los PDF del pack. Se guardará una referencia en <b>packs.json</b>; no se copiarán ni modificarán los archivos de Drive.</p>
    {% if error %}<p class="notice">{{ error }}</p>{% endif %}
    {% if carpetas %}<form method="post"><input type="hidden" name="csrf" value="{{ obtener_csrf_general('csrf_admin_general') }}">
      <p><label>Carpeta de Drive<br><select name="folder_id" id="carpeta" required style="width:100%;max-width:620px" onchange="document.getElementById('nombre').value=this.options[this.selectedIndex].dataset.nombre || ''">
      <option value="">Elegí una carpeta...</option>
      {% for c in carpetas %}<option value="{{ c.id }}" data-nombre="{{ c.name }}" {% if c.id in ids_importados %}disabled{% endif %}>{{ c.name }}{% if c.id in ids_importados %} (ya importada){% endif %}</option>{% endfor %}
      </select></label></p>
      <p><label>Nombre del pack<br><input id="nombre" name="nombre" maxlength="120" required style="width:100%;max-width:620px"></label></p>
      <p><label>Precio<br><input name="precio" type="number" min="0" step="0.01" required></label></p>
      <p><label>Descripción (opcional)<br><textarea name="descripcion" maxlength="2000" rows="4" style="width:100%;max-width:620px;padding:10px;border-radius:8px"></textarea></label></p>
      <button type="submit">🎁 Importar pack</button>
    </form>{% else %}<p>No se encontraron carpetas para importar.</p>{% endif %}
    <p class="muted">Solo se importan carpetas con archivos PDF directamente dentro. Si una carpeta contiene otras subcarpetas, elegí la carpeta que tenga los PDF.</p>
    <p><a class="button" href="{{ url_for('packs_admin') }}">← Volver a administrar packs</a></p></div>
    """, carpetas=carpetas, ids_importados=ids_importados, error=error)
    return mostrar_panel("☁️ Importar packs", "Convertí tus carpetas de Drive en packs de la tienda", "importar", contenido)




# ===================== TINTA Y ALMA 2.1: FINANZAS =====================
# Archivo independiente: nunca se alteran los JSON existentes de la tienda.
GASTOS_FILE = os.path.join(BASE_DIR, "gastos.json")
CATEGORIAS_GASTOS = ("Publicidad", "Compras", "Servicios", "Otros")


def cargar_gastos():
    return load_document("gastos", [])


def guardar_gastos(gastos):
    save_document("gastos", gastos)


def fecha_pedido(pedido):
    from datetime import datetime
    try:
        return datetime.strptime(pedido.get("creado", ""), "%d/%m/%Y %H:%M").strftime("%Y-%m")
    except (ValueError, TypeError):
        return ""


def pago_confirmado(pedido):
    # Estado explícito tiene prioridad. Para pedidos antiguos sin estado_pago,
    # se reconoce el estado de pedido que históricamente representaba cobro.
    pago = str(pedido.get("estado_pago", "")).casefold()
    if pago:
        return pago == "pagado"
    return str(pedido.get("estado", "")).casefold() in ("pagado", "enviado", "entregado")


def es_prueba(pedido):
    return bool(pedido.get("es_prueba", False))


def resumen_financiero(mes=""):
    pedidos = [p for p in cargar_pedidos() if not es_prueba(p) and (not mes or fecha_pedido(p) == mes)]
    gastos = [g for g in cargar_gastos() if not mes or str(g.get("fecha", ""))[:7] == mes]
    cobrados = [p for p in pedidos if pago_confirmado(p)]
    pendientes = [p for p in pedidos if not pago_confirmado(p) and str(p.get("estado_pago", "")).casefold() != "cancelado"]
    ingresos = sum(float(p.get("total") or 0) for p in cobrados)
    egresos = sum(float(g.get("importe") or 0) for g in gastos)
    por_medio = {}
    for p in cobrados:
        medio = p.get("medio_pago") or "Sin registrar"
        por_medio[medio] = por_medio.get(medio, 0) + float(p.get("total") or 0)
    cantidades = {}
    for p in cobrados:
        for producto in p.get("productos", []):
            nombre = producto.get("nombre", "Producto")
            cantidades[nombre] = cantidades.get(nombre, 0) + int(producto.get("cantidad", 0))
    return dict(pedidos=pedidos, cobrados=cobrados, pendientes=pendientes, gastos=gastos,
                ingresos=ingresos, egresos=egresos, resultado=ingresos-egresos,
                por_medio=por_medio, cantidades=cantidades,
                pendiente_total=sum(float(p.get("total") or 0) for p in pendientes),
                ventas_total=sum(float(p.get("total") or 0) for p in pedidos))


def validar_mes(mes):
    from datetime import datetime
    if not mes:
        return ""
    try:
        datetime.strptime(mes, "%Y-%m")
    except ValueError:
        return None
    return mes if len(mes) == 7 else None


@app.route("/admin/avanzado")
def panel_avanzado():
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    from datetime import date
    mes = validar_mes(request.args.get("mes", date.today().strftime("%Y-%m")))
    if mes is None:
        return "Mes inválido", 400
    d = resumen_financiero(mes)
    contenido = render_template_string("""
    <form class="search" method="get"><label>Mes <input type="month" name="mes" value="{{ mes }}"></label><button>Consultar</button>
    <a class="button" href="{{ url_for('panel_avanzado', mes='') }}">Todos los meses</a></form>
    <div class="cards">
    <div class="card">Ventas registradas<div class="number">{{ d.ventas_total|precio }}</div></div>
    <div class="card">Dinero cobrado<div class="number">{{ d.ingresos|precio }}</div></div>
    <div class="card">Pendiente de cobro<div class="number">{{ d.pendiente_total|precio }}</div></div>
    <div class="card">Gastos<div class="number">{{ d.egresos|precio }}</div></div>
    <div class="card">Resultado (cobros − gastos)<div class="number">{{ d.resultado|precio }}</div></div></div>
    <div class="actions"><a class="button" href="{{ url_for('panel_gastos') }}">💸 Cargar gastos</a>
    <a class="button" href="{{ url_for('descargar_informe', formato='pdf', mes=mes) }}">📄 Descargar PDF</a>
    <a class="button" href="{{ url_for('descargar_informe', formato='xlsx', mes=mes) }}">📊 Descargar Excel</a></div>
    <div class="box"><h2>📊 Cobros por medio de pago</h2>
    {% if d.por_medio %}{% set maximo = d.por_medio.values()|max %}{% for medio, importe in d.por_medio.items() %}
    <p>{{ medio }} — {{ importe|precio }}</p><div style="height:20px;background:#503449;border-radius:8px"><div style="width:{{ (importe/maximo*100)|round|int if maximo else 0 }}%;height:20px;background:#e9b2c7;border-radius:8px"></div></div>
    {% endfor %}{% else %}<p>No hay cobros confirmados en el período.</p>{% endif %}</div>
    <div class="box"><h2>📚 Productos vendidos (pedidos cobrados)</h2>
    {% for nombre, cantidad in d.cantidades.items() %}<p>{{ nombre }}: {{ cantidad }}</p>{% else %}<p>Sin productos vendidos.</p>{% endfor %}</div>
    <p class="muted">El resultado es cobros menos gastos registrados; no equivale necesariamente a la ganancia contable o fiscal. Los pedidos de prueba marcados como tales se excluyen. La fecha de cobro no se registra históricamente: los cobros se agrupan por fecha del pedido.</p>
    """, d=d, mes=mes)
    return mostrar_panel("📈 Ventas y ganancias", "Informe financiero por período", "avanzado", contenido)


@app.route("/admin/gastos", methods=["GET", "POST"])
def panel_gastos():
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    if request.method == "POST":
        exigir_csrf_general("csrf_admin_general")
    from datetime import date, datetime
    gastos = cargar_gastos()
    editar_id = request.args.get("editar", "")
    edicion = next((g for g in gastos if g.get("id") == editar_id), None)
    if request.method == "POST":
        accion = request.form.get("accion", "guardar")
        id_gasto = request.form.get("id", "")
        actual = next((g for g in gastos if g.get("id") == id_gasto), None)
        if accion == "eliminar":
            if not actual:
                return "Gasto no encontrado", 404
            guardar_gastos([g for g in gastos if g.get("id") != id_gasto])
            flash("Gasto eliminado.")
            return redirect(url_for("panel_gastos"))
        fecha = request.form.get("fecha", "")
        concepto = request.form.get("concepto", "").strip()[:180]
        categoria = request.form.get("categoria", "")
        try:
            datetime.strptime(fecha, "%Y-%m-%d")
            importe = float(request.form.get("importe", ""))
            if not (0 < importe < 100000000000) or categoria not in CATEGORIAS_GASTOS or not concepto:
                raise ValueError
        except (ValueError, TypeError):
            flash("Revisá fecha, concepto, categoría e importe mayor que cero.")
            return redirect(url_for("panel_gastos"))
        if id_gasto and not actual:
            return "Gasto no encontrado", 404
        if actual:
            actual.update(fecha=fecha, concepto=concepto, categoria=categoria, importe=importe)
        else:
            gastos.append(dict(id=secrets.token_hex(8), fecha=fecha, concepto=concepto,
                               categoria=categoria, importe=importe))
        guardar_gastos(gastos)
        flash("Gasto guardado correctamente.")
        return redirect(url_for("panel_gastos"))
    contenido = render_template_string("""
    <div class="box"><h2>{{ '✏️ Modificar gasto' if e else '➕ Registrar gasto' }}</h2>
    <form method="post"><input type="hidden" name="csrf" value="{{ obtener_csrf_general('csrf_admin_general') }}"><input type="hidden" name="id" value="{{ e.id if e else '' }}">
    <p>Fecha <input type="date" name="fecha" value="{{ e.fecha if e else hoy }}" required></p>
    <p>Concepto <input name="concepto" maxlength="180" value="{{ e.concepto if e else '' }}" required></p>
    <p>Categoría <select name="categoria">{% for c in categorias %}<option value="{{ c }}" {% if e and e.categoria == c %}selected{% endif %}>{{ c }}</option>{% endfor %}</select></p>
    <p>Importe $ <input type="number" min="0.01" step="0.01" name="importe" value="{{ e.importe if e else '' }}" required></p>
    <button>💾 Guardar gasto</button>{% if e %}<a class="button" href="{{ url_for('panel_gastos') }}">Cancelar edición</a>{% endif %}</form></div>
    <div class="box"><h2>Gastos registrados</h2><div class="tablewrap"><table class="table"><tr><th>Fecha</th><th>Concepto</th><th>Categoría</th><th>Importe</th><th>Acciones</th></tr>
    {% for g in gastos %}<tr><td>{{ g.fecha }}</td><td>{{ g.concepto }}</td><td>{{ g.categoria }}</td><td>{{ g.importe|precio }}</td>
    <td><a href="{{ url_for('panel_gastos', editar=g.id) }}">Editar</a>
    <form method="post" style="display:inline" onsubmit="return confirm('¿Eliminar este gasto?')"><input type="hidden" name="csrf" value="{{ obtener_csrf_general('csrf_admin_general') }}"><input type="hidden" name="accion" value="eliminar"><input type="hidden" name="id" value="{{ g.id }}"><button>Eliminar</button></form></td></tr>
    {% else %}<tr><td colspan="5">Todavía no hay gastos.</td></tr>{% endfor %}</table></div></div>
    """, e=edicion, hoy=date.today().isoformat(), categorias=CATEGORIAS_GASTOS,
        gastos=sorted(gastos, key=lambda x: x.get("fecha", ""), reverse=True))
    return mostrar_panel("💸 Gastos", "Registro manual por categorías", "gastos", contenido)


@app.route("/admin/informe/<formato>")
def descargar_informe(formato):
    if not admin_requerido():
        return redirect(url_for("packs_login"))
    mes = validar_mes(request.args.get("mes", ""))
    if mes is None or formato not in ("pdf", "xlsx"):
        return "Informe inválido", 400
    from flask import send_file
    from datetime import datetime
    datos = resumen_financiero(mes)
    titulo = "Tinta y Alma - Informe " + (mes or "general")
    filas = [("Ventas registradas", datos["ventas_total"]), ("Dinero cobrado", datos["ingresos"]),
             ("Pendiente de cobro", datos["pendiente_total"]), ("Gastos", datos["egresos"]),
             ("Resultado", datos["resultado"])]
    salida = io.BytesIO()
    if formato == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        libro = Workbook()
        hoja = libro.active
        hoja.title = "Resumen"
        hoja.append([titulo])
        hoja.append(["Concepto", "Importe ARS"])
        for nombre, importe in filas:
            hoja.append([nombre, importe])
        hoja.append([])
        hoja.append(["Cobros por medio", "Importe ARS"])
        for medio, importe in datos["por_medio"].items():
            hoja.append([medio, importe])
        for fila in hoja:
            for celda in fila:
                if celda.column == 2 and isinstance(celda.value, (float, int)):
                    celda.number_format = '#,##0.00'
        for celda in hoja[2]:
            celda.font = Font(bold=True, color="FFFFFF")
            celda.fill = PatternFill("solid", fgColor="713C5D")
        hoja.column_dimensions["A"].width = 42
        hoja.column_dimensions["B"].width = 20
        hoja2 = libro.create_sheet("Pedidos")
        hoja2.append(["ID", "Fecha", "Cliente", "Medio", "Estado de pago", "Importe ARS"])
        for p in datos["pedidos"]:
            hoja2.append([p.get("id", ""), p.get("creado", ""), p.get("nombre", ""),
                          p.get("medio_pago", ""), p.get("estado_pago", p.get("estado", "")), float(p.get("total") or 0)])
        for col, ancho in zip("ABCDEF", (16, 24, 30, 28, 25, 20)):
            hoja2.column_dimensions[col].width = ancho
        hoja3 = libro.create_sheet("Gastos")
        hoja3.append(["Fecha", "Concepto", "Categoría", "Importe ARS"])
        for g in datos["gastos"]:
            hoja3.append([g.get("fecha"), g.get("concepto"), g.get("categoria"), float(g.get("importe") or 0)])
        for col, ancho in zip("ABCD", (18, 42, 22, 20)):
            hoja3.column_dimensions[col].width = ancho
        libro.save(salida)
        tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.pagesizes import A4
        documento = SimpleDocTemplate(salida, pagesize=A4)
        estilos = getSampleStyleSheet()
        contenido = [Paragraph(titulo, estilos["Title"]), Spacer(1, 18)]
        tabla = Table([["Concepto", "Importe ARS"]] + [[n, precio_formateado(v)] for n, v in filas], colWidths=[300, 140])
        tabla.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#713C5D")),
                                   ("TEXTCOLOR", (0,0), (-1,0), colors.white),
                                   ("GRID", (0,0), (-1,-1), .4, colors.grey),
                                   ("PADDING", (0,0), (-1,-1), 9)]))
        contenido.append(tabla)
        contenido.extend([Spacer(1, 22), Paragraph("Cobros por medio de pago", estilos["Heading2"])])
        for medio, importe in datos["por_medio"].items():
            contenido.append(Paragraph(medio + ": " + precio_formateado(importe), estilos["Normal"]))
        contenido.extend([Spacer(1, 18), Paragraph("Gastos", estilos["Heading2"])])
        for gasto in datos["gastos"]:
            from xml.sax.saxutils import escape
            contenido.append(Paragraph(escape(str(gasto.get("fecha", "")) + " - " + str(gasto.get("concepto", ""))) +
                                      " - " + precio_formateado(gasto.get("importe")), estilos["Normal"]))
        contenido.append(Spacer(1, 16))
        contenido.append(Paragraph("Resultado = cobros confirmados menos gastos registrados. Los cobros se agrupan por fecha del pedido.", estilos["Normal"]))
        documento.build(contenido)
        tipo = "application/pdf"
    salida.seek(0)
    return send_file(salida, mimetype=tipo, as_attachment=True,
                     download_name="tinta_y_alma_informe_{}.{}".format(mes or "general", formato))



# ===================== ENTREGA PRIVADA (PRUEBA LOCAL) =====================
def _buscar_pedido_token(token):
    return next((p for p in cargar_pedidos() if p.get("token_descarga") and secrets.compare_digest(p["token_descarga"], token)), None)


def _vence_pedido(pedido):
    try:
        return datetime.fromisoformat(pedido["descarga_vence_en"])
    except (ValueError, KeyError, TypeError):
        return datetime.min.replace(tzinfo=timezone.utc)


@app.route("/entrega/<token>")
def entrega_pedido(token):
    pedido = _buscar_pedido_token(token)
    if not pedido or pedido.get("estado_pago") != "Pagado":
        abort(404)
    vencido = datetime.now(timezone.utc) >= _vence_pedido(pedido)
    libros = [x for x in pedido.get("productos", []) if x.get("drive_id")]
    csrf = URLSafeSerializer(app.secret_key, salt="recepcion").dumps(token)
    ayuda = enlace_asistencia_entrega(pedido)
    libros = [
        dict(libro, enlace_ayuda=enlace_asistencia_entrega(pedido, libro))
        for libro in libros
    ]
    return render_template_string("""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><title>Entrega | Tinta y Alma</title><style>body{background:#110e15;color:#fff0f8;font:17px Arial,sans-serif;max-width:750px;margin:50px auto;padding:20px}main{background:#291e2c;border:1px solid #845875;padding:25px;border-radius:20px}h1{color:#f3bdd7}a,button{color:white;background:#a45c82;padding:12px;border-radius:9px;display:inline-block;margin:8px 0;border:0;text-decoration:none;cursor:pointer}*{box-sizing:border-box}body{margin:24px auto;line-height:1.55;background:#080608}main{background:#21151d}h1,h2{color:#e8c77d}a,button{font:inherit;font-weight:bold;max-width:100%;overflow-wrap:anywhere}.seguimiento{border:1px solid #80546d;padding:16px;border-radius:14px;margin:18px 0}.verde{color:#a7e6b8}.amarillo{color:#f3d58b}.rojo{color:#ffb0b8}form{margin:8px 0}@media(max-width:600px){main{padding:16px}button{width:100%}}</style><main><h1>📚 Tu pedido de Tinta y Alma</h1><p>Pedido {{ p.id }} · {{ p.nombre }}</p><section class="seguimiento"><h2>Seguimiento de tu compra</h2><p class="verde">✓ Pedido registrado · Pago confirmado</p><p class="{{ 'verde' if p.get('recepcion_cliente') == 'Confirmada' else 'rojo' if p.get('recepcion_cliente') == 'Problema informado' else 'amarillo' }}">Recepción: {{ p.get('recepcion_cliente','Pendiente de confirmación') }}</p></section><h2 id="libros">📚 Acceder a mis libros</h2>{% if vencido %}<p>⏳ El enlace venció.</p>{% if p.get('renovaciones_usadas',0) < 1 %}<form method="post" action="{{ url_for('renovar_entrega',token=token) }}"><input type="hidden" name="csrf" value="{{ csrf }}"><button>🔄 Renovar una vez por 48 horas</button></form>{% else %}<p>La renovación gratuita ya fue utilizada.</p>{% endif %}{% for libro in libros %}<p>📖 {{ libro.nombre }}<br><a href="{{ libro.enlace_ayuda }}" style="background:#128C4A;color:white" rel="noreferrer noopener" target="_blank">💬 NECESITO AYUDA CON ESTE LIBRO</a></p>{% endfor %}{% else %}<p>🔐 Descarga disponible hasta {{ p.descarga_vence_en|fecha_argentina }}.</p>{% for libro in libros %}<p>📖 {{ libro.nombre }}<br><a href="{{ url_for('descargar_libro',token=token,drive_id=libro.drive_id) }}">📥 DESCARGAR LIBRO PDF</a><br><a href="{{ libro.enlace_ayuda }}" style="background:#128C4A;color:white" rel="noreferrer noopener" target="_blank">💬 NECESITO AYUDA CON ESTE LIBRO</a></p>{% endfor %}{% if not libros %}<p>Este pedido no contiene libros individuales con identificador de descarga. Los packs o pedidos antiguos requieren preparación manual.</p>{% endif %}{% endif %}<section class="seguimiento"><h2>Confirmación de entrega</h2>{% if p.get('recepcion_cliente') != 'Confirmada' %}<form method="post" action="{{ url_for('registrar_recepcion',token=token) }}"><input type="hidden" name="csrf" value="{{ csrf }}"><button name="accion" value="confirmar" style="background:#276b48" onclick="return confirm('¿Recibiste todos los libros de tu pedido?')">✅ Recibí todos mis libros</button></form>{% else %}<p class="verde">Gracias por confirmar la recepción.</p>{% endif %}<form method="post" action="{{ url_for('registrar_recepcion',token=token) }}"><input type="hidden" name="csrf" value="{{ csrf }}"><button name="accion" value="problema" style="background:#873c50">⚠️ Tengo un problema con la descarga</button></form><section class="seguimiento"><h2>Asistencia al cliente</h2><p>Si no podés descargar un libro, abrir un PDF o necesitás ayuda con tu pedido, comunicate directamente con nosotros.</p><a href="{{ ayuda }}" style="background:#128C4A;color:white" rel="noreferrer noopener" target="_blank">💬 CONTACTAR POR WHATSAPP</a><p><small>Atención personalizada de Tinta y Alma.</small></p></section><details><summary>🧾 Ver comprobante de compra</summary><p>Pedido {{ p.id }} · {{ p.creado }}</p>{% for producto in p.productos %}<p>{{ producto.nombre }} × {{ producto.cantidad }} — {{ producto.subtotal|precio }}</p>{% endfor %}<p>Total: {{ p.total|precio }} · Pago confirmado</p><p>Medio: {{ p.medio_pago }}</p><small>Comprobante interno, no factura fiscal.</small></details></section></main></html>""", p=pedido, token=token, vencido=vencido, libros=libros, csrf=csrf, ayuda=ayuda)


@app.route("/entrega/<token>/recepcion", methods=["POST"])
def registrar_recepcion(token):
    try:
        firmado = URLSafeSerializer(app.secret_key, salt="recepcion").loads(request.form.get("csrf", ""))
        if firmado != token:
            abort(403)
    except BadSignature:
        abort(403)
    pedidos = cargar_pedidos()
    pedido = next((p for p in pedidos if p.get("token_descarga") and secrets.compare_digest(p["token_descarga"], token)), None)
    if not pedido or pedido.get("estado_pago") != "Pagado":
        abort(404)
    pedido_original = deepcopy(pedido)
    accion = request.form.get("accion")
    if accion not in ("confirmar", "problema"):
        abort(400)
    estado = "Confirmada" if accion == "confirmar" else "Problema informado"
    if pedido.get("recepcion_cliente") != estado:
        pedido["recepcion_cliente"] = estado
        pedido["recepcion_actualizada_en"] = datetime.now(timezone.utc).isoformat()
        if accion == "confirmar":
            pedido["recepcion_confirmada_en"] = pedido["recepcion_actualizada_en"]
            pedido["estado"] = "Entregado"
        else:
            pedido["problema_entrega_en"] = pedido["recepcion_actualizada_en"]
        try:
            guardar_pedido_seguro(pedido_original, pedido, "recepcion")
        except ValueError:
            abort(409)
    return redirect(url_for("entrega_pedido", token=token))


@app.route("/entrega/<token>/renovar", methods=["POST"])
def renovar_entrega(token):
    try:
        firmado = URLSafeSerializer(app.secret_key, salt="recepcion").loads(request.form.get("csrf", ""))
        if firmado != token:
            abort(403)
    except BadSignature:
        abort(403)
    pedidos = cargar_pedidos()
    pedido = next((p for p in pedidos if p.get("token_descarga") and secrets.compare_digest(p["token_descarga"],token)),None)
    if not pedido or pedido.get("estado_pago") != "Pagado":
        abort(404)
    if pedido.get("renovaciones_usadas",0) >= 1:
        abort(403)
    if datetime.now(timezone.utc) < _vence_pedido(pedido):
        return redirect(url_for("entrega_pedido",token=token))
    pedido_original = deepcopy(pedido)
    pedido["renovaciones_usadas"] = 1
    pedido["descarga_vence_en"] = (datetime.now(timezone.utc)+timedelta(hours=48)).isoformat()
    try:
        guardar_pedido_seguro(pedido_original, pedido, "renovacion")
    except ValueError:
        abort(409)
    return redirect(url_for("entrega_pedido",token=token))



def error_descarga_asistencia(pedido, libro, token, mensaje, estado):
    ayuda = enlace_asistencia_entrega(pedido, libro)

    return render_template_string("""
    <!doctype html>
    <html lang="es">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <meta name="referrer" content="no-referrer">
        <title>Asistencia | Tinta y Alma</title>
        <style>
            *{box-sizing:border-box}
            body{
                background:#110e15;
                color:#fff0f8;
                font:17px Arial,sans-serif;
                max-width:700px;
                margin:40px auto;
                padding:20px;
                line-height:1.6
            }
            main{
                background:#291e2c;
                border:1px solid #845875;
                padding:25px;
                border-radius:20px
            }
            h1{color:#e8c77d}
            a{
                display:block;
                padding:14px;
                margin:14px 0;
                border-radius:10px;
                text-decoration:none;
                text-align:center;
                font-weight:bold;
                color:white
            }
            .whatsapp{background:#128C4A}
            .volver{background:#a45c82}
        </style>
    </head>
    <body>
        <main>
            <h1>Tinta y Alma</h1>
            <h2>¿Necesitás ayuda con tu descarga?</h2>

            <p>{{ mensaje }}</p>

            <p>Pedido: {{ pedido.id }}</p>
            <p>Libro: {{ libro.nombre.removeprefix('Libro: ') }}</p>

            <p>Comunicate directamente con nosotros
            para recibir asistencia personalizada.</p>

            <a class="whatsapp"
               href="{{ ayuda }}"
               target="_blank"
               rel="noreferrer noopener">
                CONTACTAR POR WHATSAPP
            </a>

            <a class="volver"
               href="{{ url_for('entrega_pedido', token=token) }}">
                VOLVER A MIS LIBROS
            </a>
        </main>
    </body>
    </html>
    """, pedido=pedido, libro=libro, token=token,
         mensaje=mensaje, ayuda=ayuda), estado, {
             "Cache-Control": "no-store",
             "Referrer-Policy": "no-referrer"
         }


@app.route("/entrega/<token>/pdf/<drive_id>")
def descargar_libro(token, drive_id):
    pedido = _buscar_pedido_token(token)

    if not pedido or pedido.get("estado_pago") != "Pagado":
        abort(403)

    libro = next(
        (p for p in pedido.get("productos", [])
         if p.get("drive_id") == drive_id),
        None
    )

    if libro is None:
        abort(403)

    if datetime.now(timezone.utc) >= _vence_pedido(pedido):
        return error_descarga_asistencia(
            pedido, libro, token,
            "El plazo de descarga de este libro ha vencido.",
            403
        )

    try:
        servicio = get_drive()
        if not pertenece_catalogo(servicio, drive_id, FOLDER_ID):
            return error_descarga_asistencia(
                pedido, libro, token,
                'El archivo PDF no esta disponible.', 404
            )

        archivo = servicio.files().get(
            fileId=drive_id,
            fields="id,name,mimeType"
        ).execute()

        if archivo.get("mimeType") != "application/pdf":
            return error_descarga_asistencia(
                pedido, libro, token,
                "El archivo PDF no esta disponible.",
                404
            )

        contenido = servicio.files().get_media(
            fileId=drive_id
        ).execute()

        return send_file(
            io.BytesIO(contenido),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=secure_filename(
                archivo.get("name", "libro.pdf")
            )
        )

    except Exception:
        return error_descarga_asistencia(
            pedido, libro, token,
            "No pudimos completar la descarga en este momento.",
            502
        )


@app.get('/admin/clientes')
def panel_clientes():
    if not admin_requerido():
        return redirect(url_for('packs_login'))
    q = request.args.get('q','').strip().casefold()
    clientes = [c for c in datos_clientes()['clientes'].values() if not q or q in (c['nombre']+' '+c['email']).casefold()]
    contenido = render_template_string('<form><input name="q" value="{{ q }}" placeholder="Nombre o correo"><button>Buscar</button></form>{% for c in clientes %}<div class="box"><a href="{{ url_for(\'panel_cliente\',cid=c.id) }}">N.º {{ c.numero }} · {{ c.nombre }}</a></div>{% else %}<p>Sin clientes registrados.</p>{% endfor %}', clientes=clientes,q=q)
    return mostrar_panel('Clientes','Cuentas registradas','clientes',contenido)

@app.get('/admin/clientes/<cid>')
def panel_cliente(cid):
    if not admin_requerido():
        return redirect(url_for('packs_login'))
    c = datos_clientes()['clientes'].get(cid)
    if not c: abort(404)
    pedidos = [p for p in cargar_pedidos() if p.get('cliente_id') == cid]
    contenido = render_template_string('<div class="box"><p>N.º {{ c.numero }} · {{ c.nombre }}</p><p>{{ c.email }} · {{ c.telefono }}</p><h2>Historial vinculado</h2>{% for p in pedidos %}<p>{{ p.id }} · {{ p.estado_pago if p.estado_pago is defined and p.estado_pago|lower == \x27cancelado\x27 else p.estado }} · {{ p.total|precio }}</p>{% else %}<p>Sin pedidos vinculados.</p>{% endfor %}</div>',c=c,pedidos=pedidos)
    return mostrar_panel('Ficha del cliente','Datos e historial','clientes',contenido)

NOVEDADES_HTML = '<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Novedades | Tinta y Alma</title><style>\n:root{--bg:#0d0b10;--panel:#1c1620;--panel2:#261c28;--rose:#f2bfd3;--muted:#d3c0ce;--line:#664458;--accent:#b56c93}\n*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 85% 0%,#301c30 0%,transparent 45%),var(--bg);color:#f9f4f7;font-family:Arial,Helvetica,sans-serif;line-height:1.5}\na{color:inherit;text-decoration:none}.shell{max-width:1240px;margin:auto;padding:0 22px}\nheader{border-bottom:1px solid #3b2939;background:#151019}.header-row{display:flex;align-items:center;justify-content:space-between;gap:20px;flex-wrap:wrap;padding:19px 0}\n.brand{font-family:Georgia,serif;font-size:29px;color:var(--rose);font-weight:bold;letter-spacing:1px}.brand small{display:block;font:12px Arial,sans-serif;color:var(--muted);letter-spacing:2px;text-transform:uppercase}\nnav{display:flex;gap:8px;flex-wrap:wrap}nav a{padding:10px 14px;border-radius:22px;color:#f2dce7}nav a:hover,nav a:first-child{background:#372237}\n.hero{margin:28px 0 20px;padding:43px 42px;border:1px solid #68435d;border-radius:24px;background:linear-gradient(115deg,#402238 0%,#221722 62%,#17141d 100%)}\n.kicker{color:#f4bdd2;font-size:12px;font-weight:bold;letter-spacing:3px;text-transform:uppercase}.hero h1{font:clamp(32px,5vw,57px) Georgia,serif;margin:10px 0 8px}.hero p{color:#e7d7e0;max-width:600px;font-size:17px;margin:0}\n.searchbar{display:flex;gap:10px;margin:22px 0 0;max-width:710px}.searchbar input{flex:1;min-width:0;padding:15px 19px;border:1px solid #9b728b;border-radius:14px;background:#fff;color:#241722;font-size:16px}.btn,button{display:inline-block;border:0;border-radius:13px;background:var(--accent);color:#fff;padding:12px 16px;font-weight:bold;cursor:pointer;font-size:14px}.btn:hover,button:hover{background:#bf759b}\n.section-head{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin:30px 0 15px}.section-head h2{font:27px Georgia,serif;color:#f4c9d9;margin:0}.subtle{color:var(--muted);font-size:14px}\n.categories{display:flex;gap:9px;flex-wrap:wrap;margin:15px 0 25px}.category{border:1px solid #79536d;background:#2b1e2b;padding:9px 13px;border-radius:30px;font-size:13px}.category.active{background:#b26b91;color:#fff;border-color:#e4a9c5}.tag{font-size:12px;color:#f2b9d4;margin-top:8px}.folders{display:flex;flex-wrap:wrap;gap:10px}.folder{background:#2c2030;border:1px solid #69465f;padding:12px 17px;border-radius:12px;color:#f6dbe7}.folder:hover{background:#483047}\n.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(185px,1fr));gap:18px}.book{min-width:0;background:var(--panel);border:1px solid #473044;border-radius:17px;padding:15px;display:flex;flex-direction:column;box-shadow:0 8px 25px #0003;transition:transform .2s,border-color .2s,box-shadow .2s}.book:hover{transform:translateY(-5px);border-color:#e0a0c1;box-shadow:0 14px 34px #0006}\n.cover-wrap{display:flex;align-items:center;justify-content:center;background:#302531;border-radius:11px;height:235px;overflow:hidden}.cover{max-width:100%;width:100%;height:100%;object-fit:contain}.missing{font-size:53px;color:#f0bfd1}\n.book-title{font-size:14px;font-weight:700;margin:13px 0 8px;overflow-wrap:anywhere;min-height:42px}.price{color:#f3b9d2;font-weight:bold;font-size:17px;margin:5px 0 10px}.pending{color:#c8b4c0;font-size:13px;margin:6px 0 12px}.book form{margin-top:auto}.book form button{width:100%;padding:11px 8px}.admin-price{margin-top:10px!important}.admin-price input{width:100%;padding:9px;border-radius:8px;border:1px solid #aa8ca0;margin:0 0 7px}\n.nuevo{align-self:flex-start;background:#b65b88;color:white;border:1px solid #e6c36a;border-radius:8px;padding:4px 9px;font-weight:bold;animation:brillo 3s infinite alternate}@keyframes brillo{to{box-shadow:0 0 9px #e6c36a}}@media(prefers-reduced-motion:reduce){.nuevo{animation:none}}.notice{background:#342233;border:1px solid #80516f;padding:16px;border-radius:12px}.pagination{display:flex;justify-content:center;align-items:center;gap:18px;flex-wrap:wrap;margin:34px 0 55px}.pagination a{background:#3a2637;border:1px solid #77506a;border-radius:12px;padding:10px 17px}.pagination a:hover{background:#58334e}\nfooter{border-top:1px solid #342535;padding:22px 0;color:#bba7b6;text-align:center;font-size:13px}\n@media(max-width:650px){.shell{padding:0 14px}.header-row{justify-content:center}.brand{text-align:center}nav{justify-content:center}.hero{padding:27px 20px}.searchbar{flex-direction:column}.grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.book{padding:10px}.cover-wrap{height:190px}.book-title{font-size:13px}nav a{padding:8px 10px}}\n</style><style>.grid{grid-template-columns:repeat(4,minmax(0,1fr))}@media(max-width:650px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}</style><main class="shell"><p><a href="/">← Catálogo</a></p><h1>✨ Novedades</h1>{% if error %}<p>{{ error }}</p>{% endif %}<div class="grid">{% for item in destacados %}<article class="book"><span class="nuevo">NUEVO</span><a href="/libro/{{ item.id }}"><div class="cover-wrap">{% if item.thumbnailLink %}<img class="cover" loading="lazy" src="{{ item.thumbnailLink }}" alt="Portada de {{ item.name }}">{% else %}<span class="missing">📖</span>{% endif %}</div><div class="book-title">{{ item.name }}</div><div class="tag">{{ item.categoria }}</div></a>{% if item.precio is not none %}<div class="price">{{ item.precio_texto }}</div><form method="post" action="/carrito/agregar/libro:{{ item.id }}"><input type="hidden" name="csrf" value="{{ obtener_csrf_general(\'csrf_carrito\') }}"><button type="submit" name="comprar_ahora" value="1" style="margin-bottom:6px;background:#b56c93;color:white;border:1px solid #e6c36a">Comprar ahora</button><button>🛒 Agregar al carrito</button></form>{% else %}<div class="pending">Próximamente</div>{% endif %}{% if admin_activo %}<form class="admin-price" method="post" action="/admin/precio-libro/{{ item.id }}"><input type="hidden" name="csrf_precios" value="{{ session.get(\'csrf_precios\', \'\') }}"><input type="hidden" name="nombre" value="{{ item.name }}"><input type="number" name="precio" min="0" step="0.01" placeholder="Precio" required><button>Guardar precio</button></form>{% endif %}</article>{% endfor %}</div></main></html>'

def obtener_novedades(solo_consulta=False):

    import actualizacion_catalogo
    import consulta_catalogo

    try:

        if solo_consulta:

            datos = consulta_catalogo.consultar(
                FOLDER_ID
            )

            if datos is None:

                return [], (
                    "Catalogo temporalmente no disponible. "
                    "Podes actualizarlo manualmente."
                )

            resultado = {
                "estado": "VIGENTE",
                "datos": datos
            }

        else:

            resultado = actualizacion_catalogo.actualizar(
                get_drive,
                FOLDER_ID
            )

        estado = resultado.get("estado")

        if estado == "ACTUALIZANDO":

            return [], (
                "Estamos actualizando nuestras novedades. "
                "Volvé a consultar en unos instantes."
            )

        if estado not in (
            "VIGENTE",
            "ACTUALIZADO"
        ):

            return [], (
                "Novedades temporalmente no disponibles."
            )

        datos = resultado.get("datos")

        if not isinstance(datos, dict):

            return [], (
                "Novedades temporalmente no disponibles."
            )

        precios = datos["precios"]

        meta = datos["datos"]

        libros = []

        for archivo in datos["novedades"]:

            identificador = archivo["id"]

            nombre = archivo["name"]

            m = meta.get(
                identificador,
                {}
            )

            precio = precios.get(
                identificador
            )

            libros.append(dict(

                id=identificador,

                name=(
                    m.get("titulo")
                    or titulo_y_autor(nombre)[0]
                ),

                categoria=(
                    m.get("categoria")
                    or clasificar_libro(nombre)
                ),

                thumbnailLink=archivo.get(
                    "thumbnailLink"
                ),

                creado=archivo.get(
                    "createdTime",
                    ""
                ),

                precio=precio,

                precio_texto=(
                    precio_formateado(precio)
                    if precio is not None
                    else ""
                )

            ))

        return libros, None

    except Exception:

        app.logger.warning(
            "Error consultando novedades compartidas"
        )

        return [], (
            "Novedades temporalmente no disponibles."
        )


@app.get('/novedades')
def pagina_novedades():
    libros, error = obtener_novedades()
    return render_template_string(NOVEDADES_HTML, destacados=libros, error=error, admin_activo=False)

@app.route('/admin/novedades', methods=['GET','POST'])
def admin_novedades():
    if not admin_requerido():
        return redirect(url_for("packs_login"))

    import math
    import gestion_novedades as gestion
    import acciones_novedades as acciones_seguras
    from storage import update_documents

    session.setdefault(
        "csrf_novedades", secrets.token_hex(32)
    )

    csrf = session["csrf_novedades"]

    if request.method == "POST":

        token = request.form.get("csrf", "")

        if (
            not isinstance(csrf, str)
            or not csrf
            or not csrf.isascii()
            or not token
            or not token.isascii()
            or not seguridad.validar_csrf(token, csrf)
        ):
            abort(400)

        try:

            if request.files:

                abort(400)

            accion = acciones_seguras.validar_accion(
                request.form
            )

        except ValueError:

            abort(400)

        if accion == "actualizar_catalogo_ahora":

            import actualizacion_catalogo

            try:

                resultado = actualizacion_catalogo.actualizar(
                    get_drive,
                    FOLDER_ID,
                    forzar=True
                )

                estado = resultado.get("estado")

                if estado in (
                    "ACTUALIZADO",
                    "VIGENTE"
                ):

                    datos = resultado.get("datos")

                    if not isinstance(datos, dict):

                        raise ValueError(
                            "Resultado incorrecto"
                        )

                    cantidad = len(
                        datos["libros"]
                    )

                    novedades = len(
                        datos["novedades"]
                    )

                    flash(
                        f"Catalogo actualizado correctamente. "
                        f"{cantidad} libros disponibles y "
                        f"{novedades} novedades."
                    )

                elif estado == "ACTUALIZANDO":

                    flash(
                        "Ya existe una actualizacion "
                        "del catalogo en curso."
                    )

                else:

                    flash(
                        "No se pudo actualizar el catalogo. "
                        "Intenta nuevamente mas tarde."
                    )

            except Exception:

                app.logger.warning(
                    "Error en actualizacion manual del catalogo"
                )

                flash(
                    "No se pudo actualizar el catalogo."
                )

            return redirect(
                url_for("admin_novedades", consulta="1"),
                code=303
            )

        if accion == "guardar_precio":

            fid = request.form["guardar_precio"]

            try:
                precio = float(
                    request.form.get("precio", "")
                )

                if (
                    not math.isfinite(precio)
                    or precio < 0.01
                    or precio >= 1000000000
                ):
                    raise ValueError('Precio no valido')

                nombre_libro_drive(fid)

                def guardar(docs):

                    if fid not in docs["novedades_v1"].get("activos", []):
                        raise ValueError()

                    docs["precios_libros"][fid] = precio

                    return docs

                update_documents(
                    {
                        "novedades_v1": {},
                        "precios_libros": {},
                    },
                    guardar,
                )

                flash("Precio guardado correctamente.")

            except Exception:
                flash("No se pudo guardar el precio.")

            return redirect(url_for("admin_novedades"))

        try:

            if accion == "guardar_configuracion":

                valores = request.form.getlist(
                    "automatico"
                )

                if valores not in ([], ["1"]):

                    abort(400)

                gestion.guardar_configuracion(
                    valores == ["1"]
                )

                flash(
                    "Configuracion guardada correctamente."
                )

            elif accion == "agregar_libro":

                identificador = request.form.get(
                    "agregar", ""
                ).strip()

                if not identificador:

                    raise ValueError(
                        "Ingresa el ID del libro."
                    )

                nombre_libro_drive(
                    identificador
                )

                gestion.agregar_libro(
                    FOLDER_ID,
                    identificador
                )

                flash(
                    "Libro incorporado a novedades."
                )

            elif accion == "quitar":

                identificador = request.form.get(
                    "quitar", ""
                )

                gestion.retirar_libro(
                    identificador
                )

                flash(
                    "Libro retirado de novedades."
                )

        except ValueError:

            flash(
                "No se pudo completar la operacion. "
                "Verifica el libro, los lugares disponibles "
                "y la vigencia del catalogo."
            )

        except Exception as error:

            from werkzeug.exceptions import HTTPException

            if isinstance(error, HTTPException):

                raise

            app.logger.warning(
                "Error gestionando novedades"
            )

            flash(
                "No se pudo completar la operacion."
            )

        return redirect(
            url_for("admin_novedades"),
            code=303
        )

    if request.args.get("consulta") == "1":

        libros, error = obtener_novedades(
            solo_consulta=True
        )

    else:

        libros, error = obtener_novedades()
    e = load_document("novedades_v1", {})

    contenido = render_template_string("""
    {% if error %}
        <p>{{ error }}</p>
    {% endif %}

    <div class="box">
        <h2>Actualizacion del catalogo</h2>

        <p>
            Actualiza los libros disponibles
            desde Google Drive sin esperar
            la renovacion automatica.
        </p>

        <form method="post">

            <input type="hidden"
                   name="csrf"
                   value="{{ csrf }}">

            <button type="submit"
                    name="actualizar_catalogo_ahora"
                    value="1">

                &#128260; ACTUALIZAR CATALOGO AHORA

            </button>

        </form>

    </div>

    <div class="box">

        <h2>Configuracion de novedades</h2>

        <form method="post">
            <input type="hidden" name="csrf" value="{{ csrf }}">

            <label>
                <input type="checkbox" name="automatico" value="1"
                {% if e.get('automatico', True) %}checked{% endif %}>
                Renovacion automatica
            </label>

            <button type="submit"
                    name="guardar_configuracion"
                    value="1">
                Guardar configuracion
            </button>

        </form>

    </div>

    <div class="box">

        <h2>Agregar libro a novedades</h2>

        <p>
            Capacidad maxima: 20 libros.
            Si no hay lugares disponibles,
            retira primero una novedad.
        </p>

        <form method="post">

            <input type="hidden"
                   name="csrf"
                   value="{{ csrf }}">

            <p>
                ID de libro para agregar:

                <input name="agregar"
                       maxlength="256"
                       required>
            </p>

            <button type="submit"
                    name="agregar_libro"
                    value="1">
                AGREGAR LIBRO
            </button>

        </form>

    </div>

    {% for b in libros %}
    <div class="box">

        <h2>{{ b.name }}</h2>

        {% if b.precio is not none %}
            <h3>Precio actual: {{ b.precio|precio }}</h3>
        {% else %}
            <h3 style="color:#e9b2c7">PROXIMAMENTE</h3>
            <p>Precio pendiente de asignacion.</p>
        {% endif %}

        <form method="post">
            <input type="hidden" name="csrf" value="{{ csrf }}">

            <input type="number"
                   name="precio"
                   min="0.01"
                   max="999999999.99"
                   step="0.01"
                   value="{{ b.precio if b.precio is not none else '' }}"
                   placeholder="Ingresar precio"
                   required>

            <button name="guardar_precio" value="{{ b.id }}">
                GUARDAR PRECIO
            </button>
        </form>

        <br>

        <form method="post">
            <input type="hidden" name="csrf" value="{{ csrf }}">



            <button name="quitar" value="{{ b.id }}">
                RETIRAR DE NOVEDADES
            </button>
        </form>

    </div>
    {% endfor %}
    """, libros=libros, error=error, e=e, csrf=csrf)

    return mostrar_panel(
        "Novedades",
        "Administracion y precios manuales",
        "novedades",
        contenido
    )



@app.route('/admin/ofertas', methods=['GET','POST'])
def admin_ofertas():
    if not admin_requerido(): return redirect(url_for('packs_login'))
    from storage import update_document
    from decimal import Decimal
    session.setdefault('csrf_ofertas', secrets.token_hex(24))
    if request.method == 'POST':
        if not seguridad.validar_csrf(request.form.get('csrf',''), session['csrf_ofertas']): abort(400)
        oid = request.form.get('alternar')
        if oid:
            def alternar(lista):
                for o in lista:
                    if o['id'] == oid: o['activo'] = not o['activo']
                return lista
            update_document('promociones_v1', [], alternar)
        else:
            try:
                tipo = request.form['tipo']; valor = Decimal(request.form['valor']); minimo = int(request.form['minimo'])
                inicio = datetime.fromisoformat(request.form['inicio']); fin = datetime.fromisoformat(request.form['fin'])
                nombre = request.form['nombre'].strip()[:120]; libro = request.form.get('libro','').strip()
                if not nombre or tipo not in ('porcentaje','fijo') or not valor.is_finite() or valor <= 0 or valor > 100000000 or (tipo == 'porcentaje' and valor > 100) or not 1 <= minimo <= 100 or inicio >= fin or inicio.tzinfo or fin.tzinfo: raise ValueError()
                if libro and libro not in cargar_precios_libros(): raise ValueError()
                o = dict(id=secrets.token_hex(8), nombre=nombre, tipo=tipo, valor=str(valor), minimo=minimo, inicio=inicio.isoformat(), fin=fin.isoformat(), libro=libro, activo=True)
                update_document('promociones_v1', [], lambda lista: lista+[o])
            except (ValueError, ArithmeticError, KeyError): flash('Revisá los datos de la promoción.')
        return redirect(url_for('admin_ofertas'))
    contenido = render_template_string("""{% for m in get_flashed_messages() %}<p>{{ m }}</p>{% endfor %}<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}"><p>Nombre <input name="nombre" required maxlength="120"></p><p>Tipo <select name="tipo"><option value="porcentaje">Porcentaje</option><option value="fijo">Importe fijo por libro</option></select> Valor <input name="valor" type="number" min="0.01" step="0.01" required></p><p>Cantidad mínima de libros <input name="minimo" type="number" min="1" max="100" value="1" required></p><p>ID de libro (vacío: todos) <input name="libro"></p><p>Inicio <input name="inicio" type="datetime-local" required> Fin <input name="fin" type="datetime-local" required> (Argentina)</p><button>Crear oferta</button></form>{% for o in ofertas %}<div class="box">{{ o.nombre }} · {{ o.valor ~ '%' if o.tipo == 'porcentaje' else o.valor|precio }} · {{ o.inicio|fecha_oferta_argentina }} / {{ o.fin|fecha_oferta_argentina }} · {{ 'Habilitada' if o.activo else 'Deshabilitada' }}<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}"><button name="alternar" value="{{ o.id }}">Activar/desactivar</button></form></div>{% endfor %}""", csrf=session['csrf_ofertas'], ofertas=load_document('promociones_v1', []))
    return mostrar_panel('Ofertas','Promociones comerciales','ofertas',contenido)

@app.get('/ofertas')
def pagina_ofertas():
    ofertas = [dict(o, vence=datetime.fromisoformat(o['fin']).replace(tzinfo=TZ).isoformat()) for o in load_document('promociones_v1', []) if activa(o)]
    return render_template_string("""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ofertas | Tinta y Alma</title><style>body{background:#171019;color:#fff;font:16px Arial;max-width:850px;margin:auto;padding:24px}article{border:1px solid #e6c36a;background:#442438;padding:20px;border-radius:15px;margin:15px 0}a,h1{color:#f2bfd3}strong{color:#f5d27c}</style><a href="/">← Catálogo</a><h1>🔥 Ofertas</h1>{% for o in ofertas %}<article><h2>{{ o.nombre }}</h2><strong>{{ o.valor ~ '%' if o.tipo == 'porcentaje' else (o.valor|precio) ~ ' por libro' }} de descuento</strong><p>Mínimo {{ o.minimo }} libro(s). No acumulable con otras ofertas de libro.</p><p data-fin="{{ o.vence }}"></p><a href="{{ url_for('ver_libro',file_id=o.libro) if o.libro else url_for('index') }}">Ver libros</a></article>{% else %}<p>No hay ofertas vigentes.</p>{% endfor %}<script>function reloj(){document.querySelectorAll('[data-fin]').forEach(e=>{let s=Math.max(0,Math.floor((Date.parse(e.dataset.fin)-Date.now())/1000));e.textContent=s?'Termina en '+Math.floor(s/86400)+' días '+Math.floor(s%86400/3600)+' h '+Math.floor(s%3600/60)+' min '+s%60+' s':'Oferta finalizada'})}reloj();setInterval(reloj,1000)</script></html>""", ofertas=ofertas)



def vista_cupones(productos,total,codigos):
    c=cliente_actual() if codigos else None
    return calcular_cupones(codigos,c['id'] if c else None,productos,total,load_document('cupones_v1',[]) if codigos else [],cargar_pedidos() if codigos else [])

@app.post('/carrito/cupon')
def carrito_cupon():
    recibido = request.form.get("csrf", "")
    esperado = session.get("csrf_cupon", "")
    if not recibido or not esperado or not recibido.isascii() or not seguridad.validar_csrf(recibido, esperado):
        abort(400)

    destino = "packs_pedido_whatsapp" if request.form.get("destino") == "checkout" else "packs_carrito"
    codigos=request.form.get('codigos','').upper().split()
    if len(codigos)>20 or any(not re.fullmatch('[A-F0-9]{24}',c) for c in codigos):
        flash('Revisá los códigos.'); return redirect(url_for(destino))
    session['cupones_carrito']=codigos
    return redirect(url_for(destino))

@app.route('/admin/cupones',methods=['GET','POST'])
def admin_cupones():
    if not admin_requerido(): return redirect(url_for('packs_login'))
    session.setdefault('csrf_admin_cupon',secrets.token_hex(24))
    clientes=datos_clientes()['clientes']
    if request.method=='POST':
        if not seguridad.validar_csrf(request.form.get('csrf',''),session['csrf_admin_cupon']): abort(400)
        try:
            if request.form.get('desactivar'):
                def desactivar(lista):
                    for c in lista:
                        if c['codigo']==request.form['desactivar'] and c.get('activo') is True:
                            c['activo']=False
                            c['motivo_desactivacion']='manual'
                    return lista
                update_document('cupones_v1',[],desactivar)
            else:
                cid=request.form['cliente']; vence=datetime.fromisoformat(request.form['vence']).replace(tzinfo=TZ)
                if cid not in clientes: raise ValueError()
                c=crear_cupon(cid,request.form['tipo'],request.form['valor'],request.form['minimo'],vence,request.form.get('acumula')=='1')
                update_document('cupones_v1',[],lambda lista: lista+[c])
        except (ValueError,ArithmeticError,KeyError): flash('Revisá los datos del cupón.')
        return redirect(url_for('admin_cupones'))
    contenido=render_template_string("""<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}"><label>Cliente <select name="cliente" required>{% for c in clientes.values() %}<option value="{{ c.id }}">{{ c.numero }} · {{ c.nombre }}</option>{% endfor %}</select></label><p>Tipo <select name="tipo"><option value="fijo">Importe fijo</option><option value="porcentaje">Porcentaje</option></select> <input name="valor" type="number" min="0.01" step="0.01" required></p><p>Mínimo en pesos <input name="minimo" type="number" min="0" step="0.01" value="5000" required></p><p>Vence (Argentina) <input name="vence" type="datetime-local" required></p><label><input type="checkbox" name="acumula" value="1"> Combinar con ofertas y otros cupones</label><button>Crear cupón</button></form>{% for c in cupones %}<div class="box"><strong>{{ c.codigo }}</strong> · {{ clientes.get(c.cliente_id,{}).get('nombre','Cliente') }} · {{ {'fijo': 'Importe fijo', 'porcentaje': 'Porcentaje'}.get(c.tipo, 'Tipo desconocido') }} {{ c.valor ~ '%' if c.tipo == 'porcentaje' else c.valor|precio }} · {{ c.vence|fecha_argentina }} · {% if c.activo is sameas true %}<span style="background:#194b36;color:#b5f5d3;padding:5px 12px;border-radius:20px;font-weight:bold">Activo</span>{% elif c.activo is sameas false %}<span style="background:#64283b;color:#ffd0db;padding:5px 12px;border-radius:20px;font-weight:bold">Desactivado</span>{% else %}<span style="background:#57431d;color:#ffe1a0;padding:5px 12px;border-radius:20px;font-weight:bold">Estado no v&aacute;lido</span>{% endif %}{% if c.activo is sameas true %}<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}"><button name="desactivar" value="{{ c.codigo }}">Desactivar</button></form>{% endif %}</div>{% endfor %}<h2>Historial</h2>{% for p in pedidos if p.get('cupones') %}<p>{{ p.id }} · {{ p.estado_pago }} · {% for c in p.cupones %}{{ c.codigo }} ({{ (c.descuento/100)|precio }}) {% endfor %}</p>{% endfor %}""",csrf=session['csrf_admin_cupon'],clientes=clientes,cupones=load_document('cupones_v1',[]),pedidos=cargar_pedidos())
    return mostrar_panel('Cupones','Cupones personales y registro de uso','cupones',contenido)


@app.get('/club')
def pagina_club():
    c=cliente_actual(); e=club.estado(); saldo=e['clientes'].get(c['id'],{}).get('saldo',0) if c else 0
    pedidos=cargar_pedidos() if c else []
    ocupados={x['codigo'] for p in pedidos if p.get('estado_pago')!='Cancelado' for x in p.get('cupones',[])}
    cupones=[dict(x, disponible=x['activo'] and x['codigo'] not in ocupados and datetime.fromisoformat(x['vence'])>datetime.now(timezone.utc)) for x in load_document('cupones_v1',[]) if c and x['cliente_id']==c['id'] and x.get('origen')=='club']
    return render_template_string("""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{background:#171019;color:white;font:18px Arial;max-width:800px;margin:auto;padding:24px}h1,a{color:#f2bfd3}article{border:1px solid #e6c36a;border-radius:16px;padding:18px;margin:12px 0}progress{width:100%;accent-color:#d88caf}code{overflow-wrap:anywhere}</style><a href="/">← Tienda</a> · <a href="/clientes/alertas">🔔 Mis avisos</a><h1>🎁 Club de Recompensas</h1><p>Por cada $15.000 acumulados en compras pagadas sin cupones, recibís un cupón de $2.000 válido por 7 días. Compra mínima $5.000 por cupón. Tu saldo no vence.</p>{% if not activo %}<p>Club temporalmente desactivado. Se conservan tus beneficios.</p>{% endif %}{% if c %}<article><h2>Mis recompensas</h2>
{% if saldo < 0 %}

<p>Saldo disponible: {{ 0|precio }}</p>

<p>Ajuste de recompensas pendiente:
<strong>{{ (-saldo/100)|precio }}</strong></p>

<p style="padding:12px;border:1px solid #e6c36a;border-radius:10px;">
Tenés un ajuste de recompensas pendiente.
Tus próximas compras elegibles compensarán
automáticamente este ajuste.
Esto no representa una deuda de dinero.
</p>

{% else %}

<p>Saldo acumulado: {{ (saldo/100)|precio }}</p>

{% endif %}

<progress max="1500000"
value="{{ [[saldo,0]|max,1500000]|min }}">
</progress>

<p>Faltan acumular:
{{ ([1500000-saldo,0]|max / 100)|precio }}</p>

<p>Próximo cupón: {{ 2000|precio }}</p>
</article>{% for x in cupones %}<article>🎟️ $2.000 · {{ 'Disponible' if x.disponible else 'No disponible' }}<p><code>{{ x.codigo }}</code></p><p>Vence: {{ x.vence|fecha_argentina }}</p></article>{% else %}<p>Aún no tenés cupones del Club.</p>{% endfor %}<a href="/carrito">Ir al carrito</a>{% else %}<a href="/clientes/ingresar">Ingresar para ver mis recompensas</a>{% endif %}</html>""",c=c,saldo=saldo,cupones=cupones,activo=e['configuracion']['activo'])

@app.route('/admin/club',methods=['GET','POST'])
def admin_club():
    if not admin_requerido(): return redirect(url_for('packs_login'))
    session.setdefault('csrf_club',secrets.token_hex(24))
    if request.method=='POST':
        if not seguridad.validar_csrf(request.form.get('csrf',''),session['csrf_club']): abort(400)
        club.configurar(request.form.get('activo')=='1'); return redirect(url_for('admin_club'))
    e=club.estado()
    clientes=datos_clientes()['clientes']; q=request.args.get('q','').casefold()
    filas=[dict(id=k,nombre=c['nombre'],numero=c['numero'],saldo=e['clientes'].get(k,{}).get('saldo',0),compras=sum(r['importe'] for r in e['compras_procesadas'].values() if r['cliente_id']==k and not r.get('revertido'))) for k,c in clientes.items()]
    top=sorted(filas,key=lambda x:x['compras'],reverse=True)[:10]
    filas=[f for f in filas if q in (f['nombre']+' '+str(f['numero'])).casefold()]
    ocupados={x['codigo']:p.get('estado_pago') for p in cargar_pedidos() if p.get('estado_pago')!='Cancelado' for x in p.get('cupones',[])}
    ahora=datetime.now(timezone.utc); conteo={k:0 for k in ('Disponible','Reservado','Utilizado','Vencido','Desactivado','Vence en 24 h')}
    for c in load_document('cupones_v1',[]):
        if c.get('origen')!='club': continue
        vence=datetime.fromisoformat(c['vence']); pago=ocupados.get(c['codigo']); estado='Utilizado' if pago=='Pagado' else 'Reservado' if pago else 'Desactivado' if not c['activo'] else 'Vencido' if vence<=ahora else 'Disponible'; conteo[estado]+=1
        if estado=='Disponible' and (vence-ahora).total_seconds()<=86400: conteo['Vence en 24 h']+=1
    ajustes=e.get('ajustes',[])
    contenido=render_template_string("""<p>Estado: {{ 'Activo' if e.configuracion.activo else 'Desactivado' }}</p><form method="post"><input type="hidden" name="csrf" value="{{ csrf }}"><button name="activo" value="1">Activar</button><button name="activo" value="0">Desactivar</button></form><p>WhatsApp automático desactivado. <a href="/admin/comunicaciones">Bandeja de WhatsApp</a></p><h2>Indicadores</h2>{% for k,v in conteo.items() %}<p>{{ k }}: {{ v }}</p>{% endfor %}<a href="/admin/cupones">Administrar cupones</a><h2>Clientes</h2><form><input name="q" value="{{ q }}" placeholder="Nombre o número"><button>Buscar</button></form>{% for f in filas %}<article><b>{{ f.numero }} · {{ f.nombre }}</b> · Saldo {{ (f.saldo/100)|precio }}<form method="post" action="/admin/club/ajustar"><input type="hidden" name="csrf" value="{{ csrf }}"><input type="hidden" name="cid" value="{{ f.id }}"><input name="importe" type="number" step="0.01" required placeholder="Importe +/-"><input name="motivo" maxlength="500" required placeholder="Motivo obligatorio"><label><input type="checkbox" name="generar" value="1">Generar recompensas</label><button>Guardar ajuste</button></form></article>{% endfor %}<h2>Top 10 · Compras elegibles del Club</h2>{% for f in top %}<p>{{ f.nombre }} · {{ (f.compras/100)|precio }} <progress max="{{ [top[0].compras,1]|max }}" value="{{ f.compras }}"></progress></p>{% endfor %}<h2>Historial de ajustes</h2>{% for a in ajustes|reverse %}<p>{{ a.fecha }} · {{ clientes.get(a.cliente_id,{}).get('nombre',a.cliente_id) }} · {{ (a.anterior/100)|precio }} → {{ (a.nuevo/100)|precio }} · {{ a.motivo }} · {{ a.administrador }}</p>{% endfor %}<a href="/admin/club/informe">Exportar Excel</a>""",e=e,csrf=session['csrf_club'],filas=filas,q=q,top=top,conteo=conteo,ajustes=ajustes,clientes=clientes)
    return mostrar_panel('Club de Recompensas','Administración','club',contenido)

@app.post('/admin/club/ajustar')
def admin_club_ajustar():
    if not admin_requerido(): return redirect(url_for('packs_login'))
    if not session.get('csrf_club') or not seguridad.validar_csrf(request.form.get('csrf',''),session['csrf_club']): abort(400)
    from cupones import centavos
    try: club.ajustar(request.form.get('cid',''),centavos(request.form.get('importe','')),request.form.get('motivo','').strip(),request.form.get('generar')=='1')
    except (ValueError,ArithmeticError): abort(400,description='Ajuste inválido')
    return redirect(url_for('admin_club'))

@app.get('/admin/club/informe')
def admin_club_informe():
    if not admin_requerido(): return redirect(url_for('packs_login'))
    from openpyxl import Workbook
    w=Workbook(); ws=w.active; ws.title='Saldos'; ws.append(['Cliente','Saldo ARS']); e=club.estado(); clientes=datos_clientes()['clientes']
    def seguro(v): return "'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v
    for cid,c in clientes.items(): ws.append([seguro(c['nombre']),e['clientes'].get(cid,{}).get('saldo',0)/100])
    ws=w.create_sheet('Ajustes'); ws.append(['Fecha','Cliente','Anterior','Ajuste','Nuevo','Motivo','Administrador'])
    for a in e.get('ajustes',[]): ws.append([a['fecha'],seguro(clientes.get(a['cliente_id'],{}).get('nombre',a['cliente_id'])),a['anterior']/100,a['importe']/100,a['nuevo']/100,seguro(a['motivo']),a['administrador']])
    out=io.BytesIO(); w.save(out); out.seek(0); return send_file(out,as_attachment=True,download_name='club.xlsx',mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

import comunicaciones as com
from storage import update_document

@app.route('/clientes/comunicaciones',methods=['GET','POST'])
def preferencias_comunicaciones():
    c=cliente_actual()
    if not c: return redirect('/clientes/ingresar')
    session.setdefault('csrf_com',secrets.token_hex(24))
    error=''
    if request.method=='POST':
        if not seguridad.validar_csrf(session['csrf_com'],request.form.get('csrf','')): abort(400)
        tipos=[t for t in com.TIPOS if t in request.form.getlist('tipos')]
        if tipos and not com.telefono(c):
            error='No se guardaron las preferencias: necesitás un número de WhatsApp internacional válido.'
        def cambio(d):
            anterior=d['consentimientos'].get(c['id'],{})
            d.setdefault('historial_consentimiento',[]).append(dict(cid=c['id'],anterior=anterior,tipos=tipos,fecha=datetime.now(timezone.utc).isoformat()))
            d['consentimientos'][c['id']]=dict(tipos=tipos,telefono=com.telefono(c))
            return d
        if not error:
            update_document(com.DOC,com.DEFAULT,cambio)
            return redirect('/clientes/comunicaciones?guardado=1')
    pref=load_document(com.DOC,com.DEFAULT)['consentimientos'].get(c['id'],{})
    return render_template_string('<!DOCTYPE html>\n<html lang="es-AR">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>Preferencias de WhatsApp | Tinta y Alma</title>\n\n<style>\n* {\n    box-sizing: border-box;\n}\n\nbody {\n    margin: 0;\n    background: #fff5f8;\n    color: #402536;\n    font-family: Arial, sans-serif;\n    line-height: 1.5;\n}\n\n.contenedor {\n    max-width: 720px;\n    margin: 0 auto;\n    padding: 24px 16px;\n}\n\n.encabezado {\n    background: linear-gradient(135deg, #842451, #ad3568);\n    color: white;\n    border-bottom: 4px solid #d4af37;\n    border-radius: 20px;\n    padding: 25px;\n    text-align: center;\n}\n\n.encabezado h1 {\n    margin: 10px 0;\n    font-size: 27px;\n}\n\n.marca {\n    color: #fff0b5;\n    font-weight: bold;\n    letter-spacing: 2px;\n}\n\n.tarjeta {\n    background: white;\n    border: 1px solid #efd5df;\n    border-radius: 18px;\n    padding: 20px;\n    margin-top: 18px;\n    box-shadow: 0 5px 18px rgba(100, 30, 60, .07);\n}\n\n.tarjeta h2 {\n    font-size: 19px;\n    margin-top: 0;\n}\n\n.numero {\n    font-size: 20px;\n    font-weight: bold;\n    overflow-wrap: anywhere;\n}\n\n.opcion {\n    display: flex;\n    align-items: center;\n    justify-content: space-between;\n    gap: 15px;\n    padding: 18px 0;\n    border-bottom: 1px solid #f0e1e7;\n    cursor: pointer;\n}\n\n.opcion:last-of-type {\n    border-bottom: 0;\n}\n\n.descripcion {\n    flex: 1;\n    min-width: 0;\n}\n\n.descripcion strong {\n    display: block;\n}\n\n.descripcion small {\n    display: block;\n    color: #725966;\n    margin-top: 4px;\n}\n\n.interruptor {\n    position: relative;\n    appearance: none;\n    -webkit-appearance: none;\n    flex: 0 0 52px;\n    width: 52px;\n    height: 30px;\n    margin: 0;\n    background: #827780;\n    border-radius: 20px;\n    cursor: pointer;\n}\n\n.interruptor::before {\n    content: "";\n    position: absolute;\n    top: 4px;\n    left: 4px;\n    width: 22px;\n    height: 22px;\n    border-radius: 50%;\n    background: white;\n}\n\n.interruptor:checked {\n    background: #96305f;\n}\n\n.interruptor:checked::before {\n    transform: translateX(22px);\n}\n\nbutton, .volver {\n    display: block;\n    width: 100%;\n    min-height: 48px;\n    padding: 14px;\n    border-radius: 12px;\n    font-size: 16px;\n    font-weight: bold;\n    text-align: center;\n    cursor: pointer;\n}\n\nbutton {\n    background: #96305f;\n    color: white;\n    border: 2px solid #d4af37;\n    margin-top: 20px;\n}\n\n.volver {\n    background: white;\n    color: #842451;\n    border: 1px solid #96305f;\n    text-decoration: none;\n    margin-top: 15px;\n}\n\nbutton:focus-visible,\n.volver:focus-visible,\n.interruptor:focus-visible {\n    outline: 3px solid #402536;\n    outline-offset: 4px;\n}\n\n.aviso {\n    background: #fff8df;\n    border: 1px solid #d4af37;\n    border-radius: 12px;\n    padding: 14px;\n    margin-top: 18px;\n}\n\n.error {\n    background: #fff0f0;\n    color: #912020;\n    border: 1px solid #cf7777;\n    padding: 14px;\n    border-radius: 12px;\n    margin-top: 18px;\n}\n\n.exito {\n    background: #e8f7ee;\n    color: #185b35;\n    border: 1px solid #7ebc96;\n    padding: 14px;\n    border-radius: 12px;\n    margin-top: 18px;\n}\n\n@media (max-width: 480px) {\n    .contenedor {\n        padding: 12px;\n    }\n\n    .encabezado {\n        padding: 20px 12px;\n    }\n\n    .encabezado h1 {\n        font-size: 23px;\n    }\n\n    .tarjeta {\n        padding: 16px;\n    }\n}\n\n@media (forced-colors: active) {\n    .interruptor {\n        appearance: auto;\n        -webkit-appearance: auto;\n    }\n\n    .interruptor::before {\n        display: none;\n    }\n}\n</style>\n</head>\n\n<body>\n<main class="contenedor">\n\n<header class="encabezado">\n    <div class="marca">TINTA Y ALMA</div>\n    <h1>Preferencias de WhatsApp</h1>\n    <p>Elegí qué comunicaciones deseás recibir.</p>\n</header>\n\n<section class="tarjeta">\n    <h2>Tu número registrado</h2>\n    <div class="numero">\n        {{ c.telefono or "Sin registrar" }}\n    </div>\n</section>\n\n{% if error %}\n<div class="error" role="alert">{{ error }}</div>\n{% elif request.args.get("guardado")=="1" %}\n<div class="exito" role="status">\n    Preferencias guardadas correctamente.\n</div>\n{% endif %}\n\n<section class="tarjeta">\n<h2>Mis preferencias</h2>\n\n{% set detalles = {\n    \'recompensa\': \'Avisos sobre tus recompensas y nuevos cupones.\',\n    \'vencimiento\': \'Recordatorios de vencimiento de tus cupones.\',\n    \'novedad\': \'Información sobre nuevas incorporaciones literarias.\',\n    \'oferta\': \'Información sobre descuentos y promociones.\'\n} %}\n\n<form method="post">\n    <input type="hidden" name="csrf" value="{{ csrf }}">\n\n    {% for t in tipos %}\n    <label class="opcion">\n        <span class="descripcion">\n            <strong>{{ etiquetas[t] }}</strong>\n            <small>{{ detalles.get(t, \'\') }}</small>\n        </span>\n\n        <input\n            class="interruptor"\n            type="checkbox"\n            name="tipos"\n            value="{{ t }}"\n            {% if t in pref.get(\'tipos\',[]) %}checked{% endif %}\n        >\n    </label>\n    {% endfor %}\n\n    <button type="submit">Guardar preferencias</button>\n</form>\n</section>\n\n<aside class="aviso">\n    <strong>Tu privacidad es importante.</strong>\n    <p>Estas preferencias son voluntarias.\n    Podés modificarlas cuando quieras.\n    No afectan tus recompensas ni tus compras.</p>\n</aside>\n\n<a class="volver" href="/clientes/perfil">\n    Volver a Mi cuenta\n</a>\n\n</main>\n</body>\n</html>',c=c,csrf=session['csrf_com'],tipos=com.TIPOS,pref=pref,error=error,etiquetas=dict(recompensa="Recompensas del Club",vencimiento="Vencimiento de cupones",novedad="Novedades literarias",oferta="Ofertas y promociones"))

@app.route('/admin/comunicaciones',methods=['GET','POST'])
def admin_comunicaciones():
    if not admin_requerido(): return redirect(url_for('packs_login'))
    session.setdefault('csrf_com_admin',secrets.token_hex(24))
    clientes=datos_clientes()['clientes']; cupones=load_document('cupones_v1',[]); pedidos=cargar_pedidos()
    def cambio(d):
        com.sincronizar(d,clientes,cupones,pedidos)
        if request.method=='POST':
            accion=request.form.get('accion'); key=request.form.get('key',''); m=d['mensajes'].get(key)
            if accion=='crear':
                cid=request.form.get('cid'); tipo=request.form.get('tipo'); texto=request.form.get('texto','').strip(); c=clientes.get(cid)
                if not c: raise ValueError('Seleccioná un cliente válido.')
                if tipo not in ('novedad','oferta'): raise ValueError('Tipo de mensaje inválido.')
                if not com.telefono(c): raise ValueError('El cliente no tiene un número de WhatsApp válido.')
                if not com.permitido(d,c,tipo): raise ValueError('El cliente no autorizó este tipo de comunicación.')
                if not 1<=len(texto)<=2000: raise ValueError('Ingresá un mensaje de 1 a 2000 caracteres.')
                d['mensajes'][secrets.token_hex(16)]=dict(cid=cid,tipo=tipo,texto='Hola, '+c['nombre']+'. '+texto,estado='pendiente',creado=datetime.now(timezone.utc).isoformat())
            elif m and m['estado']=='pendiente' and accion in ('enviado','cancelado'):
                m.update(estado=accion,actualizado=datetime.now(timezone.utc).isoformat(),administrador='Administrador compartido',motivo='Confirmación manual')
            else: raise ValueError('La acción no está disponible para este mensaje.')
        return d
    if request.method=='POST' and not seguridad.validar_csrf(session['csrf_com_admin'],request.form.get('csrf','')): abort(400)
    error=''
    try:
        d=update_document(com.DOC,com.DEFAULT,cambio)
    except ValueError as exc:
        error=str(exc)
        d=load_document(com.DOC,com.DEFAULT)
    if request.method=='POST' and not error: return redirect('/admin/comunicaciones')
    q=request.args.get('q','').casefold(); estado=request.args.get('estado','pendiente'); tipo=request.args.get('tipo',''); filas=[]
    for key,m in sorted(d['mensajes'].items(),key=lambda x:x[1]['creado']):
        c=clientes.get(m['cid'],{'nombre':'Cliente no disponible','id':m['cid']})
        if (estado and m['estado']!=estado) or (tipo and m['tipo']!=tipo) or q not in (c['nombre']+' '+m['texto']).casefold(): continue
        filas.append(dict(m,key=key,nombre=c['nombre'],link=com.enlace(c,m) if m['estado']=='pendiente' and com.permitido(d,c,m['tipo']) else ''))
    contenido=render_template_string("""<p><a href="/admin/alertas">Volver a Alertas</a></p>{% if error %}<p role="alert">{{ error }}</p>{% endif %}<p>WhatsApp automático desactivado. <a href="/admin/plantillas">Biblioteca de plantillas</a>. Pendientes: {{ pendientes }}</p><form><input name=q value="{{ q }}" placeholder="Buscar"><select name=estado>{% for e in ['pendiente','enviado','cancelado',''] %}<option value="{{ e }}" {% if e==estado %}selected{% endif %}>{{ e or 'Todos' }}</option>{% endfor %}</select><select name=tipo><option value=''>Todos los tipos</option>{% for t in tipos %}<option {% if t==tipo %}selected{% endif %}>{{ t }}</option>{% endfor %}</select><button>Filtrar</button></form>{% for m in filas %}<article><b>{{ m.nombre }} · {{ m.tipo }} · {{ m.estado }}</b><p>{{ m.creado }}</p><textarea readonly rows=5>{{ m.texto }}</textarea>{% if m.link %}<button type=button onclick="navigator.clipboard.writeText(this.previousElementSibling.value)">Copiar mensaje</button> <a href="{{ m.link }}" target=_blank rel=noopener>Abrir WhatsApp</a><form method=post><input type=hidden name=csrf value="{{ csrf }}"><input type=hidden name=key value="{{ m.key }}"><button name=accion value=enviado>Marcar enviado</button><button name=accion value=cancelado>Cancelar</button></form>{% endif %}<p>{{ m.get('motivo','') }}</p></article>{% endfor %}<h2>Mensaje individual</h2><form method=post><input type=hidden name=csrf value="{{ csrf }}"><select name=cid>{% for k,c in clientes.items() %}<option value="{{ k }}">{{ c.nombre }}</option>{% endfor %}</select><select name=tipo><option>novedad</option><option>oferta</option></select><p><label for="mensaje_individual">Texto del mensaje</label></p><textarea id="mensaje_individual" name=texto required maxlength=2000 placeholder="Escribí el mensaje">{{ request.form.get("texto", "") }}</textarea><button name=accion value=crear>Preparar mensaje</button></form>""",filas=filas,clientes=clientes,csrf=session['csrf_com_admin'],pendientes=sum(m['estado']=='pendiente' for m in d['mensajes'].values()),q=q,estado=estado,tipo=tipo,tipos=com.TIPOS,error=error)
    return mostrar_panel('Comunicaciones WhatsApp','Administración','club',contenido)

import plantillas as tpl

@app.route('/admin/plantillas',methods=['GET','POST'])
def admin_plantillas():
    if not admin_requerido(): return redirect(url_for('packs_login'))
    session.setdefault('csrf_tpl',secrets.token_hex(24))
    d=load_document(tpl.DOC,{'personalizadas':{}})
    clientes=datos_clientes()['clientes']; error=''; vista=''; texto=''; nombre=''; cid=''
    if request.method=='POST':
        if not seguridad.validar_csrf(session['csrf_tpl'],request.form.get('csrf','')): abort(400)
        accion=request.form.get('accion'); nombre=request.form.get('nombre','').strip(); texto=request.form.get('texto',''); cid=request.form.get('cid','')
        try:
            if accion in ('guardar','eliminar','restaurar'):
                if not nombre or len(nombre)>80: raise ValueError('Nombre inválido')
                if accion=='guardar': tpl.campos(texto)
                def cambio(doc):
                    p=doc.setdefault('personalizadas',{})
                    if accion=='guardar': p[nombre]=texto
                    else: p.pop(nombre,None)
                    return doc
                update_document(tpl.DOC,{'personalizadas':{}},cambio)
                return redirect('/admin/plantillas')
            if accion not in ('vista','preparar'): abort(400)
            c=clientes.get(cid)
            if not c: raise ValueError('Seleccioná un cliente')
            datos={k:request.form.get('v_'+k,'') for k in tpl.VARIABLES}
            datos.update(nombre=c['nombre'],numero=str(c['numero']),tienda='Tinta y Alma',club=request.url_root.rstrip('/')+'/club')
            vista=tpl.renderizar(texto,datos)
            if accion=='preparar':
                tipo=request.form.get('tipo')
                if tipo not in ('novedad','oferta'): raise ValueError('Solo novedades y ofertas individuales en esta versión')
                def encolar(doc):
                    if not com.telefono(c): raise ValueError('El cliente no tiene un número de WhatsApp válido.')
                    if not 1<=len(vista.strip())<=2000: raise ValueError('El mensaje debe contener entre 1 y 2000 caracteres.')
                    if not com.permitido(doc,c,tipo): raise ValueError('El cliente no autorizó este tipo de mensaje')
                    doc['mensajes'][secrets.token_hex(16)]=dict(cid=cid,tipo=tipo,texto=vista,estado='pendiente',creado=datetime.now(timezone.utc).isoformat())
                    return doc
                update_document(com.DOC,com.DEFAULT,encolar)
                return redirect('/admin/comunicaciones')
        except ValueError as exc: error=str(exc)
    contenido=render_template_string("""<a href='/admin/comunicaciones'>Bandeja de WhatsApp</a><p>WhatsApp manual. Sin campañas.</p><p>{{ error }}</p><form method=post><input type=hidden name=csrf value="{{ csrf }}"><select id=lista onchange="document.getElementById('nombre').value=this.value;document.getElementById('texto').value=this.options[this.selectedIndex].dataset.texto"><option value=''>Elegir plantilla</option>{% for k,v in biblioteca.items() %}<option value="{{ k }}" data-texto="{{ v }}">{{ k }}</option>{% endfor %}</select><p><input id=nombre name=nombre value="{{ nombre }}" placeholder='Nombre de plantilla'></p><textarea id=texto name=texto rows=7 maxlength=2000>{{ texto }}</textarea><p><button name=accion value=guardar>Guardar / duplicar con otro nombre</button><button name=accion value=eliminar>Eliminar personalización</button><button name=accion value=restaurar>Restaurar original</button></p><h2>Vista previa individual</h2><select name=cid>{% for k,c in clientes.items() %}<option value="{{ k }}" {% if k==cid %}selected{% endif %}>{{ c.nombre }}</option>{% endfor %}</select><p>Nombre, número, tienda y enlace del Club se completan automáticamente.</p>{% for k in variables %}<label>{{ k }} <input name="v_{{ k }}" value="{{ request.form.get('v_'+k,'') }}"></label><br>{% endfor %}<button name=accion value=vista>Vista previa</button><select name=tipo><option>novedad</option><option>oferta</option></select><button name=accion value=preparar>Preparar en bandeja</button></form>{% if vista %}<h2>Mensaje</h2><textarea readonly rows=7>{{ vista }}</textarea>{% endif %}""",csrf=session['csrf_tpl'],biblioteca=tpl.biblioteca(d),clientes=clientes,error=error,vista=vista,texto=texto,nombre=nombre,cid=cid,variables=sorted(tpl.VARIABLES-{'nombre','numero','tienda','club'}))
    return mostrar_panel('Biblioteca de plantillas','Administración','club',contenido)

import alertas

@app.route('/clientes/alertas',methods=['GET','POST'])
def cliente_alertas():
    c = cliente_actual()

    if not c:
        return redirect('/clientes/ingresar')

    cid = c['id']

    session.setdefault(
        'csrf_alertas',
        secrets.token_hex(24)
    )

    avisos = alertas.avisos(
        load_document('cupones_v1', []),
        cargar_pedidos(),
        cid
    )

    if request.method == 'POST':

        if not seguridad.validar_csrf(
            session['csrf_alertas'],
            request.form.get('csrf', '')
        ):
            abort(400)

        accion = request.form.get('accion')

        if accion not in (
            'leer',
            'leer_individual',
            'guardar'
        ):
            abort(400)

        aviso_id = request.form.get(
            'aviso_id', ''
        )

        def cambio(d):

            pref = d['preferencias'].get(
                cid,
                list(alertas.TIPOS[:2])
            )

            visibles = {
                a['id']
                for a in avisos
                if a['tipo'] in pref
            }

            anteriores = set(
                d['leidas'].get(cid, [])
            )

            if accion == 'leer':

                d['leidas'][cid] = sorted(
                    anteriores | visibles
                )

            elif accion == 'leer_individual':

                if aviso_id not in visibles:
                    abort(404)

                d['leidas'][cid] = sorted(
                    anteriores | {aviso_id}
                )

            elif accion == 'guardar':

                d['preferencias'][cid] = [
                    t for t in alertas.TIPOS[:2]
                    if t in request.form.getlist(
                        'tipos'
                    )
                ]

            return d

        update_document(
            alertas.DOC,
            alertas.DEFAULT,
            cambio
        )

        return redirect('/clientes/alertas')

    d = load_document(
        alertas.DOC,
        alertas.DEFAULT
    )

    pref = d['preferencias'].get(
        cid,
        list(alertas.TIPOS[:2])
    )

    leidas = d['leidas'].get(cid, [])

    visibles = [
        a for a in avisos
        if a['tipo'] in pref
    ]

    pendientes = sum(
        1 for a in visibles
        if a['id'] not in leidas
    )

    return render_template_string(
        '\n<!DOCTYPE html>\n<html lang="es-AR">\n<head>\n<meta charset="utf-8">\n<meta name="viewport"\n      content="width=device-width, initial-scale=1">\n\n<title>Mis notificaciones | Tinta y Alma</title>\n\n<style>\n\n* {\n    box-sizing: border-box;\n}\n\nbody {\n    margin: 0;\n    padding: 24px 16px;\n    background: #fff0f5;\n    color: #482c3b;\n    font-family: Arial, sans-serif;\n    line-height: 1.6;\n}\n\n.contenedor {\n    max-width: 760px;\n    margin: auto;\n}\n\n.encabezado {\n    background: white;\n    border: 1px solid #e6c36a;\n    border-radius: 24px;\n    padding: 26px;\n    text-align: center;\n    box-shadow: 0 8px 24px #a6386814;\n}\n\n.marca {\n    color: #925c19;\n    font-size: 15px;\n    font-weight: bold;\n    letter-spacing: 2px;\n}\n\n.campana {\n    font-size: 42px;\n}\n\nh1 {\n    color: #a52d60;\n    font-size: 28px;\n    line-height: 1.2;\n    margin: 8px 0;\n}\n\nh2 {\n    color: #a52d60;\n    font-size: 21px;\n}\n\n.contador {\n    display: inline-block;\n    background: #a52d60;\n    color: white;\n    border-radius: 30px;\n    padding: 8px 18px;\n    font-weight: bold;\n}\n\n.tarjeta {\n    background: white;\n    border: 1px solid #e6c36a;\n    border-radius: 18px;\n    padding: 20px;\n    margin: 16px 0;\n    box-shadow: 0 4px 14px #a6386810;\n    overflow-wrap: anywhere;\n}\n\n.tarjeta.nueva {\n    border-left: 5px solid #c13c77;\n}\n\n.tarjeta.leida {\n    border-left: 5px solid #b9a6af;\n    background: #fffafd;\n}\n\n.estado {\n    display: inline-block;\n    border-radius: 20px;\n    padding: 4px 12px;\n    font-size: 13px;\n    font-weight: bold;\n}\n\n.estado-nueva {\n    background: #a52d60;\n    color: white;\n}\n\n.estado-leida {\n    background: #eee6eb;\n    color: #624454;\n}\n\n.icono {\n    font-size: 26px;\n    margin-right: 8px;\n}\n\n.fecha {\n    color: #765766;\n    font-size: 14px;\n}\n\nbutton,\n.boton {\n    display: inline-block;\n    border: 0;\n    border-radius: 14px;\n    padding: 12px 18px;\n    background: #a52d60;\n    color: white;\n    font-size: 15px;\n    font-weight: bold;\n    font-family: inherit;\n    text-decoration: none;\n    text-align: center;\n    cursor: pointer;\n    min-height: 44px;\n}\n\nbutton:hover,\n.boton:hover {\n    background: #85214b;\n}\n\nbutton:focus-visible,\na:focus-visible,\ninput:focus-visible {\n    outline: 3px solid #8c641e;\n    outline-offset: 4px;\n}\n\n.secundario {\n    background: #f9e3ed;\n    color: #85214b;\n    border: 1px solid #dca6be;\n}\n\n.secundario:hover {\n    background: #f4d3e3;\n}\n\n.dorado {\n    background: #f8e8ba;\n    color: #634511;\n    border: 1px solid #d8b75b;\n}\n\n.dorado:hover {\n    background: #f0dca1;\n}\n\n.ancho {\n    width: 100%;\n}\n\n.preferencias {\n    background: white;\n    border: 1px solid #e6c36a;\n    border-radius: 20px;\n    padding: 22px;\n    margin-top: 24px;\n}\n\n.opcion {\n    display: flex;\n    align-items: center;\n    justify-content: space-between;\n    gap: 16px;\n    padding: 16px 0;\n    border-bottom: 1px solid #f0dce6;\n    cursor: pointer;\n}\n\n.opcion span {\n    flex: 1;\n    min-width: 0;\n}\n\n.opcion small {\n    display: block;\n    color: #765766;\n    margin-top: 4px;\n}\n\n.interruptor {\n    appearance: none;\n    -webkit-appearance: none;\n    width: 52px;\n    height: 30px;\n    flex: 0 0 52px;\n    border: 1px solid #bca6b1;\n    border-radius: 30px;\n    background: #d8ccd2;\n    position: relative;\n    cursor: pointer;\n}\n\n.interruptor::before {\n    content: "";\n    position: absolute;\n    width: 22px;\n    height: 22px;\n    left: 3px;\n    top: 3px;\n    background: white;\n    border-radius: 50%;\n}\n\n.interruptor:checked {\n    background: #a52d60;\n    border-color: #a52d60;\n}\n\n.interruptor:checked::before {\n    left: 25px;\n}\n\n.guardar {\n    margin-top: 20px;\n}\n\n.navegacion {\n    display: flex;\n    flex-wrap: wrap;\n    gap: 12px;\n    margin-top: 22px;\n}\n\n.navegacion a {\n    flex: 1;\n}\n\n.vacio {\n    text-align: center;\n    padding: 28px 16px;\n}\n\n.privacidad {\n    color: #765766;\n    font-size: 14px;\n    text-align: center;\n    margin-top: 20px;\n}\n\n@media (max-width: 480px) {\n\n    body {\n        padding: 12px;\n    }\n\n    .encabezado,\n    .tarjeta,\n    .preferencias {\n        padding: 16px;\n    }\n\n    h1 {\n        font-size: 24px;\n    }\n\n    .navegacion {\n        flex-direction: column;\n    }\n\n    .tarjeta button {\n        width: 100%;\n    }\n}\n\n@media (forced-colors: active) {\n\n    .interruptor {\n        appearance: auto;\n        -webkit-appearance: auto;\n    }\n\n    .interruptor::before {\n        display: none;\n    }\n}\n\n</style>\n</head>\n\n<body>\n\n<main class="contenedor">\n\n    <header class="encabezado">\n\n        <div class="marca">\n            TINTA Y ALMA\n        </div>\n\n        <div class="campana"\n             aria-hidden="true">\n            🔔\n        </div>\n\n        <h1>Mis notificaciones</h1>\n\n        <p>\n            Descubrí tus recompensas y avisos importantes.\n        </p>\n\n        <div class="contador">\n\n            {% if pendientes == 1 %}\n                1 notificación nueva\n            {% else %}\n                {{ pendientes }} notificaciones nuevas\n            {% endif %}\n\n        </div>\n\n    </header>\n\n    <section aria-label="Mis avisos">\n\n        {% for a in avisos %}\n\n        <article class="tarjeta\n            {{ \'leida\' if a.id in leidas else \'nueva\' }}">\n\n            <span class="icono" aria-hidden="true">\n\n                {% if a.tipo == \'recompensa\' %}\n                    🎁\n                {% else %}\n                    ⏰\n                {% endif %}\n\n            </span>\n\n            {% if a.id in leidas %}\n\n                <span class="estado estado-leida">\n                    Leída\n                </span>\n\n            {% else %}\n\n                <span class="estado estado-nueva">\n                    Nueva\n                </span>\n\n            {% endif %}\n\n            <p>{{ a.texto }}</p>\n\n            <p class="fecha">\n\n                Vencimiento del cupón:\n                <strong>\n                    {{ a.vence|fecha_argentina }}\n                </strong>\n\n            </p>\n\n            {% if a.id not in leidas %}\n\n            <form method="post">\n\n                <input type="hidden"\n                       name="csrf"\n                       value="{{ csrf }}">\n\n                <input type="hidden"\n                       name="aviso_id"\n                       value="{{ a.id }}">\n\n                <button type="submit"\n                        class="secundario"\n                        name="accion"\n                        value="leer_individual">\n                    Marcar como leída\n                </button>\n\n            </form>\n\n            {% endif %}\n\n        </article>\n\n        {% else %}\n\n        <article class="tarjeta vacio">\n\n            <div class="campana"\n                 aria-hidden="true">\n                ✨\n            </div>\n\n            <h2>Estás al día</h2>\n\n            <p>\n                No tenés notificaciones vigentes\n                según tus preferencias.\n            </p>\n\n        </article>\n\n        {% endfor %}\n\n    </section>\n\n    {% if pendientes > 0 %}\n\n    <form method="post">\n\n        <input type="hidden"\n               name="csrf"\n               value="{{ csrf }}">\n\n        <button type="submit"\n                class="ancho"\n                name="accion"\n                value="leer">\n            Marcar todas como leídas\n        </button>\n\n    </form>\n\n    {% endif %}\n\n    <section class="preferencias">\n\n        <h2>Preferencias web</h2>\n\n        <p>\n            Elegí los avisos que deseás recibir.\n        </p>\n\n        <form method="post">\n\n            <input type="hidden"\n                   name="csrf"\n                   value="{{ csrf }}">\n\n            {% for t in tipos %}\n\n            <label class="opcion">\n\n                <span>\n\n                    {% if t == \'recompensa\' %}\n\n                        <strong>\n                            Recompensas del Club\n                        </strong>\n\n                        <small>\n                            Avisos sobre nuevos cupones.\n                        </small>\n\n                    {% elif t == \'vencimiento\' %}\n\n                        <strong>\n                            Vencimiento de cupones\n                        </strong>\n\n                        <small>\n                            Recordatorios antes de vencer.\n                        </small>\n\n                    {% endif %}\n\n                </span>\n\n                <input type="checkbox"\n                       class="interruptor"\n                       name="tipos"\n                       value="{{ t }}"\n                       {% if t in pref %}\n                           checked\n                       {% endif %}>\n\n            </label>\n\n            {% endfor %}\n\n            <button type="submit"\n                    class="ancho guardar"\n                    name="accion"\n                    value="guardar">\n                Guardar preferencias\n            </button>\n\n        </form>\n\n    </section>\n\n    <nav class="navegacion">\n\n        <a class="boton dorado"\n           href="/club">\n            🎁 Ir al Club\n        </a>\n\n        <a class="boton secundario"\n           href="/clientes/perfil">\n            Volver a Mi cuenta\n        </a>\n\n    </nav>\n\n    <p class="privacidad">\n        Tus preferencias son personales y voluntarias.\n        No afectan tus compras ni tus recompensas.\n    </p>\n\n</main>\n\n</body>\n</html>\n',
        avisos=visibles,
        pref=pref,
        leidas=leidas,
        pendientes=pendientes,
        tipos=alertas.TIPOS[:2],
        csrf=session['csrf_alertas']
    )

@app.get('/admin/alertas')
def admin_alertas():
    if not admin_requerido(): return redirect(url_for('packs_login'))
    clientes=datos_clientes()['clientes']; cupones=load_document('cupones_v1',[]); pedidos=cargar_pedidos()
    d=update_document(com.DOC,com.DEFAULT,lambda d: com.sincronizar(d,clientes,cupones,pedidos))
    mensajes=list(d['mensajes'].values()); pendientes=[m for m in mensajes if m['estado']=='pendiente']; hoy=datetime.now(timezone(timedelta(hours=-3))).date()
    diarios=[m for m in mensajes if datetime.fromisoformat(m['creado']).astimezone(timezone(timedelta(hours=-3))).date()==hoy]
    contenido=render_template_string('''<h2>Resumen del día (Argentina)</h2><p>Mensajes creados hoy: {{ diarios }}</p><p>Pendientes totales: {{ pendientes|length }}</p><p>Recordatorios pendientes: {{ vencimientos }}</p><a href="/admin/comunicaciones">Abrir bandeja</a><h2>Historial de comunicaciones</h2>{% for m in mensajes|reverse %}<p>{{ m.creado }} · {{ m.tipo }} · {{ m.estado }} · {{ m.get('motivo','') }}</p>{% endfor %}''',diarios=len(diarios),pendientes=pendientes,vencimientos=sum(m['tipo']=='vencimiento' for m in pendientes),mensajes=mensajes)
    return mostrar_panel('🔔 Alertas','Resumen administrativo','alertas',contenido)


@app.get('/admin/estadisticas')
@app.get('/admin/estadisticas/<formato>')
def admin_estadisticas(formato='web'):
    if not admin_requerido(): return redirect(url_for('packs_login'))
    from datetime import date
    from estadisticas import informe
    from flask import send_file
    inicio=request.args.get('inicio',''); fin=request.args.get('fin','')
    try:
        a=date.fromisoformat(inicio) if inicio else None; b=date.fromisoformat(fin) if fin else None
        if a and b and a>b: raise ValueError()
    except ValueError: return 'Rango de fechas inválido',400
    datos=informe(cargar_pedidos(),datos_clientes()['clientes'],load_document('cupones_v1',[]),load_document(com.DOC,com.DEFAULT)['mensajes'].values(),cargar_datos_libros(),pago_confirmado,a,b)
    nota='Ventas por fecha de confirmación del pago (fecha de creación si falta el dato histórico), solo pagos confirmados, sin pruebas. Clientes y cupones: estado actual. WhatsApp: mensajes registrados en el período. Packs separados; metadatos faltantes: Sin registrar.'
    if formato=='web':
        contenido=render_template_string('''<form><label>Desde <input type=date name=inicio value="{{ inicio }}"></label> <label>Hasta <input type=date name=fin value="{{ fin }}"></label> <button>Filtrar</button></form><p>{{ nota }}</p><a href="{{ url_for('admin_estadisticas',formato='xlsx',inicio=inicio,fin=fin) }}">Excel</a> · <a href="{{ url_for('admin_estadisticas',formato='pdf',inicio=inicio,fin=fin) }}">PDF</a>{% for grupo,filas in datos.items() %}<h2>{{ grupo }}</h2>{% set maximo=filas|map(attribute=1)|max|default(0) %}{% for nombre,valor in filas %}<div style="margin:8px 0">{{ nombre }}: {{ valor }}{% if maximo>0 and valor>=0 %}<div style="height:8px;background:#e7b4cb;border:1px solid #d6b35c;width:{{ 100*valor/maximo }}%"></div>{% endif %}</div>{% else %}<p>Sin datos</p>{% endfor %}{% endfor %}''',datos=datos,nota=nota,inicio=inicio,fin=fin)
        return mostrar_panel('Estadísticas','Ventas y actividad','estadisticas',contenido)
    salida=io.BytesIO()
    if formato=='xlsx':
        from openpyxl import Workbook
        w=Workbook(); w.active.title='Notas'; w.active.append([nota]); w.active.append([inicio or 'Sin inicio',fin or 'Sin fin'])
        for grupo,filas in datos.items():
            s=w.create_sheet(grupo[:31]); s.append(['Concepto','Valor']); s.column_dimensions['A'].width=55; s.column_dimensions['B'].width=20
            for nombre,valor in filas:
                s.append([str(nombre),valor]); s.cell(s.max_row,1).data_type='s'
        w.save(salida)
    elif formato=='pdf':
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet
        from xml.sax.saxutils import escape
        estilos=getSampleStyleSheet(); elementos=[Paragraph('Tinta y Alma - Estadísticas',estilos['Title']),Paragraph(escape(nota),estilos['Normal']),Paragraph(escape((inicio or 'Sin inicio')+' / '+(fin or 'Sin fin')),estilos['Normal'])]
        for grupo,filas in datos.items():
            elementos.append(Paragraph(escape(grupo),estilos['Heading2']))
            for nombre,valor in filas: elementos.append(Paragraph(escape(f'{nombre}: {valor}'),estilos['Normal']))
        SimpleDocTemplate(salida).build(elementos)
    else: return 'Formato inválido',400
    salida.seek(0); return send_file(salida,as_attachment=True,download_name='estadisticas.'+formato)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=False)
