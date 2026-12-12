import seguridad_clientes
from flask import current_app, make_response
from datetime import datetime, timezone
import re
import secrets
from flask import Blueprint, request, session, redirect, url_for, render_template_string, abort
from werkzeug.security import generate_password_hash, check_password_hash
from storage import load_document, update_document

HASH_FICTICIO = generate_password_hash(secrets.token_hex(32))


bp = Blueprint('clientes', __name__)
DOC = 'clientes_v2'
DEFAULT = {'siguiente': 1, 'clientes': {}}

def datos():
    return load_document(DOC, DEFAULT)

def actual():
    return datos()['clientes'].get(session.get('cliente_id')) if session.get('cliente_id') else None

def csrf():
    if 'clientes_csrf' not in session:
        session['clientes_csrf'] = secrets.token_hex(32)
    if request.method == 'POST':
        recibido = request.form.get('csrf', '')
        if not re.fullmatch(r'[0-9a-f]{64}', recibido):
            abort(400)
        if not secrets.compare_digest(session['clientes_csrf'], recibido):
            abort(400)
    return session['clientes_csrf']

def pagina(titulo, cuerpo, **kw):
    return render_template_string('''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{{ titulo }}</title><style>body{background:#151019;color:#fff;font:16px Arial;max-width:850px;margin:35px auto;padding:20px}h1,a{color:#f2bfd3}input,button{display:block;padding:12px;margin:8px 0 18px;border-radius:9px;border:1px solid #986d82}button{background:#a35c81;color:white;cursor:pointer}article{padding:15px;border-bottom:1px solid #986d82}</style><a href="/">← Tienda</a><h1>{{ titulo }}</h1>{% if error %}<p role="alert">{{ error }}</p>{% endif %}'''+cuerpo+'</html>', titulo=titulo, csrf=csrf(), **kw)

@bp.route('/clientes/registro', methods=['GET','POST'])
def registro():
    csrf(); error=''
    if request.method=='POST':
        nombre=request.form.get('nombre','').strip(); email=request.form.get('email','').strip().lower(); clave=request.form.get('clave',''); telefono=request.form.get('telefono','').strip()
        if not 1<=len(nombre)<=120 or len(email)>254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or not 10<=len(clave)<=128 or len(telefono)>25:
            error='Revisá los datos. La contraseña debe tener entre 10 y 128 caracteres.'
        else:
            cid=secrets.token_hex(16); hashed=generate_password_hash(clave)
            def agregar(d):
                if any(c['email']==email for c in d['clientes'].values()): raise ValueError('duplicado')
                d['clientes'][cid]={'id':cid,'numero':d['siguiente'],'nombre':nombre,'email':email,'telefono':telefono,'password_hash':hashed,'creado':datetime.now(timezone.utc).isoformat()}; d['siguiente']+=1; return d
            try: update_document(DOC,DEFAULT,agregar)
            except ValueError: error='No se pudo registrar esa cuenta.'
            else:
                session.pop('cliente_id',None); session['cliente_id']=cid; session.pop('clientes_csrf',None); return redirect(url_for('clientes.perfil'))
    return pagina('Crear cuenta','''<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}"><label>Nombre y apellido<input name="nombre" required maxlength="120"></label><label>Correo<input name="email" type="email" required></label><label>WhatsApp opcional<input name="telefono" maxlength="25"></label><label>Contraseña<input name="clave" type="password" minlength="10" maxlength="128" required></label><button>Registrarme</button></form><a href="/clientes/ingresar">Ya tengo cuenta</a>''',error=error)

