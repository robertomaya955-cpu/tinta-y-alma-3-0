from copy import deepcopy

import catalogo_compartido as catalogo
import validacion_catalogo as validacion

from novedades import renovar, ventas_por_libro

from storage import update_documents_with_clock


DOC_CATALOGO = catalogo.DOC
DOC_NOVEDADES = "novedades_v1"
DOC_PEDIDOS = "pedidos"


def documentos_iniciales():

    return {
        DOC_CATALOGO: catalogo.estado_inicial(),
        DOC_NOVEDADES: {},
        DOC_PEDIDOS: []
    }


def pago_confirmado(pedido):

    pago = str(
        pedido.get("estado_pago", "")
    ).casefold()

    if pago:

        return pago == "pagado"

    return str(
        pedido.get("estado", "")
    ).casefold() in (
        "pagado",
        "enviado",
        "entregado"
    )


def preparar_libros(archivos):

    archivos = validacion.validar_libros(
        archivos
    )

    return [
        {
            "id": archivo["id"],
            "creado": archivo.get(
                "createdTime", ""
            )
        }
        for archivo in archivos
    ]


def publicar_y_renovar(
    docs,
    token,
    raiz,
    archivos,
    ahora
):

    if not validacion.token_valido(token):

        raise ValueError(
            "Token no valido"
        )

    if not validacion.identificador_valido(raiz):

        raise ValueError(
            "Raiz no valida"
        )

    if not validacion.tiempo_valido(ahora):

        raise ValueError(
            "Tiempo no valido"
        )

    docs = deepcopy(docs)

    archivos = validacion.validar_libros(
        archivos
    )

    nuevo_catalogo = catalogo.publicar(
        docs[DOC_CATALOGO],
        token,
        raiz,
        archivos,
        ahora=ahora
    )

    libros = preparar_libros(
        nuevo_catalogo["libros"]
    )

    ventas = ventas_por_libro(
        docs[DOC_PEDIDOS],
        pago_confirmado
    )

    novedades = renovar(
        docs[DOC_NOVEDADES],
        libros,
        ventas
    )

    novedades["version_catalogo"] = (
        nuevo_catalogo["version"]
    )

    docs[DOC_CATALOGO] = nuevo_catalogo

    docs[DOC_NOVEDADES] = novedades

    return docs


def publicar_actualizacion_atomica(
    token,
    raiz,
    archivos
):

    if not validacion.token_valido(token):

        raise ValueError(
            "Token no valido"
        )

    if not validacion.identificador_valido(raiz):

        raise ValueError(
            "Raiz no valida"
        )

    archivos = validacion.validar_libros(
        archivos
    )

    def transformar(docs, ahora):

        return publicar_y_renovar(
            docs,
            token,
            raiz,
            archivos,
            ahora
        )

    docs = update_documents_with_clock(
        documentos_iniciales(),
        transformar
    )

    estado_catalogo = docs[DOC_CATALOGO]

    estado_novedades = docs[DOC_NOVEDADES]

    return {
        "version": estado_catalogo["version"],
        "actualizado": estado_catalogo["actualizado"],
        "cantidad_libros": len(
            estado_catalogo["libros"]
        ),
        "cantidad_novedades": len(
            estado_novedades["activos"]
        ),
        "version_novedades": (
            estado_novedades["version_catalogo"]
        )
    }