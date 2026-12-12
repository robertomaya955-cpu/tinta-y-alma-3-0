import time
import secrets
from copy import deepcopy
import validacion_catalogo as validacion

DOC = "catalogo_drive_v1"

VIGENCIA_SEGUNDOS = 300
RESERVA_SEGUNDOS = 120
MAX_ACTUALIZACION_SEGUNDOS = 900


def estado_inicial():

    return {
        "version": 0,
        "raiz": None,
        "actualizado": None,
        "libros": [],
        "reserva": None
    }


def vigente(estado, raiz, ahora=None):

    if ahora is None:
        ahora = time.time()

    if not validacion.tiempo_valido(ahora):
        raise ValueError("Tiempo no valido")

    actualizado = estado.get("actualizado")

    return (
        estado.get("raiz") == raiz
        and type(estado.get("version")) is int
        and estado["version"] > 0
        and validacion.tiempo_valido(actualizado)
        and isinstance(estado.get("libros"), list)
        and 0 <= ahora - actualizado
        < VIGENCIA_SEGUNDOS
    )


def reserva_activa(estado, ahora=None):

    if ahora is None:
        ahora = time.time()

    if not validacion.tiempo_valido(ahora):
        raise ValueError("Tiempo no valido")

    reserva = estado.get("reserva")

    if not isinstance(reserva, dict):
        return False

    inicio = reserva.get("inicio")
    vence = reserva.get("vence")
    inicio_original = reserva.get(
        "inicio_original", inicio
    )

    return (
        validacion.token_valido(reserva.get("token"))
        and validacion.tiempo_valido(inicio)
        and validacion.tiempo_valido(vence)
        and validacion.tiempo_valido(inicio_original)
        and inicio_original <= inicio <= ahora < vence
        and vence == min(
            inicio + RESERVA_SEGUNDOS,
            inicio_original + MAX_ACTUALIZACION_SEGUNDOS
        )
        and ahora < (
            inicio_original + MAX_ACTUALIZACION_SEGUNDOS
        )
    )


def reservar(estado, raiz, forzar=False, ahora=None):

    if ahora is None:
        ahora = time.time()

    if not validacion.tiempo_valido(ahora):
        raise ValueError("Tiempo no valido")

    if not validacion.identificador_valido(raiz):
        raise ValueError("Raiz no valida")

    estado = deepcopy(estado)

    if reserva_activa(estado, ahora):

        return estado, {
            "resultado": "OCUPADO"
        }

    if not forzar and vigente(estado, raiz, ahora):

        estado["reserva"] = None

        return estado, {
            "resultado": "VIGENTE",
            "version": estado["version"]
        }

    token = secrets.token_hex(32)

    estado["reserva"] = {
        "token": token,
        "raiz": raiz,
        "inicio": ahora,
        "inicio_original": ahora,
        "vence": ahora + RESERVA_SEGUNDOS
    }

    if forzar:
        estado["actualizado"] = None

    return estado, {
        "resultado": "RESERVADO",
        "token": token
    }


def publicar(estado, token, raiz, libros, ahora=None):

    if ahora is None:
        ahora = time.time()

    if not validacion.tiempo_valido(ahora):
        raise ValueError("Tiempo no valido")

    estado = deepcopy(estado)

    if not reserva_activa(estado, ahora):
        raise ValueError("Reserva vencida o inexistente")

    reserva = estado["reserva"]

    if (
        not validacion.token_valido(token)
        or not secrets.compare_digest(
            token,
            reserva["token"]
        )
    ):
        raise ValueError("Reserva incorrecta")

    if reserva["raiz"] != raiz:
        raise ValueError("Raiz incorrecta")

    libros = validacion.validar_libros(libros)

    version = estado.get("version", 0)

    if type(version) is not int or version < 0:
        raise ValueError("Version no valida")

    estado["version"] = version + 1
    estado["raiz"] = raiz
    estado["actualizado"] = ahora
    estado["libros"] = deepcopy(libros)
    estado["reserva"] = None

    return estado


def liberar(estado, token):

    estado = deepcopy(estado)

    reserva = estado.get("reserva")

    if not isinstance(reserva, dict):
        return estado

    anterior = reserva.get("token")

    if (
        validacion.token_valido(token)
        and validacion.token_valido(anterior)
        and secrets.compare_digest(token, anterior)
    ):
        estado["reserva"] = None

    return estado

def renovar_reserva(estado, token, raiz, ahora=None):

    if ahora is None:
        ahora = time.time()

    if not validacion.tiempo_valido(ahora):
        raise ValueError("Tiempo no valido")

    if not validacion.token_valido(token):
        raise ValueError("Token no valido")

    if not validacion.identificador_valido(raiz):
        raise ValueError("Raiz no valida")

    if not reserva_activa(estado, ahora):
        raise ValueError("Reserva vencida o inexistente")

    reserva = estado["reserva"]

    if not secrets.compare_digest(
        token,
        reserva["token"]
    ):
        raise ValueError("Reserva incorrecta")

    if reserva.get("raiz") != raiz:
        raise ValueError("Raiz incorrecta")

    inicio_original = reserva.get(
        "inicio_original",
        reserva["inicio"]
    )

    limite = (
        inicio_original
        + MAX_ACTUALIZACION_SEGUNDOS
    )

    if ahora >= limite:

        raise ValueError(
            "Limite maximo de actualizacion alcanzado"
        )

    vence = min(
        ahora + RESERVA_SEGUNDOS,
        limite
    )

    if not validacion.tiempo_valido(vence):
        raise ValueError("Vencimiento no valido")

    nuevo = deepcopy(estado)

    nuevo["reserva"]["inicio_original"] = (
        inicio_original
    )

    nuevo["reserva"]["inicio"] = ahora

    nuevo["reserva"]["vence"] = vence

    return nuevo