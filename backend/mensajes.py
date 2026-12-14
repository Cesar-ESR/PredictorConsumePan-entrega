"""Redacta el mensaje de la madrugada. Bedrock escribe; el código verifica cada cifra.

Bedrock recibe las cantidades ya calculadas y los motivos del pronóstico (con su detalle, p. ej.
"se acabó ayer a las 14:13") y redacta 2 o 3 oraciones para el panadero. El texto solo se acepta si:
- cada producto aparece con su cantidad exacta ("51 conchas"), y
- no trae ningún número que no venga en los datos (cantidades, hora o día de los motivos, día del mes).
Si no pasa la verificación se reintenta una vez; después se usa la plantilla.
El LLM nunca decide cantidades: solo las pone en palabras.
"""

import json
import logging
import os
import re
from datetime import date

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError


LOG = logging.getLogger(__name__)
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
NUMERO = re.compile(r"\d+")
INTENTOS = 2
MAX_CARACTERES = 420
MOTIVOS = {
    "dia_semana": "día de la semana",
    "quincena": "quincena",
    "festivo": "festivo",
    "temporada": "temporada",
    "vacaciones_escolares": "vacaciones escolares",
    "clima": "clima",
    "tendencia_reciente": "ventas de la última semana",
    "agotado_reciente": "se agotó ayer",
}
# Orden en que la plantilla elige el motivo que menciona: lo más accionable primero.
PRIORIDAD = ["agotado_reciente", "festivo", "quincena", "temporada", "vacaciones_escolares",
             "clima", "tendencia_reciente", "dia_semana"]
INSTRUCCIONES = (
    "Eres el copiloto de una panadería de barrio en México. Escribe el mensaje que el panadero lee "
    "a las 3 de la mañana, antes de hornear. Recibes las cantidades y una lista de explicaciones "
    "ya verificadas, ordenadas de la más a la menos útil. Reglas:\n"
    "1. Máximo 3 oraciones, en un solo párrafo, tuteando, con tono cercano y directo.\n"
    "2. La primera oración empieza con «Hoy {dia} hornea» y menciona TODOS los panes con su cantidad "
    "exacta, en dígitos y seguida del nombre tal como viene (por ejemplo «51 conchas»).\n"
    "3. Después usa como máximo las 2 primeras explicaciones. Puedes reescribirlas para que suenen "
    "naturales, pero sin cambiar su sentido, sin mezclar panes entre explicaciones y sin agregar "
    "conclusiones propias (no digas si conviene hornear más o menos). Si no hay explicaciones, "
    "termina después de la primera oración.\n"
    "4. No escribas ningún otro número. No hagas cuentas ni totales.\n"
    "5. Sin saludo, sin listas, sin comillas, sin emojis. Devuelve solo el mensaje."
)


def _nombre(r):
    return r["nombre" if r["piezas"] == 1 else "nombre_plural"].lower()


def _dia(recomendacion):
    return DIAS[date.fromisoformat(recomendacion["fecha"]).weekday()]


def _inicio(recomendacion):
    cantidades = [f"{r['piezas']} {_nombre(r)}" for r in recomendacion["recomendaciones"]]
    lista = " y ".join(s for s in (", ".join(cantidades[:-1]), cantidades[-1]) if s)
    return f"Hoy {_dia(recomendacion)} hornea {lista}."


def _lista(nombres):
    return " y ".join(x for x in (", ".join(nombres[:-1]), nombres[-1]) if x)


def _articulo(plural):
    """«Las conchas», «Los bolillos»: basta con la terminación para los panes del catálogo."""
    return "Las" if plural.endswith("as") else "Los"


def _plural_dia(dia):
    return dia if dia.endswith("s") else f"{dia}s"


