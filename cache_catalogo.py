import re
import time
from copy import deepcopy
from threading import Lock

VIGENCIA_SEGUNDOS = 300

CARPETA = "application/vnd.google-apps.folder"
PDF = "application/pdf"

_bloqueo = Lock()
_cache = None
_raiz = None
_actualizado = None


def identificador_valido(valor):
    return (
        isinstance(valor, str)
        and re.fullmatch(
            r"[A-Za-z0-9_-]+", valor
        ) is not None
    )


def recorrer_metadatos(
    servicio,
    raiz,
    comprobar=None
):

    if comprobar is not None and not callable(comprobar):
        raise ValueError("Control no valido")

    def controlar():

        if comprobar is not None:
            comprobar()

    if not identificador_valido(raiz):
        raise ValueError("Raiz no valida")

    controlar()

    datos_raiz = servicio.files().get(
        fileId=raiz,
        fields="id,mimeType,trashed"
    ).execute()

    controlar()

    if (
        datos_raiz.get("id") != raiz
        or datos_raiz.get("trashed")
        or datos_raiz.get("mimeType") != CARPETA
    ):
        raise ValueError("Carpeta raiz no disponible")

    pendientes = [raiz]
    visitados = set()
    libros = {}

    while pendientes:

        controlar()

        carpeta = pendientes.pop()

        if carpeta in visitados:
            continue

        visitados.add(carpeta)

        token = None
        tokens_vistos = set()

        while True:

            controlar()

            respuesta = servicio.files().list(
                q=(
                    f"'{carpeta}' in parents "
                    "and trashed = false"
                ),
                fields=(
                    "nextPageToken,"
                    "incompleteSearch,"
                    "files(id,name,mimeType,"
                    "thumbnailLink,createdTime,"
                    "modifiedTime,trashed)"
                ),
                pageSize=100,
                pageToken=token
            ).execute()

            controlar()

            if respuesta.get("incompleteSearch"):
                raise RuntimeError(
                    "Catalogo incompleto"
                )

            for archivo in respuesta.get("files", []):

                controlar()

                identificador = archivo.get("id")

                if not identificador_valido(identificador):
                    raise ValueError(
                        "Identificador no valido"
                    )

                if archivo.get("trashed"):
                    continue

                tipo = archivo.get("mimeType")

                if tipo == CARPETA:

                    if identificador not in visitados:
                        pendientes.append(identificador)

                elif tipo == PDF:

                    libros[identificador] = {
                        "id": identificador,
                        "name": archivo["name"],
                        "mimeType": PDF,
                        "thumbnailLink": archivo.get(
                            "thumbnailLink"
                        ),
                        "createdTime": archivo.get(
                            "createdTime", ""
                        ),
                        "modifiedTime": archivo.get(
                            "modifiedTime", ""
                        )
                    }

            token = respuesta.get("nextPageToken")

            if not token:
                break

            if token in tokens_vistos:
                raise RuntimeError(
                    "Paginacion repetida"
                )

            tokens_vistos.add(token)

    controlar()

    return list(libros.values())


def obtener_catalogo(
    crear_servicio,
    raiz,
    forzar=False
):

    global _cache, _raiz, _actualizado

    if not identificador_valido(raiz):
        raise ValueError("Raiz no valida")

    with _bloqueo:

        ahora = time.monotonic()

        vigente = (
            _cache is not None
            and _raiz == raiz
            and _actualizado is not None
            and 0 <= ahora - _actualizado
            < VIGENCIA_SEGUNDOS
        )

        if vigente and not forzar:
            return deepcopy(_cache)

        if forzar:
            _cache = None
            _raiz = None
            _actualizado = None

        servicio = crear_servicio()

        nuevos_datos = recorrer_metadatos(
            servicio,
            raiz
        )

        _cache = deepcopy(nuevos_datos)
        _raiz = raiz
        _actualizado = time.monotonic()

        return deepcopy(_cache)


def invalidar():

    global _cache, _raiz, _actualizado

    with _bloqueo:

        _cache = None
        _raiz = None
        _actualizado = None


def estado():

    with _bloqueo:

        antiguedad = (
            None
            if _actualizado is None
            else max(
                0,
                time.monotonic() - _actualizado
            )
        )

        return {
            "disponible": _cache is not None,
            "vigente": (
                _cache is not None
                and antiguedad is not None
                and antiguedad < VIGENCIA_SEGUNDOS
            ),
            "cantidad_libros": (
                len(_cache)
                if _cache is not None
                else 0
            ),
            "antiguedad_segundos": (
                antiguedad
            ),
            "vigencia_segundos": (
                VIGENCIA_SEGUNDOS
            )
        }