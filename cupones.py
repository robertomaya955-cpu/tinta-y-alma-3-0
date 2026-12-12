from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import secrets

def centavos(v):
    return int((Decimal(str(v))*100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))

def crear(cliente, tipo, valor, minimo, vence, acumula=False):
    v=Decimal(str(valor)); m=Decimal(str(minimo))
    if not cliente or tipo not in ('fijo','porcentaje') or not v.is_finite() or not m.is_finite() or not 0<v<=100000000 or not 0<=m<=100000000 or (tipo=='porcentaje' and v>100) or vence<=datetime.now(timezone.utc):
        raise ValueError('Datos de cupón inválidos')
    return dict(codigo=secrets.token_hex(12).upper(), cliente_id=cliente, tipo=tipo, valor=str(v), minimo=centavos(m), vence=vence.isoformat(), acumula=bool(acumula), activo=True)

def calcular(codigos, cliente, productos, total, cupones, pedidos, ahora=None):
    ahora=ahora or datetime.now(timezone.utc)
    base=centavos(total); descuento=0; usados=[]
    if not codigos: return base, usados
    if not cliente or len(codigos)!=len(set(codigos)) or len(codigos)>20: raise ValueError('Ingresá a tu cuenta y revisá los códigos.')
    ocupados={c['codigo'] for p in pedidos if p.get('estado_pago')!='Cancelado' for c in p.get('cupones',[])}
    for codigo in codigos:
        c=next((c for c in cupones if c['codigo']==codigo and c['cliente_id']==cliente),None)
        if not c or not c['activo'] or codigo in ocupados or datetime.fromisoformat(c['vence'])<=ahora: raise ValueError('Cupón no disponible.')
        if any(p.get('promocion_id') for p in productos) and not c['acumula']: raise ValueError('El cupón no se combina con ofertas.')
        if len(codigos)>1 and not c['acumula']: raise ValueError('El cupón no se combina con otros cupones.')
        if base<c['minimo'] or base<sum(x['minimo'] for x in usados)+c['minimo']: raise ValueError('No se alcanza la compra mínima.')
        d=centavos(c['valor']) if c['tipo']=='fijo' else int((Decimal(base)*Decimal(c['valor'])/100).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
        d=min(d,base-descuento)
        if d<=0: raise ValueError('El cupón no genera descuento adicional.')
        descuento+=d; usados.append(dict(codigo=codigo, descuento=d, minimo=c['minimo']))
    return base-descuento, usados
