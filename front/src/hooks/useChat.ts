import { useCallback, useEffect, useRef, useState } from 'react'
import { api, comoApiError, enviarPregunta, esCancelacion, type ApiError } from '@/lib/api'
import { aplicarEvento, turnoDeMensaje, turnoNuevo, type Turno, type TurnoAsistente } from '@/lib/turnos'

let contador = 0
const nuevaClave = () => `local-${++contador}`

export function useChat(alCambiarHistorial: () => void) {
  const [conversacionId, setConversacionId] = useState<number | null>(null)
  const [turnos, setTurnos] = useState<Turno[]>([])
  const [respondiendo, setRespondiendo] = useState(false)
  const [cargando, setCargando] = useState(false)
  const [errorCarga, setErrorCarga] = useState<ApiError | null>(null)
  const idRef = useRef<number | null>(null)
  const envio = useRef<AbortController | null>(null)
  const carga = useRef<AbortController | null>(null)

  const fijarId = useCallback((id: number | null) => {
    idRef.current = id
    setConversacionId(id)
  }, [])

  /** Cancela lo que esté en marcha antes de cambiar de conversación. */
  const soltar = useCallback(() => {
    envio.current?.abort()
    envio.current = null
    carga.current?.abort()
    carga.current = null
    setRespondiendo(false)
    setCargando(false)
    setErrorCarga(null)
    setTurnos([])
  }, [])

  useEffect(
    () => () => {
      envio.current?.abort()
      carga.current?.abort()
    },
    [],
  )

  const nueva = useCallback(() => {
    soltar()
    fijarId(null)
  }, [soltar, fijarId])

  const abrir = useCallback(
    async (id: number) => {
      soltar()
      fijarId(id)
      const control = new AbortController()
      carga.current = control
      setCargando(true)
      try {
        const detalle = await api.conversacion(id, control.signal)
        if (control.signal.aborted) return
        setTurnos(detalle.mensajes.map(turnoDeMensaje))
      } catch (e) {
        if (!control.signal.aborted) setErrorCarga(comoApiError(e))
      } finally {
        if (!control.signal.aborted) setCargando(false)
      }
    },
    [soltar, fijarId],
  )

  const enviar = useCallback(
    async (pregunta: string) => {
      if (envio.current) return
      const control = new AbortController()
      envio.current = control
      const clave = nuevaClave()
      setRespondiendo(true)
      setTurnos((previos) => [
        ...previos,
        { clave: nuevaClave(), rol: 'usuario', contenido: pregunta },
        turnoNuevo(clave),
      ])
      const actualizar = (cambio: (turno: TurnoAsistente) => TurnoAsistente) =>
        setTurnos((previos) =>
          previos.map((t) => (t.clave === clave && t.rol === 'asistente' ? cambio(t) : t)),
        )

      try {
        let id = idRef.current
        if (id === null) {
          const creada = await api.crearConversacion(pregunta.slice(0, 80), control.signal)
          if (control.signal.aborted) return
          id = creada.id
          fijarId(id)
        }
        await enviarPregunta(id, pregunta, control.signal, (evento) => {
          if (control.signal.aborted) return
          actualizar((t) => aplicarEvento(t, evento))
          if (evento.evento === 'inicio') alCambiarHistorial()
        })
      } catch (e) {
        if (esCancelacion(e) || control.signal.aborted) {
          actualizar((t) => ({ ...t, estado: 'detenido' }))
        } else {
          const { titulo, detalle } = comoApiError(e)
          actualizar((t) => ({ ...t, estado: 'error', error: { titulo, detalle } }))
        }
      } finally {
        if (envio.current === control) {
          envio.current = null
          setRespondiendo(false)
        }
        alCambiarHistorial()
      }
    },
    [alCambiarHistorial, fijarId],
  )

  const detener = useCallback(() => envio.current?.abort(), [])

  return { conversacionId, turnos, respondiendo, cargando, errorCarga, nueva, abrir, enviar, detener }
}
