import validacion_catalogo as validacion


ACCIONES = {
    "actualizar_catalogo_ahora": set(),
    "guardar_configuracion": {"automatico"},
    "agregar_libro": {"agregar"},
    "quitar": set(),
    "guardar_precio": {"precio"}
}


def validar_accion(formulario):

    acciones = [
        nombre
        for nombre in ACCIONES
        if nombre in formulario
    ]

    if len(acciones) != 1:

        raise ValueError(
            "Debe realizarse una sola accion"
        )

    accion = acciones[0]

    permitidos = (
        {"csrf", accion}
        | ACCIONES[accion]
    )

    if set(formulario.keys()) - permitidos:

        raise ValueError(
            "Campos no permitidos"
        )

    for campo in formulario.keys():

        if len(formulario.getlist(campo)) != 1:

            raise ValueError(
                "Campos duplicados"
            )

    if not formulario.get("csrf"):

        raise ValueError(
            "Token ausente"
        )

    valor = formulario.get(accion, "")

    if accion in (
        "actualizar_catalogo_ahora",
        "guardar_configuracion",
        "agregar_libro"
    ):

        if valor != "1":

            raise ValueError(
                "Accion no valida"
            )

    if accion == "guardar_configuracion":

        automatico = formulario.getlist(
            "automatico"
        )

        if automatico not in ([], ["1"]):

            raise ValueError(
                "Configuracion no valida"
            )

    elif accion == "agregar_libro":

        identificador = formulario.get(
            "agregar", ""
        ).strip()

        if not validacion.identificador_valido(
            identificador
        ):

            raise ValueError(
                "Identificador no valido"
            )

    elif accion in (
        "quitar",
        "guardar_precio"
    ):

        if not validacion.identificador_valido(
            valor
        ):

            raise ValueError(
                "Identificador no valido"
            )

    if accion == "guardar_precio":

        precio = formulario.get(
            "precio", ""
        )

        if not precio or len(precio) > 32:

            raise ValueError(
                "Precio no valido"
            )

    return accion