from collections import Counter
from datetime import datetime, timezone, timedelta, date
from decimal import Decimal

TZ=timezone(timedelta(hours=-3))
def dia(valor):
    try:
        d=datetime.fromisoformat(valor)
        return (d.astimezone(TZ) if d.tzinfo else d).date()
    except (ValueError,TypeError):
        try: return datetime.strptime(valor,'%d/%m/%Y %H:%M').date()
        except (ValueError,TypeError): return None

def informe(pedidos, clientes, cupones, mensajes, metadata, pagado, inicio=None, fin=None, ahora=None):
    ahora=ahora or datetime.now(TZ)
    def dentro(v):
        d=dia(v); return d is not None and (inicio is None or d>=inicio) and (fin is None or d<=fin)
    ventas=[p for p in pedidos if not p.get('es_prueba') and pagado(p) and dentro(p.get('pago_confirmado_en') or p.get('creado'))]
    libros=Counter(); autores=Counter(); categorias=Counter(); packs=Counter(); periodos={k:Counter() for k in ('Día','Semana ISO','Mes','Año')}
    for p in ventas:
        d=dia(p.get('pago_confirmado_en') or p.get('creado')); importe=Decimal(str(p.get('total') or 0)); iso=d.isocalendar()
        for k,v in zip(periodos,(str(d),f'{iso.year}-S{iso.week:02}',str(d)[:7],str(d.year))): periodos[k][v]+=importe
        for x in p.get('productos',[]):
            n=int(x.get('cantidad',0)); nombre=x.get('nombre','Sin título')
            if x.get('pack_id'): packs[nombre]+=n; continue
            if not x.get('drive_id'): continue
            m=metadata.get(x['drive_id'],{}); libros[m.get('titulo') or nombre]+=n; autores[m.get('autor') or 'Sin registrar']+=n; categorias[m.get('categoria') or 'Sin registrar']+=n
    ocupados={x['codigo']:('Utilizado' if pagado(p) else 'Reservado') for p in pedidos if not p.get('es_prueba') and p.get('estado_pago')!='Cancelado' for x in p.get('cupones',[])}
    estados=Counter(); club=Counter()
    for c in cupones:
        estado=ocupados.get(c['codigo']) or ('Desactivado' if not c.get('activo') else 'Vencido' if datetime.fromisoformat(c['vence'])<=ahora else 'Disponible')
        estados[estado]+=1
        if c.get('origen')=='club': club[estado]+=1
    return {'Resumen del período':[('Pedidos cobrados',len(ventas)),('Ingresos ARS',float(sum(Decimal(str(p.get('total') or 0)) for p in ventas))),('Clientes compradores identificados',len({p['cliente_id'] for p in ventas if p.get('cliente_id')}))],**{k:[(a,float(b)) for a,b in sorted(v.items())] for k,v in periodos.items()},'Libros':libros.most_common(),'Autores':autores.most_common(),'Categorías':categorias.most_common(),'Packs':packs.most_common(),'Clientes (actual)':[('Registrados',len(clientes))],'Cupones (actual)':sorted(estados.items()),'Club (actual)':sorted(club.items()),'WhatsApp (período)':sorted(Counter(m.get('estado','Sin estado') for m in mensajes if dentro(m.get('creado'))).items())}
