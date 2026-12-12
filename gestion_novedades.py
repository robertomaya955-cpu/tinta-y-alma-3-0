from copy import deepcopy

import catalogo_compartido as catalogo
import validacion_catalogo as validacion

from storage import update_documents_with_clock


DOC_CATALOGO = catalogo.DOC

DOC_NOVEDADES = "novedades_v1"

MAX_NOVEDADES = 20


def documentos_iniciales():

    return {
        DOC_CATALOGO: catalogo.estado_inicial(),
        DOC_NOVEDADES: {}
    }


def configurar(estado, automatico):

    if not isinstance(estado, dict):

        raise ValueError(
            "Estado de novedades no valido"
        )

    if type(automatico) is not bool:

        raise ValueError(
            "Configuracion no valida"
        )

    nuevo = deepcopy(estado)

    nuevo["automatico"] = automatico

    return nuevo


def retirar(estado, identificador):

    if not isinstance(estado, dict):

        raise ValueError(
            "Estado de novedades no valido"
        )

    if not validacion.identificador_valido(
        identificador
    ):

        raise ValueError(
            "Identificador no valido"
        )

    nuevo = deepcopy(estado)

    activos = nuevo.get("activos", [])

    if not isinstance(activos, list):

        raise ValueError(
            "Novedades no validas"
        )

    if identificador not in activos:

        raise ValueError(
            "El libro no pertenece a novedades"
        )

    nuevo["activos"] = [
        i for i in activos
        if i != identificador
    ]

    return nuevo


def agregar(docs, raiz, identificador, ahora):

    if not validacion.identificador_valido(raiz):

        raise ValueError(
            "Raiz no valida"
        )

    if not validacion.identificador_valido(
        identificador
    ):

        raise ValueError(
            "Identificador no valido"
        )

    if not validacion.tiempo_valido(ahora):

        raise ValueError(
            "Tiempo no valido"
        )

    nuevo = deepcopy(docs)

    estado = nuevo[DOC_CATALOGO]

    novedades = nuevo[DOC_NOVEDADES]

    if not catalogo.vigente(
        estado,
        raiz,
        ahora=ahora
    ):

        raise ValueError(
            "El catalogo debe actualizarse primero"
        )

    version = novedades.get(
        "version_catalogo"
    )

    if (
        type(version) is not int
        or version != estado["version"]
    ):

        raise ValueError(
            "Version de novedades incompatible"
        )

    libros = validacion.validar_libros(
        estado["libros"]
    )

    disponibles = {
        libro["id"]
        for libro in libros
    }

    if identificador not in disponibles:

        raise ValueError(
            "El libro no pertenece al catalogo vigente"
        )

    activos = novedades.get(
        "activos",
        []
    )

    conocidos = novedades.get(
        "conocidos",
        []
    )

    if not isinstance(activos, list):

        raise ValueError(
            "Novedades no validas"
        )

    if not isinstance(conocidos, list):

        raise ValueError(
            "Historial no valido"
        )

    if not all(
        validacion.identificador_valido(i)
        for i in activos + conocidos
    ):

        raise ValueError(
            "Identificadores no validos"
        )

    if len(activos) != len(set(activos)):

        raise ValueError(
            "Novedades duplicadas"
        )

    if any(
        i not in disponibles
        for i in activos
    ):

        raise ValueError(
            "Novedades incompatibles con el catalogo"
        )

    if identificador in activos:

        raise ValueError(
            "El libro ya pertenece a novedades"
        )

    if len(activos) >= MAX_NOVEDADES:

        raise ValueError(
            "No hay lugares disponibles en novedades"
        )

    novedades["activos"] = [
        identificador
    ] + activos

    if identificador not in conocidos:

        novedades["conocidos"] = (
            conocidos + [identificador]
        )

    return nuevo


def guardar_configuracion(automatico):

    if type(automatico) is not bool:

        raise ValueError(
            "Configuracion no valida"
        )

    def transformar(docs, ahora):

        docs[DOC_NOVEDADES] = configurar(
            docs[DOC_NOVEDADES],
            automatico
        )

        return docs

    docs = update_documents_with_clock(
        {DOC_NOVEDADES: {}},
        transformar
    )

    return docs[DOC_NOVEDADES]


def retirar_libro(identificador):

    if not validacion.identificador_valido(
        identificador
    ):

        raise ValueError(
            "Identificador no valido"
        )

    def transformar(docs, ahora):

        docs[DOC_NOVEDADES] = retirar(
            docs[DOC_NOVEDADES],
            identificador
        )

        return docs

    docs = update_documents_with_clock(
        {DOC_NOVEDADES: {}},
        transformar
    )

    return docs[DOC_NOVEDADES]


def agregar_libro(raiz, identificador):

    if not validacion.identificador_valido(raiz):

        raise ValueError(
            "Raiz no valida"
        )

    if not validacion.identificador_valido(
        identificador
    ):

        raise ValueError(
            "Identificador no valido"
        )

    def transformar(docs, ahora):

        return agregar(
            docs,
            raiz,
            identificador,
            ahora
        )

    docs = update_documents_with_clock(
        documentos_iniciales(),
        transformar
    )

    return docs[DOC_NOVEDADES]