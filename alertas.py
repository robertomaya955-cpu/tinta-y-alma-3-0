from datetime import datetime, timezone, timedelta

TIPOS=('recompensa','vencimiento','novedad','oferta')
DOC='alertas_v1'
DEFAULT={'preferencias':{},'leidas':{}}

def avisos(cupones,pedidos,cid,ahora=None):
    ahora=ahora or datetime.now(timezone.utc)
    ocupados={x['codigo'] for p in pedidos if p.get('estado_pago')!='Cancelado' for x in p.get('cupones',[])}
    resultado=[]
    for c in cupones:
        if c.get('origen')!='club' or c.get('cliente_id')!=cid or not c.get('activo') or c['codigo'] in ocupados: continue
        vence=datetime.fromisoformat(c['vence'])
        if vence<=ahora: continue
        resultado.append(dict(id='recompensa:'+c['codigo'],tipo='recompensa',texto='Ganaste un cupón de $2.000,00: '+c['codigo'],vence=c['vence']))
        if vence-ahora<=timedelta(hours=24):
            resultado.append(dict(id='vencimiento:'+c['codigo'],tipo='vencimiento',texto='Tu cupón vence dentro de 24 horas: '+c['codigo'],vence=c['vence']))
    return resultado
