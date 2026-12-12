from collections import Counter

def ventas_por_libro(pedidos, pagado):
    c = Counter()
    for p in pedidos:
        if p.get('es_prueba') or not pagado(p) or str(p.get('estado','')).lower() in ('cancelado','reembolsado'): continue
        for item in p.get('productos',[]):
            if item.get('drive_id'): c[item['drive_id']] += int(item.get('cantidad',1))
    return c

def renovar(e, libros, ventas):

    capacidad = 20

    orden = sorted(
        libros,
        key=lambda b: (b["creado"], b["id"]),
        reverse=True
    )

    ids = list(dict.fromkeys(
        b["id"] for b in orden
    ))

    fechas = {}

    for b in orden:
        fechas.setdefault(
            b["id"],
            b["creado"]
        )

    if "conocidos" not in e:

        return dict(
            automatico=e.get("automatico", True),
            conocidos=ids,
            activos=ids[:capacidad]
        )

    activos = list(dict.fromkeys(
        i for i in e.get("activos", [])
        if i in fechas
    ))[:capacidad]

    if e.get("automatico", True):

        conocidos = set(e["conocidos"])

        nuevos = [
            i for i in ids
            if i not in conocidos
        ][:capacidad]

        protegidos = set(nuevos)

        anteriores = [
            i for i in activos
            if i not in protegidos
        ]

        espacios_anteriores = (
            capacidad - len(nuevos)
        )

        cantidad_retirar = max(
            0,
            len(anteriores) - espacios_anteriores
        )

        candidatos = sorted(
            anteriores,
            key=lambda i: (
                ventas.get(i, 0),
                fechas[i],
                i
            )
        )

        retirar = set(
            candidatos[:cantidad_retirar]
        )

        activos = [
            i for i in anteriores
            if i not in retirar
        ]

        activos.extend(nuevos)

        activos.sort(
            key=lambda i: (fechas[i], i),
            reverse=True
        )

        e["conocidos"] = sorted(
            conocidos | set(ids)
        )

    e["activos"] = activos[:capacidad]

    return e
