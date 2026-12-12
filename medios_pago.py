import re
from copy import deepcopy
from storage import load_document, update_document

DOC = "medios_pago_v1"

DEFAULT = {
    "uala": {
        "activo": False,
        "alias": "",
        "cvu": "",
        "titular": ""
    },
    "transferencia": {
        "activo": False,
        "banco": "",
        "alias": "",
        "cbu": "",
        "titular": ""
    },
    "whatsapp": ""
}


def cargar():
    datos = load_document(DOC, deepcopy(DEFAULT))
    return datos


def validar(datos):
    for medio in ("uala", "transferencia"):
        cuenta = datos[medio]
        alias = cuenta.get("alias", "").strip()
        campo = "cvu" if medio == "uala" else "cbu"
        numero = cuenta.get(campo, "").strip()

        if alias and not re.fullmatch(
            r"[A-Za-z0-9.-]{6,20}", alias
        ):
            raise ValueError("Alias incorrecto: " + medio)

        if numero and not re.fullmatch(r"[0-9]{22}", numero):
            raise ValueError("CBU o CVU incorrecto")

        if cuenta.get("activo"):
            if not alias:
                raise ValueError("Ingresá el alias de " + medio)

            if not cuenta.get("titular", "").strip():
                raise ValueError("Ingresá el titular de " + medio)

    whatsapp = datos.get("whatsapp", "")

    if whatsapp and not re.fullmatch(r"[0-9]{10,15}", whatsapp):
        raise ValueError("Número de WhatsApp incorrecto")

    if any(datos[m]["activo"] for m in ("uala", "transferencia")):
        if not whatsapp:
            raise ValueError("Ingresá el WhatsApp de la tienda")

    return datos


def guardar(datos):
    nuevos = validar(deepcopy(datos))

    def actualizar(anteriores):
        return nuevos

    return update_document(
        DOC, deepcopy(DEFAULT), actualizar
    )


def disponibles():
    datos = cargar()

    nombres = {
        "uala": "Ualá (transferencia)",
        "transferencia": "Transferencia bancaria"
    }

    return {
        medio: nombre
        for medio, nombre in nombres.items()
        if datos[medio].get("activo")
    }