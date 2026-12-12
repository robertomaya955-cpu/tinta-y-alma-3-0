from datetime import datetime, timezone


def estado_administrativo(pedido):
    pago_original = pedido.get("estado_pago", "")
    if pago_original not in ("", "Pendiente", "Pagado", "Cancelado"):
        return "inconsistente"
    pago = str(pedido.get("estado_pago") or "").strip().casefold()
    estado = str(pedido.get("estado") or "").strip().casefold()

    if pago == "cancelado":
        if estado not in ("pendiente", "pendiente de confirmación", "confirmado", "pagado", "enviado", "entregado", "cancelado"):
            return "inconsistente"
        return "cancelado"

    if estado == "cancelado":
        if pago:
            return "inconsistente"
        return "cancelado"

    if pago not in ("", "pendiente", "pagado"):
        return "inconsistente"

    if estado not in (
        "pendiente",
        "pendiente de confirmación",
        "confirmado",
        "pagado",
        "enviado",
        "entregado"
    ):
        return "desconocido"

    if pago == "pendiente" and estado in (
        "pagado", "enviado", "entregado"
    ):
        return "inconsistente"

    pagado = pago == "pagado" or (
        not pago and estado in (
            "pagado", "enviado", "entregado"
        )
    )

    if pagado:
        if estado == "entregado":
            return "entregado"

        if estado == "enviado":
            return "enviado"

        if estado == "pagado":
            return "pagado"

        return "inconsistente"

    if estado == "confirmado":
        return "confirmado"

    if estado in (
        "pendiente",
        "pendiente de confirmación"
    ):
        return "pendiente"

    return "desconocido"


def pedido_protegido(pedido):
    pid = pedido.get("id")

    if not isinstance(pid, str) or not pid.strip():
        return True

    return estado_administrativo(pedido) in (
        "desconocido",
        "inconsistente"
    )


def motivos_proteccion(pedido, historial):
    motivos = {}

    if pedido_protegido(pedido):
        motivos["integridad"] = (
            "Pedido protegido temporalmente. "
            "Se detectó una inconsistencia en sus datos. "
            "Por seguridad, las operaciones administrativas "
            "están deshabilitadas hasta su revisión."
        )

    pid = pedido.get("id")

    if not isinstance(pid, str):
        return motivos

    procesado = pid in historial.get(
        "compras_procesadas", {}
    )

    no_elegible = pid in historial.get(
        "compras_no_elegibles", {}
    )

    if procesado:
        motivos["clasificacion"] = (
            "Este pedido tiene historial protegido del Club. "
            "No se puede modificar su clasificación."
        )

    if (
        procesado
        or no_elegible
        or pedido.get("cupones")
        or pedido.get("pago_confirmado_en")
        or pedido.get("estado_pago") == "Pagado"
        or str(pedido.get("estado", "")).casefold()
        in ("pagado", "enviado", "entregado")
        or estado_administrativo(pedido)
        in ("pagado", "enviado", "entregado")
    ):
        motivos["eliminacion"] = (
            "Este pedido debe conservarse por su historial."
        )

    if estado_administrativo(pedido) == "cancelado":
        if pedido.get("cupones"):
            motivos["pago"] = (
                "Pedido cancelado con cupones. "
                "Para realizar una nueva compra, "
                "creá otro pedido."
            )

    return motivos


def acciones_permitidas(pedido, historial):
    if pedido_protegido(pedido):
        return set()

    estado = estado_administrativo(pedido)
    motivos = motivos_proteccion(pedido, historial)
    acciones = {"vincular_pdf"}

    if estado == "pendiente":
        acciones.update(
            ("confirmado", "pagado", "cancelar_pago")
        )

    elif estado == "confirmado":
        acciones.update(
            ("pagado", "cancelar_pago")
        )

    elif estado == "pagado":
        acciones.update(
            ("enviado", "entregado", "cancelar_pago")
        )

    elif estado == "enviado":
        acciones.update(
            ("entregado", "cancelar_pago")
        )

    elif estado == "entregado":
        acciones.add("cancelar_pago")

    elif estado == "cancelado":
        if not pedido.get("cupones"):
            acciones.add("pagado")

    if "clasificacion" not in motivos:
        if pedido.get("es_prueba"):
            acciones.add("marcar_real")
        else:
            acciones.add("marcar_prueba")

    if "eliminacion" not in motivos:
        acciones.add("eliminar_pedido")

    return acciones


def validar_accion(pedido, historial, accion):
    motivos = motivos_proteccion(pedido, historial)

    if "integridad" in motivos:
        raise ValueError(motivos["integridad"])

    if accion not in acciones_permitidas(pedido, historial):

        if accion in ("marcar_real", "marcar_prueba"):
            mensaje = motivos.get("clasificacion")

        elif accion == "eliminar_pedido":
            mensaje = motivos.get("eliminacion")

        elif accion == "pagado":
            mensaje = motivos.get("pago")

        else:
            mensaje = None

        raise ValueError(
            mensaje or
            "Esta acción no está permitida "
            "para el estado actual del pedido."
        )

    return True


def entrega_vigente(pedido, ahora=None):
    if pedido_protegido(pedido):
        return False

    if pedido.get("estado_pago") != "Pagado":
        return False

    if not pedido.get("token_descarga"):
        return False

    if estado_administrativo(pedido) not in (
        "pagado", "enviado", "entregado"
    ):
        return False

    try:
        vence = datetime.fromisoformat(
            pedido["descarga_vence_en"]
        )

        if vence.tzinfo is None:
            return False

        ahora = ahora or datetime.now(timezone.utc)

        return ahora < vence

    except (ValueError, TypeError, KeyError, OverflowError):
        return False