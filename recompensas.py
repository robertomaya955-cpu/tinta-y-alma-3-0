"""Pure reward calculation; not yet connected to checkout. Amounts in cents."""
from datetime import datetime, timedelta, timezone
import secrets

UMBRAL = 1_500_000
VALOR = 200_000
MINIMO = 500_000


def estado_inicial():
    return {
        'clientes': {},
        'compras_procesadas': {},
        'compras_no_elegibles': {},
        'configuracion': {
            'activo': False,
            'whatsapp_automatico': False
        }
    }
    return {'clientes': {}, 'compras_procesadas': {}, 'configuracion': {'activo': False, 'whatsapp_automatico': False}}


def acreditar(estado, cliente_id, pedido_id, importe_centavos, uso_cupon=False, ahora=None):
    if not cliente_id or not pedido_id or type(importe_centavos) is not int or importe_centavos < 0:
        raise ValueError('Datos de compra inválidos')
    if not estado['configuracion']['activo'] or pedido_id in estado['compras_procesadas']:
        return estado
    ahora = ahora or datetime.now(timezone.utc)
    cliente = estado['clientes'].setdefault(cliente_id, {'saldo': 0, 'cupones': []})
    estado['compras_procesadas'][pedido_id] = {'cliente_id': cliente_id, 'importe': importe_centavos, 'uso_cupon': uso_cupon}
    if uso_cupon:
        return estado
    cliente['saldo'] += importe_centavos
    while cliente['saldo'] >= UMBRAL:
        cliente['saldo'] -= UMBRAL
        cliente['cupones'].append({'codigo': secrets.token_hex(16).upper(), 'valor': VALOR, 'minimo': MINIMO, 'vence': (ahora + timedelta(days=7)).isoformat(), 'estado': 'disponible'})
    return estado
