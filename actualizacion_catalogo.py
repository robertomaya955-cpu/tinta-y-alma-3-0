import logging

import cache_catalogo as drive
import catalogo_transaccional as transaccion
import catalogo_novedades as novedades
import consulta_catalogo as consulta
import validacion_catalogo as validacion
import renovacion_catalogo as renovacion


logger = logging.getLogger(__name__)


def respuesta(estado, datos=None):

    return {
        "estado": estado,
        "datos": datos
    }


def actualizar(crear_servicio, raiz, forzar=False):

    if not callable(crear_servicio):

        raise ValueError(
            "Servicio no valido"
        )

    if not validacion.identificador_valido(raiz):

        raise ValueError(
            "Raiz no valida"
        )

    if type(forzar) is not bool:

        raise ValueError(
            "Actualizacion no valida"
        )


    try:

        return _actualizar_validado(
            crear_servicio,
            raiz,
            forzar
        )

    except Exception:

        logger.warning(
            "Catalogo temporalmente no disponible"
        )

        return respuesta(
            "NO_DISPONIBLE"
        )


def _actualizar_validado(
    crear_servicio,
    raiz,
    forzar
):

    if not forzar:

        datos = consulta.consultar(raiz)

        if datos is not None:

            return respuesta(
                "VIGENTE",
                datos
            )

    reserva = transaccion.reservar_actualizacion(
        raiz,
        forzar=forzar
    )

    estado = reserva.get("resultado")

    if estado == "OCUPADO":

        return respuesta(
            "ACTUALIZANDO"
        )

    if estado == "VIGENTE":

        datos = consulta.consultar(raiz)

        if datos is not None:

            return respuesta(
                "VIGENTE",
                datos
            )

        reserva = transaccion.reservar_actualizacion(
            raiz,
            forzar=True
        )

        estado = reserva.get("resultado")

        if estado == "OCUPADO":

            return respuesta(
                "ACTUALIZANDO"
            )

    if estado != "RESERVADO":

        raise RuntimeError(
            "Respuesta de reserva incorrecta"
        )

    token = reserva.get("token")

    if not validacion.token_valido(token):

        raise RuntimeError(
            "Token de reserva incorrecto"
        )

    publicado = False
    control = None

    try:

        control = renovacion.ControlRenovacion(
            token,
            raiz
        )

        control.comprobar()

        servicio = crear_servicio()

        control.comprobar()

        archivos = drive.recorrer_metadatos(
            servicio,
            raiz,
            comprobar=control.comprobar
        )

        control.comprobar()

        archivos = validacion.validar_libros(
            archivos
        )

        control.comprobar(forzar=True)

        novedades.publicar_actualizacion_atomica(
            token,
            raiz,
            archivos
        )

        publicado = True

    except Exception:

        logger.warning(
            "No se pudo actualizar el catalogo"
        )

        return respuesta(
            "NO_DISPONIBLE"
        )

    finally:

        if control is not None:

            control.detener()

        if not publicado:

            try:

                transaccion.liberar_actualizacion(
                    token
                )

            except Exception:

                logger.warning(
                    "No se pudo liberar la reserva"
                )

    datos = consulta.consultar(raiz)

    if datos is None:

        return respuesta(
            "NO_DISPONIBLE"
        )

    return respuesta(
        "ACTUALIZADO",
        datos
    )
