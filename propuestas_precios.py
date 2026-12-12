import hashlib
import math
import re
import secrets
import time

from copy import deepcopy
from storage import load_document, update_document


DOC = "propuestas_precios_v2"

VIGENCIA_SEGUNDOS = 1800

MAX_PROPUESTAS = 25

MAX_SESIONES = 100


def estado_inicial():

    return {"lotes": {}}


def propietario(token):

    if (
        not isinstance(token, str)
        or not re.fullmatch(r"[0-9a-f]{64}", token)
    ):

        raise ValueError("Sesion no valida")

    return hashlib.sha256(
        token.encode("ascii")
    ).hexdigest()


def instante(ahora=None):

    valor = time.time() if ahora is None else float(ahora)

    if not math.isfinite(valor):
        raise ValueError("Fecha no valida")

    return valor


def vigente(lote, ahora):

    if not isinstance(lote, dict):
        return False

    creado = lote.get("creado")
    vence = lote.get("vence")

    if (
        type(creado) not in (int, float)
        or type(vence) not in (int, float)
    ):
        return False

    return (
        math.isfinite(creado)
        and math.isfinite(vence)
        and creado <= ahora < vence
        and vence - creado == VIGENCIA_SEGUNDOS
    )


def limpiar(estado, ahora=None):

    ahora = instante(ahora)

    lotes = estado.get("lotes", {})

    estado["lotes"] = {
        clave: lote
        for clave, lote in lotes.items()
        if vigente(lote, ahora)
    }

    return estado


def crear(token, resultado, ahora=None):

    clave = propietario(token)

    if not isinstance(resultado, dict):

        raise ValueError(
            "Resultado no valido"
        )

    propuestas = resultado.get("propuestas")

    if (
        not isinstance(propuestas, list)
        or len(propuestas) > MAX_PROPUESTAS
    ):

        raise ValueError(
            "Cantidad de propuestas no valida"
        )

    datos = deepcopy(resultado)

    lote = {}

    def guardar(estado):

        momento = instante(ahora)

        limpiar(estado, momento)

        lotes = estado["lotes"]

        if (
            clave not in lotes
            and len(lotes) >= MAX_SESIONES
        ):

            raise ValueError(
                "Demasiadas propuestas activas"
            )

        lote.update({
            "id": secrets.token_hex(16),
            "creado": momento,
            "vence": momento + VIGENCIA_SEGUNDOS,
            "resultado": datos
        })

        lotes[clave] = deepcopy(lote)

        return estado

    update_document(
        DOC,
        estado_inicial(),
        guardar
    )

    return deepcopy(lote)


def consultar(token, ahora=None):

    clave = propietario(token)

    ahora = instante(ahora)

    estado = load_document(
        DOC,
        estado_inicial()
    )

    lote = estado.get("lotes", {}).get(clave)

    if not vigente(lote, ahora):

        return {}

    return deepcopy(lote)


def obtener_para_confirmar(
    estado,
    token,
    lote_id,
    ahora=None
):

    clave = propietario(token)

    ahora = instante(ahora)

    if (
        not isinstance(lote_id, str)
        or not re.fullmatch(r"[0-9a-f]{32}", lote_id)
    ):

        raise ValueError("Propuesta no valida")

    lote = estado.get("lotes", {}).get(clave)

    if not vigente(lote, ahora):

        raise ValueError("Propuesta vencida")

    if not secrets.compare_digest(
        lote["id"],
        lote_id
    ):

        raise ValueError("Propuesta no valida")

    return deepcopy(lote)


def consumir(
    estado,
    token,
    lote_id,
    ahora=None
):

    obtener_para_confirmar(
        estado,
        token,
        lote_id,
        ahora
    )

    clave = propietario(token)

    del estado["lotes"][clave]

    return estado


def eliminar(token):

    clave = propietario(token)

    def guardar(estado):

        limpiar(estado)

        estado["lotes"].pop(
            clave,
            None
        )

        return estado

    update_document(
        DOC,
        estado_inicial(),
        guardar
    )


def eliminar_vencidas():

    return update_document(
        DOC,
        estado_inicial(),
        limpiar
    )