def explicaciones(recomendacion):
    """Frases ya correctas, agrupadas por motivo y ordenadas de la más a la menos útil.

    El código interpreta los motivos (qué pan, si sube o baja); el LLM solo los redacta.
    """
    grupos = {}
    for r in recomendacion["recomendaciones"]:
        for m in r["motivos"]:
            clave = (m["codigo"], m["efecto"], m.get("detalle", "") if m["codigo"] != "tendencia_reciente" else "")
            grupos.setdefault(clave, []).append(r)
    frases = []
    for (codigo, efecto, detalle), panes in grupos.items():
        mas = "más" if efecto == "sube" else "menos"
        todos = len(panes) == len(recomendacion["recomendaciones"]) > 1
        singulares = ["pan"] if todos else [p["nombre"].lower() for p in panes]
        if codigo == "agotado_reciente":
            for p in panes:
                plural = p["nombre_plural"].lower()
                frase = f"{_articulo(plural)} {plural} {detalle.replace('se acabó', 'se acabaron')}; por eso hoy van más."
                frases.append((PRIORIDAD.index(codigo), frase))
            continue
        if codigo == "dia_semana":
            frase = f"Los {_plural_dia(detalle)} se vende {mas} {_lista(singulares)}."
        elif codigo == "tendencia_reciente":
            frase = f"La última semana se vendió {mas} {_lista(singulares)} que en el resto del mes."
        elif codigo == "quincena":
            frase = f"Es quincena ({detalle}): la gente compra más pan."
        elif codigo == "festivo":
            frase = f"Es {detalle}: se vende {mas} {_lista(singulares)}."
        else:
            frase = f"Por {MOTIVOS.get(codigo, codigo)} se vende {mas} {_lista(singulares)}."
        frases.append((PRIORIDAD.index(codigo) if codigo in PRIORIDAD else len(PRIORIDAD), frase))
    return [f for _, f in sorted(frases, key=lambda x: x[0])]


def plantilla(recomendacion):
    """Mensaje sin LLM: cantidades y, si hay, la explicación más útil."""
    texto = _inicio(recomendacion)
    if frases := explicaciones(recomendacion):
        texto = f"{texto} {frases[0]}"
    return {"texto": texto, "origen": "plantilla"}


def datos_para_bedrock(recomendacion):
    return {
        "dia": _dia(recomendacion),
        "panes": [{"pan": _nombre(r), "hornear": r["piezas"]} for r in recomendacion["recomendaciones"]],
        "explicaciones": explicaciones(recomendacion),
    }


def verificar(texto, recomendacion):
    """None si el texto es válido; si no, la razón (para el log)."""
    if not texto or len(texto) > MAX_CARACTERES:
        return "vacío o demasiado largo"
    if "\n" in texto.strip():
        return "trae varias líneas"
    for r in recomendacion["recomendaciones"]:
        nombres = {r["nombre"].lower(), r["nombre_plural"].lower()}
        patron = rf"(?<!\d){r['piezas']}\s+(?:{'|'.join(map(re.escape, nombres))})\b"
        if not re.search(patron, texto, flags=re.IGNORECASE):
            return f"falta «{r['piezas']} {r['nombre_plural']}»"
    permitidos = {str(r["piezas"]) for r in recomendacion["recomendaciones"]}
    permitidos.add(str(date.fromisoformat(recomendacion["fecha"]).day))
    for r in recomendacion["recomendaciones"]:
        for m in r["motivos"]:
            permitidos.update(n.lstrip("0") or "0" for n in NUMERO.findall(m.get("detalle", "")))
            permitidos.update(NUMERO.findall(m.get("detalle", "")))
    extra = [n for n in NUMERO.findall(texto) if n not in permitidos]
    if extra:
        return f"cifras que no vienen en los datos: {extra}"
    return None


def _redactar(cliente, modelo, recomendacion):
    respuesta = cliente.converse(
        modelId=modelo,
        system=[{"text": INSTRUCCIONES.replace("{dia}", _dia(recomendacion))}],
        messages=[{"role": "user", "content": [
            {"text": json.dumps(datos_para_bedrock(recomendacion), ensure_ascii=False)}]}],
        inferenceConfig={"maxTokens": 300, "temperature": 0.3},
    )
    bloques = respuesta.get("output", {}).get("message", {}).get("content", [])
    return "".join(b.get("text", "") for b in bloques).strip().strip('"“”«»')


def crear_mensaje(recomendacion, cliente=None):
    """Mensaje redactado por Bedrock y verificado; si no se puede, la plantilla."""
    respaldo = plantilla(recomendacion)
    if not (modelo := os.environ.get("BEDROCK_MODEL_ID")):
        return respaldo
    cliente = cliente or boto3.client(
        "bedrock-runtime",
        config=Config(connect_timeout=2, read_timeout=8, retries={"total_max_attempts": 1}),
    )
    for intento in range(1, INTENTOS + 1):
        try:
            texto = _redactar(cliente, modelo, recomendacion)
        except (BotoCoreError, ClientError) as error:
            LOG.warning("Bedrock no respondió (%s); se usó la plantilla", type(error).__name__)
            return respaldo
        if (razon := verificar(texto, recomendacion)) is None:
            return {"texto": texto, "origen": "bedrock"}
        LOG.warning("Intento %d de Bedrock rechazado: %s", intento, razon)
    return respaldo
