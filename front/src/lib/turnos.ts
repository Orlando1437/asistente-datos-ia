import type { EventoRespuesta, Grafico, Mensaje, Paso, PasoInicio, Tabla } from '@/types'

export type PasoVista = PasoInicio & Partial<Paso> & { enCurso: boolean }

export type TurnoUsuario = { clave: string; rol: 'usuario'; contenido: string }

export type TurnoAsistente = {
  clave: string
  rol: 'asistente'
  estado: 'en_curso' | 'completo' | 'error' | 'detenido'
  contenido: string
  pasos: PasoVista[]
  tabla: Tabla | null
  grafico: Grafico | null
  modelo: string | null
  segundos: number | null
  error: { titulo: string; detalle: string } | null
}

export type Turno = TurnoUsuario | TurnoAsistente

export function turnoNuevo(clave: string): TurnoAsistente {
  return {
    clave,
    rol: 'asistente',
    estado: 'en_curso',
    contenido: '',
    pasos: [],
    tabla: null,
    grafico: null,
    modelo: null,
    segundos: null,
    error: null,
  }
}

export function turnoDeMensaje(mensaje: Mensaje): Turno {
  const clave = `m${mensaje.id}`
  if (mensaje.rol === 'usuario') return { clave, rol: 'usuario', contenido: mensaje.contenido }
  const fallo = mensaje.estado === 'ERROR'
  return {
    clave,
    rol: 'asistente',
    estado: fallo ? 'error' : 'completo',
    contenido: fallo ? '' : mensaje.contenido,
    pasos: (mensaje.pasos ?? []).map((paso) => ({ ...paso, enCurso: false })),
    tabla: mensaje.tabla,
    grafico: mensaje.grafico,
    modelo: mensaje.modelo,
    segundos: mensaje.segundos,
    error: fallo
      ? {
          titulo: 'No se pudo responder',
          detalle: mensaje.contenido || 'La respuesta terminó con un error.',
        }
      : null,
  }
}

function conPaso(pasos: PasoVista[], paso: PasoVista): PasoVista[] {
  return [...pasos.filter((p) => p.orden !== paso.orden), paso].sort((a, b) => a.orden - b.orden)
}

/** Aplica un evento del streaming al turno del asistente. */
export function aplicarEvento(turno: TurnoAsistente, e: EventoRespuesta): TurnoAsistente {
  switch (e.evento) {
    case 'inicio':
      return turno
    case 'paso':
      return { ...turno, pasos: conPaso(turno.pasos, { ...e.datos, enCurso: true }) }
    case 'paso_fin':
      return { ...turno, pasos: conPaso(turno.pasos, { ...e.datos, enCurso: false }) }
    case 'tabla':
      return { ...turno, tabla: e.datos }
    case 'grafico':
      return { ...turno, grafico: e.datos }
    case 'respuesta':
      return { ...turno, contenido: e.datos.texto }
    case 'fin': {
      const final = turnoDeMensaje(e.datos.mensaje) as TurnoAsistente
      return {
        ...final,
        clave: turno.clave,
        contenido: final.contenido || (final.error ? '' : turno.contenido),
        pasos: final.pasos.length ? final.pasos : turno.pasos,
        tabla: final.tabla ?? turno.tabla,
        grafico: final.grafico ?? turno.grafico,
      }
    }
    case 'error':
      return {
        ...turno,
        estado: 'error',
        error: { titulo: e.datos.titulo, detalle: e.datos.detalle },
      }
  }
}
