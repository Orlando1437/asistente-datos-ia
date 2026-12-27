"""El agente: un ciclo de "tool calling" con el modelo local.

1. Se le da al modelo la pregunta, el esquema de la base y la lista de herramientas.
2. Si el modelo pide herramientas, se ejecutan y sus resultados vuelven como mensajes "tool".
3. Se repite hasta que el modelo responde con texto, o hasta el límite de pasos o de tiempo.

Es un generador: va entregando eventos (paso, paso_fin, tabla, grafico, respuesta) para que
la pantalla muestre el avance en vivo. No sabe nada de HTTP ni de la base de conversaciones.
"""
import time
from collections.abc import Iterator

from app.clients.ollama import OllamaClient
from app.core.config import AGENTE_MAX_PASOS, AGENTE_MAX_SEGUNDOS
from app.exceptions.llm import TiempoAgotadoException
from app.services.herramientas import Herramientas
from app.services.prompts import AVISO_CIFRAS, CON_DOCUMENTOS, CIFRAS_SIN_RESPALDO, LIMITE_ALCANZADO, SIN_DOCUMENTOS, SISTEMA
from app.services.verificacion import sin_respaldo
from app.utils.limpieza import limpiar

SIN_RESPUESTA = "No pude generar una respuesta. Prueba a reformular la pregunta."


def armar_sistema(motor: str, esquema: str, con_documentos: bool) -> str:
    return SISTEMA.format(motor=motor, esquema=esquema,
                          documentos=CON_DOCUMENTOS if con_documentos else SIN_DOCUMENTOS)


def responder(
    pregunta: str,
    historial: list[tuple[str, str]],
    ollama: OllamaClient,
    herramientas: Herramientas,
    sistema: str,
    max_pasos: int | None = None,
    max_segundos: float | None = None,
) -> Iterator[tuple[str, dict]]:
    max_pasos = max_pasos or AGENTE_MAX_PASOS
    max_segundos = max_segundos or AGENTE_MAX_SEGUNDOS
    mensajes: list[dict] = [{"role": "system", "content": sistema}]
    for anterior, respuesta in historial:  # solo el texto: las trazas viejas no hacen falta
        mensajes += [{"role": "user", "content": anterior}, {"role": "assistant", "content": respuesta}]
    mensajes.append({"role": "user", "content": pregunta})
    # De dónde puede salir una cifra legítima: lo que dijo el usuario y lo que devolvieron las herramientas.
    fuentes = [pregunta] + [texto for par in historial for texto in par]
    verificada = False

    inicio = time.monotonic()
    pasos = 0
    turnos_sin_herramientas = 0
    tabla = grafico = None

    def revisar_tiempo():
        if time.monotonic() - inicio > max_segundos:
            raise TiempoAgotadoException()

    while True:
        revisar_tiempo()
        # Agotados los pasos, ya no se ofrecen herramientas: el modelo tiene que responder.
        ofrecidas = herramientas.definiciones() if pasos < max_pasos else None
        turnos_sin_herramientas += ofrecidas is None
        r = limpiar(ollama.chat(mensajes, ofrecidas))
        # Si aun sin herramientas insiste en pedirlas, se le da un solo turno más y se termina.
        if not r["llamadas"] or turnos_sin_herramientas > 1:
            faltan = sin_respaldo(r["contenido"] or "", fuentes)
            # Una sola vez, y solo si aún puede consultar: se le devuelven las cifras que no salen de ningún lado.
            if faltan and not verificada and ofrecidas is not None and not r["llamadas"]:
                verificada = True
                mensajes += [{"role": "assistant", "content": r["contenido"]},
                             {"role": "user", "content": CIFRAS_SIN_RESPALDO.format(cifras=", ".join(faltan[:8]))}]
                continue
            texto = r["contenido"] or SIN_RESPUESTA
            if faltan and verificada:  # lo intentó de nuevo y siguen sin salir de ningún lado: que se vea
                texto += "\n\n" + AVISO_CIFRAS.format(cifras=", ".join(faltan[:8]))
            if tabla:
                yield "tabla", tabla
            if grafico:
                yield "grafico", grafico
            yield "respuesta", {"texto": texto}
            return

        mensajes.append({
            "role": "assistant",
            "content": r["contenido"],
            "tool_calls": [{"function": {"name": ll["nombre"], "arguments": ll["argumentos"]}} for ll in r["llamadas"]],
        })
        for llamada in r["llamadas"]:
            # El nombre lo escribe el modelo: se acota a lo que admite la columna pasos.herramienta.
            nombre, argumentos = str(llamada["nombre"])[:50], llamada["argumentos"]
            if pasos >= max_pasos:
                mensajes.append({"role": "tool", "tool_name": nombre, "content": LIMITE_ALCANZADO})
                continue
            revisar_tiempo()
            pasos += 1
            yield "paso", {"orden": pasos, "herramienta": nombre, "argumentos": argumentos}
            t0 = time.monotonic()
            resultado = herramientas.ejecutar(nombre, argumentos)
            yield "paso_fin", limpiar({
                "orden": pasos,
                "herramienta": nombre,
                "argumentos": argumentos,
                "ok": resultado.ok,
                "resumen": resultado.resumen,
                "error": resultado.error,
                "milisegundos": round((time.monotonic() - t0) * 1000),
            })
            if resultado.tabla:
                tabla = limpiar(resultado.tabla)
            if resultado.grafico:
                grafico = limpiar(resultado.grafico)
            contenido = resultado.para_modelo
            if pasos >= max_pasos:
                contenido += "\n" + LIMITE_ALCANZADO
            mensajes.append({"role": "tool", "tool_name": nombre, "content": contenido})
            fuentes.append(contenido)