@bp.route('/clientes/ingresar',methods=['GET','POST'])
def ingresar():
    csrf()
    error = ''
    estado = 200
    segundos = 0

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        clave = request.form.get('clave', '')

        if len(email) > 254 or len(clave) > 128:
            abort(400)

        cliente = None

        def verificar():
            nonlocal cliente

            cliente = next(
                (
                    c for c in datos()['clientes'].values()
                    if c['email'] == email
                ),
                None
            )

            hash_guardado = (
                cliente['password_hash']
                if cliente else HASH_FICTICIO
            )

            correcta = check_password_hash(
                hash_guardado,
                clave
            )

            return cliente is not None and correcta

        try:
            resultado = seguridad_clientes.autenticar(
                request.remote_addr,
                email,
                verificar
            )

        except Exception:
            current_app.logger.exception(
                "Fallo de seguridad en acceso de clientes"
            )

            resultado = None
            estado = 503
            error = (
                'El acceso no esta disponible temporalmente. '
                'Por favor, intenta mas tarde.'
            )

        if resultado is not None:
            if resultado['autorizado']:
                session['cliente_id'] = cliente['id']
                session.pop('clientes_csrf', None)
                return redirect(url_for('clientes.perfil'))

            if resultado['bloqueado']:
                estado = 429
                segundos = resultado['segundos']
                error = (
                    'Por seguridad, el acceso se encuentra '
                    'temporalmente bloqueado debido a varios '
                    'intentos fallidos. Volve a intentarlo '
                    'mas tarde.'
                )
            else:
                error = 'Correo o contraseña incorrectos.'

    respuesta = make_response(
        pagina(
            'Ingresar',
            """<form method="post">
            <input type="hidden" name="csrf" value="{{ csrf }}">
            <label>Correo
            <input name="email" type="email" required maxlength="254">
            </label>
            <label>Contraseña
            <input name="clave" type="password" required maxlength="128">
            </label>
            <button>Ingresar</button>
            </form>
            <a href="/clientes/registro">Crear cuenta</a>""",
            error=error
        ),
        estado
    )

    if estado == 429:
        respuesta.headers['Retry-After'] = str(segundos)

    return respuesta

@bp.post('/clientes/salir')
def salir():
    csrf(); session.pop('cliente_id',None); return redirect('/')

@bp.get('/clientes/perfil')
def perfil():
    c = actual()

    if not c:
        return redirect(url_for('clientes.ingresar'))

    todos_pedidos = load_document('pedidos', [])

    pedidos = [
        p for p in todos_pedidos
        if p.get('cliente_id') == c['id']
    ]

    r = load_document(
        'recompensas_v1', {}
    ).get('clientes', {}).get(c['id'], {})

    ocupados = {
        cup['codigo']
        for p in todos_pedidos
        if p.get('estado_pago') != 'Cancelado'
        for cup in p.get('cupones', [])
    }

    ahora = datetime.now(timezone.utc)
    cupones = []

    for cup in load_document('cupones_v1', []):
        if cup.get('cliente_id') != c['id']:
            continue

        if cup.get('origen') != 'club':
            continue

        if not cup['activo']:
            estado = 'Desactivado'
        elif cup['codigo'] in ocupados:
            estado = 'Utilizado o reservado'
        elif datetime.fromisoformat(cup['vence']) <= ahora:
            estado = 'Vencido'
        else:
            estado = 'Disponible'

        cupones.append(dict(cup, estado=estado))

    return pagina(
        'Mi cuenta',
        '''<p>Cliente N.º {{ c.numero }} · {{ c.nombre }}</p>
        <p>{{ c.email }}</p>

        <h2>Mis compras</h2>

        {% for p in pedidos %}
        <article>
            {{ p.id }} ·
            {{ p.estado_pago if p.estado_pago is defined
            and p.estado_pago|lower == 'cancelado'
            else p.estado }} · {{ p.total|precio }}
        </article>
        {% else %}
        <p>Sin compras vinculadas.</p>
        {% endfor %}

        <h2>Mis recompensas</h2>

        
{% set saldo = r.get('saldo',0) %}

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

<p>Faltan acumular:
{{ ([1500000-saldo,0]|max / 100)|precio }}</p>

<p>Próximo cupón: {{ 2000|precio }}</p>

<progress max="1500000"
value="{{ [[saldo,0]|max,1500000]|min }}">
</progress>


        <h2>Mis cupones del Club</h2>

        {% for cup in cupones %}
        <article>
            <strong>{{ cup.estado }}</strong>
            <p>Codigo: {{ cup.codigo }}</p>
            <p>Descuento: {{ cup.valor|float|precio }}</p>
            <p>Compra minima:
            {{ (cup.minimo/100)|precio }}</p>
            <p>Vence: {{ cup.vence|fecha_argentina }}</p>
        </article>
        {% else %}
        <p>Aun no tenes cupones del Club.</p>
        {% endfor %}

        <p><a href="/club">
        Ver mis recompensas y cupones</a></p>

        <p><a href="/clientes/comunicaciones">
        Preferencias de WhatsApp</a></p>

        <form method="post" action="/clientes/salir">
        <input type="hidden" name="csrf" value="{{ csrf }}">
        <button>Cerrar sesion</button>
        </form>''',
        c=c,
        pedidos=pedidos,
        r=r,
        cupones=cupones
    )
