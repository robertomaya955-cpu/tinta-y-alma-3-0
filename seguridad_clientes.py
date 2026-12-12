import hashlib
import hmac
import ipaddress
import math
import time
import os

from storage import update_document


DOC = "seguridad_clientes_v1"

DEFAULT = {
    "cuentas": {},
    "origenes": {}
}

MAX_INTENTOS = 5
MAX_INTENTOS_ORIGEN = 30

VENTANA_SEGUNDOS = 15 * 60
BLOQUEO_SEGUNDOS = 15 * 60


def identificar_origen(ip):
    try:
        direccion = ipaddress.ip_address(ip)

        if isinstance(direccion, ipaddress.IPv6Address):
            if direccion.ipv4_mapped:
                direccion = direccion.ipv4_mapped
            else:
                direccion = ipaddress.ip_network(
                    f"{direccion}/64",
                    strict=False
                ).network_address

        return str(direccion)

    except (ValueError, TypeError):
        return "origen_desconocido"


def identificador(valor):
    clave = os.environ["TINTA_ALMA_SECRET"].encode("utf-8")

    return hmac.new(
        clave,
        valor.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()


def registro_nuevo(ahora):
    return {
        "intentos": 0,
        "inicio": ahora,
        "bloqueado_hasta": 0
    }


def registro_vigente(registro, ahora):
    if registro["bloqueado_hasta"] > ahora:
        return True

    if registro["bloqueado_hasta"]:
        return False

    return ahora - registro["inicio"] < VENTANA_SEGUNDOS


def autenticar(ip, email, verificar):
    origen = identificar_origen(ip)
    email = email.strip().lower()

    clave_origen = identificador("origen:" + origen)

    clave_cuenta = identificador(
        "cuenta:" + origen + "|" + email
    )

    resultado = {}

    def cambio(datos):
        ahora = time.time()

        cuentas = datos.setdefault("cuentas", {})
        origenes = datos.setdefault("origenes", {})

        for grupo in (cuentas, origenes):
            for clave in list(grupo):
                if not registro_vigente(grupo[clave], ahora):
                    del grupo[clave]

        cuenta = cuentas.get(
            clave_cuenta,
            registro_nuevo(ahora)
        )

        registro_origen = origenes.get(
            clave_origen,
            registro_nuevo(ahora)
        )

        bloqueo = max(
            cuenta["bloqueado_hasta"],
            registro_origen["bloqueado_hasta"]
        )

        if bloqueo > ahora:
            resultado.update({
                "autorizado": False,
                "bloqueado": True,
                "segundos": math.ceil(bloqueo - ahora)
            })

            return datos

        if verificar():
            cuentas.pop(clave_cuenta, None)

            resultado.update({
                "autorizado": True,
                "bloqueado": False,
                "segundos": 0
            })

            return datos

        cuenta["intentos"] += 1
        registro_origen["intentos"] += 1

        if cuenta["intentos"] >= MAX_INTENTOS:
            cuenta["bloqueado_hasta"] = (
                ahora + BLOQUEO_SEGUNDOS
            )

        if registro_origen["intentos"] >= MAX_INTENTOS_ORIGEN:
            registro_origen["bloqueado_hasta"] = (
                ahora + BLOQUEO_SEGUNDOS
            )

        cuentas[clave_cuenta] = cuenta
        origenes[clave_origen] = registro_origen

        bloqueo = max(
            cuenta["bloqueado_hasta"],
            registro_origen["bloqueado_hasta"]
        )

        resultado.update({
            "autorizado": False,
            "bloqueado": bloqueo > ahora,
            "segundos": max(
                0,
                math.ceil(bloqueo - ahora)
            )
        })

        return datos

    update_document(DOC, DEFAULT, cambio)

    return resultado