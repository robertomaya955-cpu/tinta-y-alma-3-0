import re

CARPETA = "application/vnd.google-apps.folder"
PDF = "application/pdf"


def pertenece_catalogo(servicio, archivo_id, raiz_id):
    pendientes = [archivo_id]
    visitados = set()

    try:
        while pendientes:
            actual = pendientes.pop()

            if actual in visitados:
                continue

            if not re.fullmatch(r"[A-Za-z0-9_-]+", actual):
                return False

            visitados.add(actual)

            if len(visitados) > 100:
                return False

            datos = servicio.files().get(
                fileId=actual,
                fields="id,mimeType,parents,trashed"
            ).execute()

            if datos.get("trashed"):
                continue

            if datos.get("mimeType") not in (CARPETA, PDF):
                continue

            if actual == raiz_id:
                return datos.get("mimeType") == CARPETA

            pendientes.extend(datos.get("parents", []))

        return False

    except Exception:
        return False