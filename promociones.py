from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo('America/Argentina/Buenos_Aires')
def dinero(v):
    return Decimal(str(v)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)

def fecha_local(valor):
    d = datetime.fromisoformat(valor)
    return d.replace(tzinfo=TZ) if d.tzinfo is None else d.astimezone(TZ)

def activa(p, ahora=None):
    ahora = ahora or datetime.now(TZ)
    return p['activo'] and fecha_local(p['inicio']) <= ahora < fecha_local(p['fin'])

def aplicar(productos, promos, ahora=None):
    cantidad = sum(p['cantidad'] for p in productos if p.get('drive_id'))
    for p in productos:
        if not p.get('drive_id'): continue
        base = dinero(p['precio']); opciones = []
        for o in promos:
            if not activa(o, ahora) or (o['libro'] and o['libro'] != p['drive_id']) or cantidad < o['minimo']: continue
            valor = Decimal(str(o['valor']))
            descuento = dinero(base * valor / 100) if o['tipo'] == 'porcentaje' else dinero(valor)
            opciones.append((min(base, descuento), o['id']))
        if opciones:
            descuento, oid = max(opciones)
            p.update(precio_original=float(base), promocion_id=oid, precio=float(base-descuento), subtotal=float((base-descuento)*p['cantidad']))
    return productos, float(sum((dinero(p['subtotal']) for p in productos), Decimal(0)))
