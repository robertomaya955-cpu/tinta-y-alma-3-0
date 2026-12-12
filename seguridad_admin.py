import secrets
import hashlib
import ipaddress
import math

from datetime import datetime, timezone
from storage import update_document, load_document


DOC = "seguridad_admin_v1"

DEFAULT = {
    "origenes": {},
    "historial": []
}

MAX_INTENTOS = 5
BLOQUEO_SEGUNDOS = 15 * 60
RETENCION_SEGUNDOS = 30 * 24 * 60 * 60


def identificar_origen(ip):
    direccion = ipaddress.ip_address(ip)

    if isinstance(direccion, ipaddress.IPv6Address):
        if direccion.ipv4_mapped:
            direccion = direccion.ipv4_mapped
        else:
            direccion = ipaddress.ip_network(
                f"{direccion}/64",
                strict=False
            ).network_address

    return hashlib.sha256(
        str(direccion).encode("utf-8")
    ).hexdigest()


def comparar_contrasena(recibida, esperada):
    return secrets.compare_digest(
        recibida.encode("utf-8"),
        esperada.encode("utf-8")
    )


def validar_csrf(recibido, esperado):
    if not isinstance(recibido, str):
        return False

    if not isinstance(esperado, str):
        return False

    if not recibido or not esperado:
        return False

    if len(recibido) != len(esperado):
        return False

    if not recibido.isascii() or not esperado.isascii():
        return False

    return secrets.compare_digest(recibido, esperado)


def autenticar(ip, contrasena, esperada):
    origen = identificar_origen(ip)
    resultado = {}

    def cambio(datos):
        ahora = datetime.now(timezone.utc).timestamp()
        limite = ahora - RETENCION_SEGUNDOS

        origenes = datos.setdefault("origenes", {})
        historial = datos.setdefault("historial", [])

        datos["historial"] = [
            evento for evento in historial
            if evento["fecha"] > limite
        ]

        for clave in list(origenes):
            if origenes[clave]["actualizado"] <= limite:
                del origenes[clave]

        registro = origenes.get(origen, {
            "intentos": 0,
            "bloqueado_hasta": 0,
            "actualizado": ahora
        })

        bloqueo = registro["bloqueado_hasta"]

        if bloqueo > ahora:
            resultado.update({
                "autorizado": False,
                "bloqueado": True,
                "restantes": 0,
                "segundos": math.ceil(bloqueo - ahora)
            })

            return datos

        if bloqueo:
            registro["intentos"] = 0
            registro["bloqueado_hasta"] = 0

        correcta = comparar_contrasena(
            contrasena,
            esperada
        )

        if correcta:
            origenes.pop(origen, None)

            datos["historial"].append({
                "fecha": ahora,
                "origen": origen,
                "evento": "ingreso_correcto"
            })

            resultado.update({
                "autorizado": True,
                "bloqueado": False,
                "restantes": MAX_INTENTOS,
                "segundos": 0
            })

            return datos

        registro["intentos"] += 1
        registro["actualizado"] = ahora

        bloqueado = registro["intentos"] >= MAX_INTENTOS

        if bloqueado:
            registro["bloqueado_hasta"] = (
                ahora + BLOQUEO_SEGUNDOS
            )

        origenes[origen] = registro

        datos["historial"].append({
            "fecha": ahora,
            "origen": origen,
            "evento": (
                "bloqueo_temporal"
                if bloqueado
                else "intento_fallido"
            )
        })

        resultado.update({
            "autorizado": False,
            "bloqueado": bloqueado,
            "restantes": max(
                0,
                MAX_INTENTOS - registro["intentos"]
            ),
            "segundos": (
                BLOQUEO_SEGUNDOS if bloqueado else 0
            )
        })

        return datos

    update_document(DOC, DEFAULT, cambio)

    return resultado


def estado_bloqueo(ip):
    origen = identificar_origen(ip)

    datos = load_document(DOC, DEFAULT)

    registro = datos.get(
        "origenes", {}
    ).get(origen, {})

    bloqueo = registro.get(
        "bloqueado_hasta", 0
    )

    ahora = datetime.now(
        timezone.utc
    ).timestamp()

    return max(
        0,
        math.ceil(bloqueo - ahora)
    )
