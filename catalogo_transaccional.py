import catalogo_compartido as catalogo
import validacion_catalogo as validacion
from copy import deepcopy
from storage import (
    load_document,
    update_document,
    load_document_with_clock,
    update_document_with_clock
)


def consultar_estado():

    return load_document(
        catalogo.DOC,
        catalogo.estado_inicial()
    )


def consultar_vigente(raiz):

    if not validacion.identificador_valido(raiz):
        raise ValueError("Raiz no valida")

    estado, ahora = load_document_with_clock(
        catalogo.DOC,
        catalogo.estado_inicial()
    )

    if not catalogo.vigente(estado, raiz, ahora=ahora):
        return None

    return {
        "version": estado["version"],
        "raiz": estado["raiz"],
        "actualizado": estado["actualizado"],
        "libros": deepcopy(estado["libros"])
    }


def reservar_actualizacion(raiz, forzar=False):

    if not validacion.identificador_valido(raiz):
        raise ValueError("Raiz no valida")

    if type(forzar) is not bool:
        raise ValueError("Opcion no valida")

    respuesta = {}

    def transformar(estado, ahora):

        nuevo, resultado = catalogo.reservar(
            estado,
            raiz,
            forzar=forzar,
            ahora=ahora
        )

        respuesta.update(resultado)

        return nuevo

    update_document_with_clock(
        catalogo.DOC,
        catalogo.estado_inicial(),
        transformar
    )

    return respuesta


def publicar_actualizacion(token, raiz, libros):

    if not validacion.token_valido(token):
        raise ValueError("Token no valido")

    if not validacion.identificador_valido(raiz):
        raise ValueError("Raiz no valida")

    libros = validacion.validar_libros(libros)

    def transformar(estado, ahora):

        return catalogo.publicar(
            estado,
            token,
            raiz,
            libros,
            ahora=ahora
        )

    estado = update_document_with_clock(
        catalogo.DOC,
        catalogo.estado_inicial(),
        transformar
    )

    return {
        "version": estado["version"],
        "cantidad_libros": len(estado["libros"]),
        "actualizado": estado["actualizado"]
    }


def liberar_actualizacion(token):

    if not validacion.token_valido(token):
        raise ValueError("Token no valido")

    respuesta = {"liberada": False}

    def transformar(estado, ahora):

        nuevo = catalogo.liberar(
            estado,
            token
        )

        respuesta["liberada"] = (
            estado.get("reserva") is not None
            and nuevo.get("reserva") is None
        )

        return nuevo

    update_document_with_clock(
        catalogo.DOC,
        catalogo.estado_inicial(),
        transformar
    )

    return respuesta["liberada"]


def informacion():

    estado, ahora = load_document_with_clock(
        catalogo.DOC,
        catalogo.estado_inicial()
    )

    raiz = estado.get("raiz")

    return {
        "version": estado.get("version", 0),
        "cantidad_libros": len(
            estado.get("libros", [])
        ),
        "actualizado": estado.get("actualizado"),
        "vigente": (
            validacion.identificador_valido(raiz)
            and catalogo.vigente(estado, raiz, ahora=ahora)
        ),
        "actualizando": catalogo.reserva_activa(
            estado,
            ahora=ahora
        ),
        "vigencia_segundos": (
            catalogo.VIGENCIA_SEGUNDOS
        ),
        "reserva_segundos": (
            catalogo.RESERVA_SEGUNDOS
        )
    }

def renovar_actualizacion(token, raiz):

    if not validacion.token_valido(token):
        raise ValueError("Token no valido")

    if not validacion.identificador_valido(raiz):
        raise ValueError("Raiz no valida")

    def transformar(estado, ahora):

        return catalogo.renovar_reserva(
            estado,
            token,
            raiz,
            ahora=ahora
        )

    estado = update_document_with_clock(
        catalogo.DOC,
        catalogo.estado_inicial(),
        transformar
    )

    return {
        "renovada": True,
        "vence": estado["reserva"]["vence"]
    }