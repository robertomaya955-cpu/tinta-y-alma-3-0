from datetime import datetime, timezone, timedelta
from copy import deepcopy
from cupones import centavos, crear
from recompensas import UMBRAL, VALOR, MINIMO, estado_inicial
from storage import load_document, update_document, update_documents

DOC = 'recompensas_v1'


def aplicar_pago(docs, pedido, cancelar=False):
    pedidos = docs['pedidos']
    estado = docs[DOC]
    cupones = docs['cupones_v1']

    previo = next(
        (p for p in pedidos if p['id'] == pedido['id']),
        None
    )

    if not previo:
        raise ValueError('Pedido inexistente')

    if not cancelar and (
        previo.get('estado_pago') == 'Pagado'
        or (
            not previo.get('estado_pago')
            and previo.get('estado', '').casefold()
            in ('pagado', 'enviado', 'entregado')
        )
    ):
        raise ValueError('Pago ya confirmado')

    if (
        not cancelar
        and previo.get('estado_pago') == 'Cancelado'
        and previo.get('cupones')
    ):
        raise ValueError(
            'Crea un pedido nuevo para reutilizar cupones'
        )

    registro = estado['compras_procesadas']
    no_elegibles = estado.setdefault('compras_no_elegibles', {})
    pid = pedido['id']
    cid = pedido.get('cliente_id')

    pendientes = estado.setdefault(
        'recompensas_por_revertir', {}
    )

    activo = estado['configuracion']['activo']
    anterior = registro.get(pid, {})

    # Validacion de integridad historica.
    # Seguridad de la Etapa 17.

    if pid in registro:
        propietario = anterior.get('cliente_id')

        if (
            not propietario
            or propietario != cid
            or propietario != previo.get('cliente_id')
        ):
            raise ValueError(
                'Inconsistencia en el cliente historico. '
                'Requiere revision administrativa.'
            )

        if propietario not in estado['clientes']:
            raise ValueError(
                'Cliente historico inexistente. '
                'Requiere revision administrativa.'
            )

        codigos_historicos = anterior.get('codigos', [])
        compensados_historicos = anterior.get(
            'cupones_compensados', []
        )

        if len(codigos_historicos) != len(set(codigos_historicos)):
            raise ValueError(
                'Codigos historicos duplicados. '
                'Requiere revision administrativa.'
            )

        if not set(compensados_historicos).issubset(
            set(codigos_historicos)
        ):
            raise ValueError(
                'Compensacion historica inconsistente. '
                'Requiere revision administrativa.'
            )

        for codigo in codigos_historicos:
            coincidencias = [
                c for c in cupones
                if c.get('codigo') == codigo
            ]

            if len(coincidencias) != 1:
                raise ValueError(
                    'Cupon historico faltante o duplicado. '
                    'Requiere revision administrativa.'
                )

            cupon_historico = coincidencias[0]

            if (
                cupon_historico.get('cliente_id') != propietario
                or cupon_historico.get('origen') != 'club'
            ):
                raise ValueError(
                    'Cupon historico inconsistente. '
                    'Requiere revision administrativa.'
                )

    if pid not in registro and pid not in no_elegibles:
        motivo = None
        cid_historico = cid
        if previo.get('estado_pago') == 'Pagado' or previo.get('pago_confirmado_en') or (not previo.get('estado_pago') and previo.get('estado', '').casefold() in ('pagado', 'enviado', 'entregado')):
            cid_historico = previo.get('cliente_id')
            if previo.get('es_prueba'):
                motivo = 'pedido_prueba'
            elif not previo.get('cliente_id'):
                motivo = 'sin_cliente'
            elif previo.get('cupones'):
                motivo = 'uso_cupon'
            else:
                motivo = 'historico_sin_acreditacion'
        elif not cancelar:
            if pedido.get('es_prueba'):
                motivo = 'pedido_prueba'
            elif not cid:
                motivo = 'sin_cliente'
            elif pedido.get('cupones'):
                motivo = 'uso_cupon'
            elif not activo:
                motivo = 'club_desactivado'
        if motivo:
            no_elegibles[pid] = {'cliente_id': cid_historico, 'motivo': motivo}

    recuperacion = bool(
        anterior.get('revertido')
        and anterior.get('cliente_id') == cid
    )

    if (
        cancelar
        and pid in registro
        and not registro[pid].get('revertido')
    ):
        r = registro[pid]
        cliente = estado['clientes'][r['cliente_id']]
        recuperado = 0

        ocupados = {
            c['codigo']
            for p in pedidos
            if p.get('estado_pago') != 'Cancelado'
            for c in p.get('cupones', [])
        }

        compensados = []

        for c in cupones:
            if c['codigo'] in r['codigos'] and c['activo']:
                if c['codigo'] in ocupados:
                    pendientes[c['codigo']] = r['cliente_id']
                else:
                    c['activo'] = False
                    c['motivo_desactivacion'] = 'cancelacion'
                    c['pedido_desactivacion'] = pid
                    compensados.append(c['codigo'])
                    recuperado += UMBRAL

        cliente['saldo'] += recuperado - r['importe']
        r['revertido'] = True
        r['cupones_compensados'] = compensados

    elif (
        not cancelar
        and cid
        and not pedido.get('es_prueba')
        and (activo or recuperacion)
        and pid not in no_elegibles
        and not pedido.get('cupones')
        and (
            pid not in registro
            or recuperacion
        )
    ):
        importe = (
            anterior['importe']
            if recuperacion
            else centavos(pedido['total'])
        )

        cliente = estado['clientes'].setdefault(
            cid, {'saldo': 0, 'cupones': []}
        )

        cliente['saldo'] += importe
        codigos = []

        if recuperacion:
            anteriores = set(anterior.get('codigos', []))

            compensados = set(
                anterior.get('cupones_compensados', [])
            )

            ocupados = {
                c['codigo']
                for p in pedidos
                if p.get('estado_pago') != 'Cancelado'
                for c in p.get('cupones', [])
            }

            ahora = datetime.now(timezone.utc)

            for c in cupones:
                codigo = c['codigo']

                if (
                    codigo not in anteriores
                    or c.get('cliente_id') != cid
                    or c.get('origen') != 'club'
                ):
                    continue

                # Recuperar recompensas pendientes.
                # Correccion de la Etapa 15.

                if pendientes.get(codigo) == cid:
                    codigos.append(codigo)
                    pendientes.pop(codigo, None)
                    continue

                # Recuperar cupones originales cuando
                # el Club esta desactivado.
                # Correccion de la Etapa 16.

                if codigo in compensados:

                    if (
                        not c['activo']
                        and codigo not in ocupados
                        and c.get('motivo_desactivacion')
                        == 'cancelacion'
                        and c.get('pedido_desactivacion')
                        == pid
                        and datetime.fromisoformat(
                            c['vence']
                        ) > ahora
                    ):
                        cliente['saldo'] -= UMBRAL
                        c['activo'] = True

                        c.pop(
                            'motivo_desactivacion', None
                        )

                        c.pop(
                            'pedido_desactivacion', None
                        )

                        codigos.append(codigo)

        # Generar recompensas nuevas solamente
        # cuando el Club esta activo.

        while activo and cliente['saldo'] >= UMBRAL:
            cliente['saldo'] -= UMBRAL

            c = crear(
                cid,
                'fijo',
                VALOR / 100,
                MINIMO / 100,
                datetime.now(timezone.utc) + timedelta(days=7),
                True
            )

            c['origen'] = 'club'
            cupones.append(c)
            codigos.append(c['codigo'])

        registro[pid] = {
            'cliente_id': cid,
            'importe': importe,
            'codigos': codigos,
            'revertido': False
        }

    docs['pedidos'] = [
        pedido if p['id'] == pid else p
        for p in pedidos
    ]

    if cancelar:
        liberados = {
            c['codigo']
            for c in previo.get('cupones', [])
        }

        ocupados = {
            c['codigo']
            for p in docs['pedidos']
            if p.get('estado_pago') != 'Cancelado'
            for c in p.get('cupones', [])
        }

        for r in registro.values():
            if r.get('revertido'):
                for codigo in r['codigos']:
                    if codigo in liberados:
                        pendientes.setdefault(
                            codigo, r['cliente_id']
                        )

        for c in cupones:
            codigo = c['codigo']
            propietario = pendientes.get(codigo)

            if (
                codigo in liberados
                and codigo not in ocupados
                and propietario
                and c.get('cliente_id') == propietario
                and c.get('origen') == 'club'
            ):
                if c['activo']:
                    c['activo'] = False

                    c['motivo_desactivacion'] = (
                        'cancelacion'
                    )

                    estado['clientes'][propietario]['saldo'] += UMBRAL

                    for origen, r in registro.items():
                        if (
                            r.get('revertido')
                            and r['cliente_id'] == propietario
                            and codigo in r['codigos']
                        ):
                            c['pedido_desactivacion'] = origen

                            compensados = r.setdefault(
                                'cupones_compensados', []
                            )

                            if codigo not in compensados:
                                compensados.append(codigo)

                            break

                pendientes.pop(codigo, None)

    return docs


