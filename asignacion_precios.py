from precios_automaticos import (
    calcular_precio,
    contar_paginas,
    recorrer_catalogo,
)

from storage import load_document, update_documents

DOC_PRECIOS = "precios_libros"
DOC_PAGINAS = "paginas_libros_v1"
DOC_NOVEDADES = "novedades_v1"


def analizar_lote(servicio, carpeta_raiz,
                  limite=25, reintentar=False):

    precios = load_document(DOC_PRECIOS, {})
    cache = load_document(DOC_PAGINAS, {})
    novedades = load_document(DOC_NOVEDADES, {})

    if "conocidos" not in novedades:
        raise ValueError("Inicializar Novedades primero")

    activos = set(novedades.get("activos", []))
    conocidos = set(novedades["conocidos"])

    resultado = {
        "propuestas": [],
        "errores": [],
        "analizados": 0,
        "con_precio": 0,
        "novedades": 0,
        "pendientes": 0,
    }

    registros = {}

    for archivo in recorrer_catalogo(
        servicio, carpeta_raiz
    ):
        fid = archivo["id"]
        fecha = archivo.get("modifiedTime", "")

        if fid in activos or fid not in conocidos:
            resultado["novedades"] += 1
            continue

        if fid in precios:
            resultado["con_precio"] += 1
            continue

        anterior = cache.get(fid, {})

        if (
            anterior.get("error")
            and anterior.get("modificado") == fecha
            and not reintentar
        ):
            resultado["errores"].append(
                archivo["name"]
            )
            continue

        if resultado["analizados"] >= limite:
            resultado["pendientes"] += 1
            continue

        resultado["analizados"] += 1

        try:
            if (
                fecha
                and anterior.get("modificado") == fecha
                and type(anterior.get("paginas")) is int
                and anterior["paginas"] > 0
            ):
                paginas = anterior["paginas"]
            else:
                paginas = contar_paginas(
                    servicio, fid
                )

            precio = calcular_precio(paginas)

            registros[fid] = {
                "paginas": paginas,
                "modificado": fecha,
                "nombre": archivo["name"],
            }

            resultado["propuestas"].append({
                "id": fid,
                "nombre": archivo["name"],
                "paginas": paginas,
                "precio": precio,
                "modificado": fecha,
            })

        except Exception:
            registros[fid] = {
                "error": True,
                "modificado": fecha,
                "nombre": archivo["name"],
            }

            resultado["errores"].append(
                archivo["name"]
            )

    if registros:
        def guardar(docs):
            docs[DOC_PAGINAS].update(registros)
            return docs

        update_documents(
            {DOC_PAGINAS: {}},
            guardar,
        )

    return resultado


def aplicar_propuestas(docs, archivos, propuestas):

    resultado = {
        "asignados": 0,
        "omitidos": 0,
    }

    precios = docs[DOC_PRECIOS]
    cache = docs[DOC_PAGINAS]
    estado = docs[DOC_NOVEDADES]

    activos = set(estado.get("activos", []))
    conocidos = set(estado.get("conocidos", []))

    for propuesta in propuestas:

        if not isinstance(propuesta, dict):
            resultado["omitidos"] += 1
            continue

        fid = propuesta.get("id")

        if not isinstance(fid, str) or not fid:
            resultado["omitidos"] += 1
            continue

        registro = cache.get(fid, {})
        archivo = archivos.get(fid, {})

        if (
            not archivo
            or fid in precios
            or fid in activos
            or fid not in conocidos
            or not isinstance(registro, dict)
            or registro.get("error")
            or not propuesta.get("modificado")
            or archivo.get("modifiedTime")
               != propuesta.get("modificado")
            or registro.get("modificado")
               != propuesta.get("modificado")
            or type(registro.get("paginas")) is not int
            or registro["paginas"] <= 0
            or type(propuesta.get("paginas")) is not int
            or registro["paginas"]
               != propuesta["paginas"]
        ):

            resultado["omitidos"] += 1
            continue

        precios[fid] = calcular_precio(
            registro["paginas"]
        )

        resultado["asignados"] += 1

    return resultado


