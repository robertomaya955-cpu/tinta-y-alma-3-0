import math
import re
from urllib.parse import urlsplit

PDF = "application/pdf"


def identificador_valido(valor):

    return (
        isinstance(valor, str)
        and re.fullmatch(
            r"[A-Za-z0-9_-]{1,256}",
            valor
        ) is not None
    )


def token_valido(valor):

    return (
        isinstance(valor, str)
        and re.fullmatch(
            r"[a-f0-9]{64}",
            valor
        ) is not None
    )


def tiempo_valido(valor):

    return (
        type(valor) in (int, float)
        and 0 <= valor <= 253402300799
        and math.isfinite(valor)
    )


def texto_valido(valor, limite):

    return (
        isinstance(valor, str)
        and len(valor) <= limite
        and all(
            ord(c) >= 32
            and ord(c) != 127
            and not 0xD800 <= ord(c) <= 0xDFFF
            for c in valor
        )
    )


def miniatura_valida(valor):

    if valor is None:
        return True

    if not texto_valido(valor, 8192):
        return False

    if not valor or any(c.isspace() for c in valor):
        return False

    if "\\" in valor:
        return False

    try:

        url = urlsplit(valor)

        dominio = url.hostname or ""

        autorizado = (
            dominio == "googleusercontent.com"
            or dominio.endswith(".googleusercontent.com")
            or dominio == "drive.google.com"
        )

        return (
            url.scheme == "https"
            and autorizado
            and url.username is None
            and url.password is None
            and url.port in (None, 443)
        )

    except ValueError:

        return False


def validar_libros(libros):

    if not isinstance(libros, list):
        raise ValueError("Catalogo no valido")

    resultado = []
    identificadores = set()

    for libro in libros:

        if not isinstance(libro, dict):
            raise ValueError("Libro no valido")

        identificador = libro.get("id")

        if not identificador_valido(identificador):
            raise ValueError("Identificador no valido")

        if identificador in identificadores:
            raise ValueError("Libro duplicado")

        nombre = libro.get("name")

        if (
            not texto_valido(nombre, 4096)
            or not nombre.strip()
        ):
            raise ValueError("Nombre no valido")

        tipo = libro.get("mimeType", PDF)

        if tipo != PDF:
            raise ValueError("Archivo no PDF")

        creado = libro.get("createdTime", "")
        modificado = libro.get("modifiedTime", "")

        if not texto_valido(creado, 128):
            raise ValueError("Fecha de creacion no valida")

        if not texto_valido(modificado, 128):
            raise ValueError("Fecha de modificacion no valida")

        miniatura = libro.get("thumbnailLink")

        if not miniatura_valida(miniatura):
            miniatura = None

        resultado.append({
            "id": identificador,
            "name": nombre,
            "mimeType": PDF,
            "createdTime": creado,
            "modifiedTime": modificado,
            "thumbnailLink": miniatura
        })

        identificadores.add(identificador)

    return resultado