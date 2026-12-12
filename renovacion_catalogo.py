import time

import catalogo_transaccional as transaccion
import catalogo_compartido as catalogo
import validacion_catalogo as validacion


INTERVALO_RENOVACION = 30


class ControlRenovacion:

    def __init__(self, token, raiz):

        if not validacion.token_valido(token):

            raise ValueError(
                "Token no valido"
            )

        if not validacion.identificador_valido(raiz):

            raise ValueError(
                "Raiz no valida"
            )

        self._token = token
        self._raiz = raiz

        self._inicio = time.monotonic()
        self._ultima = self._inicio

        self._activo = True
        self._renovaciones = 0


    def comprobar(self, forzar=False):

        if type(forzar) is not bool:

            raise ValueError(
                "Control no valido"
            )

        if not self._activo:

            raise RuntimeError(
                "Control de renovacion detenido"
            )

        ahora = time.monotonic()

        if (
            ahora - self._inicio
            >= catalogo.MAX_ACTUALIZACION_SEGUNDOS
        ):

            self._activo = False

            raise RuntimeError(
                "Limite de actualizacion alcanzado"
            )

        if (
            not forzar
            and ahora - self._ultima
            < INTERVALO_RENOVACION
        ):

            return False

        try:

            resultado = (
                transaccion.renovar_actualizacion(
                    self._token,
                    self._raiz
                )
            )

            if resultado.get("renovada") is not True:

                raise RuntimeError(
                    "Renovacion rechazada"
                )

        except Exception:

            self._activo = False
            raise

        ahora_final = time.monotonic()

        if (
            ahora_final - self._inicio
            >= catalogo.MAX_ACTUALIZACION_SEGUNDOS
        ):

            self._activo = False

            raise RuntimeError(
                "Limite de actualizacion alcanzado"
            )

        self._ultima = ahora_final
        self._renovaciones += 1

        return True


    def detener(self):

        self._activo = False


    def informacion(self):

        return {
            "activo": self._activo,
            "renovaciones": self._renovaciones,
            "intervalo_segundos": INTERVALO_RENOVACION,
            "limite_segundos": (
                catalogo.MAX_ACTUALIZACION_SEGUNDOS
            )
        }