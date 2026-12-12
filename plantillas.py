import re
from string import Formatter
DOC='plantillas_v1'
ORIGINALES={
'bienvenida':'Hola, {nombre}. ¡Bienvenido/a a Tinta y Alma!',
'agradecimiento':'Hola, {nombre}. Gracias por tu compra en Tinta y Alma.',
'recompensa':'Hola, {nombre}. ¡Ganaste un cupón de {valor_cupon}! Código: {codigo}. Vence: {vencimiento}. Compra mínima $5.000.',
'vencimiento':'Hola, {nombre}. Tu cupón {codigo} vence el {vencimiento}.',
'novedad':'Hola, {nombre}. Nueva lectura: {titulo}, de {autor}. Precio: {precio}.',
'oferta':'Hola, {nombre}. Oferta de {titulo}: {precio}.',
'pago':'Hola, {nombre}. Confirmamos el pago del pedido {pedido} por {importe}.',
'entrega':'Hola, {nombre}. Tu pedido {pedido} está listo: {enlace}.',
'club':'Hola, {nombre}. Conocé nuestro Club de Recompensas: {club}.',
'soporte':'Hola, {nombre}. ¿En qué podemos ayudarte?'}
VARIABLES=set('nombre numero titulo autor precio pedido importe fecha codigo valor_cupon vencimiento saldo faltante enlace club tienda contacto'.split())
def campos(texto):
    if not 1<=len(texto)<=2000: raise ValueError('Longitud inválida')
    resultado=set()
    for _,campo,formato,conversion in Formatter().parse(texto):
        if campo is not None:
            if campo not in VARIABLES or formato or conversion: raise ValueError('Variable inválida: '+campo)
            resultado.add(campo)
    return resultado

def renderizar(texto,datos):
    faltan=sorted(k for k in campos(texto) if not str(datos.get(k,'')).strip())
    if faltan: raise ValueError('Faltan datos: '+', '.join(faltan))
    return texto.format_map(datos)

def biblioteca(d):
    return dict(ORIGINALES,**d.get('personalizadas',{}))