def guardar_pago(pedido, cancelar=False, esperado=None):
    def aplicar(docs):
        actual = next((x for x in docs['pedidos'] if x.get('id') == pedido.get('id')), None)
        if esperado is not None and actual != esperado:
            raise ValueError('El pedido cambio. Actualiza la pagina y reintenta.')
        return aplicar_pago(docs, pedido, cancelar)
    return update_documents(
        {
            'pedidos': [],
            DOC: estado_inicial(),
            'cupones_v1': []
        },
        aplicar
    )


def estado():
    return load_document(DOC, estado_inicial())


def configurar(activo):
    def cambio(d):
        d['configuracion'].update(
            activo=activo,
            whatsapp_automatico=False
        )
        return d

    return update_document(
        DOC, estado_inicial(), cambio
    )


def ajustar(cid, importe, motivo, generar=False):
    if (
        not motivo.strip()
        or len(motivo) > 500
        or not importe
        or abs(importe) > 10000000000
    ):
        raise ValueError('Importe o motivo invalido')

    def cambio(d):
        if cid not in d['clientes_v2']['clientes']:
            raise ValueError('Cliente inexistente')

        e = d[DOC]

        c = e['clientes'].setdefault(
            cid, {'saldo': 0, 'cupones': []}
        )

        anterior = c['saldo']
        c['saldo'] += importe
        codigos = []

        if generar and importe > 0:
            while c['saldo'] >= UMBRAL:
                c['saldo'] -= UMBRAL

                cup = crear(
                    cid,
                    'fijo',
                    VALOR / 100,
                    MINIMO / 100,
                    datetime.now(timezone.utc) + timedelta(days=7),
                    True
                )

                cup['origen'] = 'club'
                d['cupones_v1'].append(cup)
                codigos.append(cup['codigo'])

        e.setdefault('ajustes', []).append(dict(
            cliente_id=cid,
            anterior=anterior,
            importe=importe,
            nuevo=c['saldo'],
            motivo=motivo,
            fecha=datetime.now(timezone.utc).isoformat(),
            administrador='Administrador compartido',
            codigos=codigos
        ))

        return d

    return update_documents(
        {
            DOC: estado_inicial(),
            'cupones_v1': [],
            'clientes_v2': {
                'siguiente': 1,
                'clientes': {}
            }
        },
        cambio
    )