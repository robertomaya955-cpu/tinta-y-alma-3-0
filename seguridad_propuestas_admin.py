from copy import deepcopy

import secrets

import sesiones_admin as sesiones
import propuestas_precios as propuestas

from storage import update_documents


def documentos_iniciales():

    return {
        sesiones.DOC: sesiones.estado_inicial(),
        propuestas.DOC: propuestas.estado_inicial()
    }


def exigir_sesion_activa(
    estado,
    token,
    ahora=None
):

    if not sesiones.identificador_valido(token):

        raise ValueError(
            "Sesion administrativa no valida"
        )

    momento = sesiones.instante(ahora)

    clave = sesiones.identificar(token)

    registro = estado.get(
        "sesiones", {}
    ).get(clave)

    if not sesiones.vigente(
        registro,
        momento
    ):

        raise ValueError(
            "Sesion administrativa no disponible"
        )

    return True


def crear_propuesta(token, resultado):

    clave = propuestas.propietario(token)

    if not isinstance(resultado, dict):

        raise ValueError(
            "Resultado no valido"
        )

    elementos = resultado.get("propuestas")

    if (
        not isinstance(elementos, list)
        or len(elementos) > propuestas.MAX_PROPUESTAS
    ):

        raise ValueError(
            "Cantidad de propuestas no valida"
        )

    datos = deepcopy(resultado)

    lote = {}

    def guardar(docs):

        ahora = sesiones.instante()

        exigir_sesion_activa(
            docs[sesiones.DOC],
            token,
            ahora
        )

        estado = docs[propuestas.DOC]

        propuestas.limpiar(
            estado,
            ahora
        )

        lotes = estado["lotes"]

        if (
            clave not in lotes
            and len(lotes) >= propuestas.MAX_SESIONES
        ):

            raise ValueError(
                "Demasiadas propuestas activas"
            )

        lote.update({
            "id": secrets.token_hex(16),
            "creado": ahora,
            "vence": ahora
            + propuestas.VIGENCIA_SEGUNDOS,
            "resultado": datos
        })

        lotes[clave] = deepcopy(lote)

        return docs

    update_documents(
        documentos_iniciales(),
        guardar
    )

    return deepcopy(lote)


def revocar_sesion_y_propuesta(
    token,
    token_anterior=None
):

    if not sesiones.identificador_valido(token):

        return {
            "sesion_revocada": False,
            "propuestas_eliminadas": 0
        }

    clave_sesion = sesiones.identificar(token)

    claves_propuestas = {
        propuestas.propietario(token)
    }

    if sesiones.identificador_valido(
        token_anterior
    ):

        claves_propuestas.add(
            propuestas.propietario(
                token_anterior
            )
        )

    resultado = {
        "sesion_revocada": False,
        "propuestas_eliminadas": 0
    }

    def guardar(docs):

        estado_sesiones = docs[sesiones.DOC]

        estado_propuestas = docs[propuestas.DOC]

        registro = estado_sesiones[
            "sesiones"
        ].pop(
            clave_sesion,
            None
        )

        resultado["sesion_revocada"] = (
            registro is not None
        )

        for clave in claves_propuestas:

            lote = estado_propuestas[
                "lotes"
            ].pop(
                clave,
                None
            )

            if lote is not None:

                resultado[
                    "propuestas_eliminadas"
                ] += 1

        return docs

    update_documents(
        documentos_iniciales(),
        guardar
    )

    return resultado