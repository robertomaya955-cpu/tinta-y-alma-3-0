import io
from pypdf import PdfReader

ESCALA_PRECIOS = (
    (200, 2000),
    (400, 3000),
    (700, 4000),
    (1000, 5000),
)


def calcular_precio(paginas):
    if type(paginas) is not int or paginas <= 0:
        raise ValueError("Cantidad de paginas no valida")

    for limite, precio in ESCALA_PRECIOS:
        if paginas <= limite:
            return precio

    return 6000


def contar_paginas(servicio, file_id):
    contenido = servicio.files().get_media(
        fileId=file_id
    ).execute()

    lector = PdfReader(io.BytesIO(contenido))

    if lector.is_encrypted:
        if not lector.decrypt(""):
            raise ValueError("PDF protegido")

    paginas = len(lector.pages)

    if paginas <= 0:
        raise ValueError("PDF sin paginas")

    return paginas


def recorrer_catalogo(servicio, carpeta_raiz):
    pendientes = [carpeta_raiz]
    visitados = set()
    archivos = set()

    while pendientes:
        carpeta = pendientes.pop()

        if carpeta in visitados:
            continue

        visitados.add(carpeta)
        token = None

        while True:
            respuesta = servicio.files().list(
                q=f"'{carpeta}' in parents and trashed = false",
                fields=(
                    "nextPageToken,"
                    "files(id,name,mimeType,modifiedTime)"
                ),
                pageSize=100,
                pageToken=token
            ).execute()

            for archivo in respuesta.get("files", []):
                tipo = archivo.get("mimeType")

                if tipo == "application/vnd.google-apps.folder":
                    pendientes.append(archivo["id"])

                elif tipo == "application/pdf":
                    if archivo["id"] not in archivos:
                        archivos.add(archivo["id"])
                        yield archivo

            token = respuesta.get("nextPageToken")

            if not token:
                break