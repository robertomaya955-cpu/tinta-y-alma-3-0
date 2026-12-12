import hashlib
import secrets
import re
import time
import math

from storage import (
    load_document,
    update_document
)


DOC = "sesiones_admin_v1"

VIGENCIA_SEGUNDOS = 8 * 60 * 60

MAX_SESIONES = 100


def estado_inicial():

    return {
        "sesiones": {}
    }


def instante(ahora=None):

    valor = (
        time.time()
        if ahora is None
        else float(ahora)
    )

    if not math.isfinite(valor):

        raise ValueError(
            "Fecha no valida"
        )

    return valor


def identificador_valido(token):

    return (
        isinstance(token, str)
        and re.fullmatch(
            r"[0-9a-f]{64}",
            token
        ) is not None
    )


def identificar(token):

    if not identificador_valido(token):

        raise ValueError(
            "Sesion no valida"
        )

    return hashlib.sha256(
        token.encode("ascii")
    ).hexdigest()


def vigente(registro, ahora):

    if not isinstance(registro, dict):

        return False

    creado = registro.get("creado")

    vence = registro.get("vence")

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

    momento = instante(ahora)

    estado["sesiones"] = {
        clave: registro
        for clave, registro
        in estado.get("sesiones", {}).items()
        if vigente(registro, momento)
    }

    return estado


def crear(ahora=None):

    token = secrets.token_hex(32)

    clave = identificar(token)

    def guardar(estado):

        momento = instante(ahora)

        limpiar(
            estado,
            momento
        )

        sesiones = estado["sesiones"]

        if len(sesiones) >= MAX_SESIONES:

            raise ValueError(
                "Limite de sesiones alcanzado"
            )

        if clave in sesiones:

            raise RuntimeError(
                "Identificador duplicado"
            )

        sesiones[clave] = {
            "creado": momento,
            "vence": (
                momento + VIGENCIA_SEGUNDOS
            )
        }

        return estado

    update_document(
        DOC,
        estado_inicial(),
        guardar
    )

    return token


def activa(token, ahora=None):

    if not identificador_valido(token):

        return False

    clave = identificar(token)

    estado = load_document(
        DOC,
        estado_inicial()
    )

    momento = instante(ahora)

    registro = estado.get(
        "sesiones",
        {}
    ).get(clave)

    return vigente(
        registro,
        momento
    )


def revocar(token):

    if not identificador_valido(token):

        return False

    clave = identificar(token)

    resultado = {
        "revocada": False
    }

    def guardar(estado):

        limpiar(estado)

        registro = estado[
            "sesiones"
        ].pop(
            clave,
            None
        )

        resultado["revocada"] = (
            registro is not None
        )

        return estado

    update_document(
        DOC,
        estado_inicial(),
        guardar
    )

    return resultado["revocada"]


def revocar_todas():

    resultado = {
        "cantidad": 0
    }

    def guardar(estado):

        limpiar(estado)

        resultado["cantidad"] = len(
            estado["sesiones"]
        )

        estado["sesiones"] = {}

        return estado

    update_document(
        DOC,
        estado_inicial(),
        guardar
    )

    return resultado["cantidad"]


def eliminar_vencidas():

    return update_document(
        DOC,
        estado_inicial(),
        limpiar
    )