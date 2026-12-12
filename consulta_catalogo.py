from copy import deepcopy

import catalogo_compartido as catalogo
import validacion_catalogo as validacion

from storage import load_documents_with_clock


DOC_CATALOGO = catalogo.DOC
DOC_NOVEDADES = "novedades_v1"
DOC_PRECIOS = "precios_libros"
DOC_DATOS = "datos_libros"


def documentos_iniciales():

    return {
        DOC_CATALOGO: catalogo.estado_inicial(),
        DOC_NOVEDADES: {},
        DOC_PRECIOS: {},
        DOC_DATOS: {}
    }


def preparar_consulta(docs, raiz, ahora):

    if not validacion.identificador_valido(raiz):

        raise ValueError("Raiz no valida")

    if not validacion.tiempo_valido(ahora):

        raise ValueError("Tiempo no valido")

    if not isinstance(docs, dict):

        raise ValueError("Documentos no validos")

    if set(docs) != set(documentos_iniciales()):

        raise ValueError("Documentos incompletos")

    estado = docs[DOC_CATALOGO]

    novedades = docs[DOC_NOVEDADES]

    precios = docs[DOC_PRECIOS]

    datos = docs[DOC_DATOS]

    if not all(
        isinstance(d, dict)
        for d in (
            estado,
            novedades,
            precios,
            datos
        )
    ):

        raise ValueError(
            "Contenido de documentos incorrecto"
        )

    if not catalogo.vigente(
        estado,
        raiz,
        ahora=ahora
    ):

        return None

    version = estado["version"]

    version_novedades = novedades.get(
        "version_catalogo"
    )

    if (
        type(version_novedades) is not int
        or version_novedades != version
    ):

        return None

    libros = validacion.validar_libros(
        estado["libros"]
    )

    por_id = {
        libro["id"]: libro
        for libro in libros
    }

    activos = novedades.get(
        "activos",
        []
    )

    if not isinstance(activos, list):

        raise ValueError(
            "Novedades no validas"
        )

    if len(activos) > 20:

        raise ValueError(
            "Capacidad de novedades excedida"
        )

    if not all(
        validacion.identificador_valido(i)
        for i in activos
    ):

        raise ValueError(
            "Identificador de novedad incorrecto"
        )

    if len(activos) != len(set(activos)):

        raise ValueError(
            "Novedades duplicadas"
        )

    if any(
        i not in por_id
        for i in activos
    ):

        raise ValueError(
            "Novedad fuera del catalogo"
        )

    seleccionados = [
        deepcopy(por_id[i])
        for i in activos
    ]

    return {
        "version": version,
        "raiz": raiz,
        "actualizado": estado["actualizado"],
        "libros": deepcopy(libros),
        "novedades": seleccionados,
        "destacados": deepcopy(
            seleccionados[:4]
        ),
        "precios": deepcopy(precios),
        "datos": deepcopy(datos)
    }


def consultar(raiz):

    if not validacion.identificador_valido(raiz):

        raise ValueError("Raiz no valida")

    docs, ahora = load_documents_with_clock(
        documentos_iniciales()
    )

    return preparar_consulta(
        docs,
        raiz,
        ahora
    )