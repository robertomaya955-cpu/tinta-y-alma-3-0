from datetime import datetime, timezone, timedelta
from urllib.parse import quote
import re

TIPOS=('recompensa','vencimiento','novedad','oferta')
DOC='comunicaciones_v1'
DEFAULT={'mensajes':{},'consentimientos':{}}

def telefono(c):
    t=re.sub(r'[\s()+-]','',c.get('telefono',''))
    return t if re.fullmatch(r'[1-9][0-9]{7,14}',t) else ''

def permitido(d,c,tipo):
    p=d['consentimientos'].get(c['id'],{})
    return bool(telefono(c) and p.get('telefono')==telefono(c) and tipo in p.get('tipos',[]))

def sincronizar(d,clientes,cupones,pedidos,ahora=None):
    ahora=ahora or datetime.now(timezone.utc)
    usados={x['codigo'] for p in pedidos if p.get('estado_pago')!='Cancelado' for x in p.get('cupones',[])}
    validos={x['codigo']:x for x in cupones if x.get('origen')=='club' and x['activo'] and x['codigo'] not in usados and datetime.fromisoformat(x['vence'])>ahora}
    for m in d['mensajes'].values():
        if m['estado']=='pendiente' and (not permitido(d,clientes.get(m['cid'],{'id':m['cid']}),m['tipo']) or (m.get('codigo') and m['codigo'] not in validos)):
            m.update(estado='cancelado',motivo='Consentimiento retirado o cupón no disponible',actualizado=ahora.isoformat())
    for codigo,x in validos.items():
        c=clientes.get(x['cliente_id']); vence=datetime.fromisoformat(x['vence'])
        if not c: continue
        for tipo in ('recompensa','vencimiento'):
            if not permitido(d,c,tipo) or (tipo=='vencimiento' and vence-ahora>timedelta(hours=24)): continue
            key=tipo+':'+codigo
            texto=f"Hola, {c['nombre']}. " + ('¡Ganaste un cupón de $2.000!' if tipo=='recompensa' else 'Tu cupón de $2.000 vence pronto.') + f" Código: {codigo}. Vence: {vence.astimezone(timezone(timedelta(hours=-3))):%d/%m/%Y %H:%M} (Argentina). Compra mínima $5.000. Tinta y Alma."
            d['mensajes'].setdefault(key,dict(cid=c['id'],tipo=tipo,codigo=codigo,texto=texto,estado='pendiente',creado=ahora.isoformat()))
    return d

def enlace(c,m):
    return 'https://wa.me/'+telefono(c)+'?text='+quote(m['texto'],safe='')