def confirmar_lote(servicio, carpeta_raiz, propuestas):

    archivos = {
        a["id"]: a
        for a in recorrer_catalogo(
            servicio, carpeta_raiz
        )
    }

    resultado = {}

    def guardar(docs):

        resultado.update(
            aplicar_propuestas(
                docs,
                archivos,
                propuestas
            )
        )

        return docs

    update_documents(
        {
            DOC_PRECIOS: {},
            DOC_PAGINAS: {},
            DOC_NOVEDADES: {},
        },
        guardar
    )

    return resultado


def confirmar_propuesta(
    servicio,
    carpeta_raiz,
    token,
    lote_id
):

    import propuestas_precios as pp

    lote = pp.consultar(token)

    if not lote or lote.get("id") != lote_id:

        raise ValueError(
            "Propuesta no disponible"
        )

    archivos = {
        a["id"]: a
        for a in recorrer_catalogo(
            servicio,
            carpeta_raiz
        )
    }

    resultado = {}

    def guardar(docs):

        ahora = pp.instante()

        lote_actual = pp.obtener_para_confirmar(
            docs[pp.DOC],
            token,
            lote_id,
            ahora
        )

        propuestas = lote_actual["resultado"]["propuestas"]

        if (
            not isinstance(propuestas, list)
            or len(propuestas) > pp.MAX_PROPUESTAS
        ):

            raise ValueError(
                "Propuestas no validas"
            )

        resultado.update(
            aplicar_propuestas(
                docs,
                archivos,
                propuestas
            )
        )

        docs[pp.DOC] = pp.consumir(
            docs[pp.DOC],
            token,
            lote_id,
            ahora
        )

        docs[pp.DOC] = pp.limpiar(
            docs[pp.DOC],
            ahora
        )

        return docs

    update_documents(
        {
            DOC_PRECIOS: {},
            DOC_PAGINAS: {},
            DOC_NOVEDADES: {},
            pp.DOC: pp.estado_inicial(),
        },
        guardar
    )

    return resultado



def confirmar_propuesta_segura(
    servicio,
    carpeta_raiz,
    token,
    lote_id
):

    import propuestas_precios as pp
    import sesiones_admin as sesiones
    import seguridad_propuestas_admin as seguridad

    if not sesiones.activa(token):

        raise ValueError(
            "Sesion administrativa no disponible"
        )

    lote = pp.consultar(token)

    if not lote or lote.get("id") != lote_id:

        raise ValueError(
            "Propuesta no disponible"
        )

    archivos = {
        a["id"]: a
        for a in recorrer_catalogo(
            servicio,
            carpeta_raiz
        )
    }

    resultado = {}

    def guardar(docs):

        ahora = sesiones.instante()

        seguridad.exigir_sesion_activa(
            docs[sesiones.DOC],
            token,
            ahora
        )

        lote_actual = pp.obtener_para_confirmar(
            docs[pp.DOC],
            token,
            lote_id,
            ahora
        )

        propuestas = lote_actual[
            "resultado"
        ]["propuestas"]

        if (
            not isinstance(propuestas, list)
            or len(propuestas) > pp.MAX_PROPUESTAS
        ):

            raise ValueError(
                "Propuestas no validas"
            )

        resultado.update(
            aplicar_propuestas(
                docs,
                archivos,
                propuestas
            )
        )

        docs[pp.DOC] = pp.consumir(
            docs[pp.DOC],
            token,
            lote_id,
            ahora
        )

        docs[pp.DOC] = pp.limpiar(
            docs[pp.DOC],
            ahora
        )

        return docs

    update_documents(
        {
            DOC_PRECIOS: {},
            DOC_PAGINAS: {},
            DOC_NOVEDADES: {},
            pp.DOC: pp.estado_inicial(),
            sesiones.DOC: sesiones.estado_inicial()
        },
        guardar
    )

    return resultado
