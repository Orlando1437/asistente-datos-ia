import { useEffect, useState } from 'react'
import { api } from '@/lib/api'

/** Devuelve un aviso cuando el backend, Ollama o MCP no están disponibles. */
export function useHealth(): string | null {
  const [aviso, setAviso] = useState<string | null>(null)

  useEffect(() => {
    const control = new AbortController()
    const revisar = async () => {
      if (document.hidden) return
      try {
        const salud = await api.salud(control.signal)
        const caidos = [
          salud.ollama.status !== 'ok' && 'el modelo (Ollama)',
          salud.mcp.status !== 'ok' && 'el acceso a los datos (MCP)',
        ].filter(Boolean)
        setAviso(
          caidos.length
            ? `No está disponible ${caidos.join(' ni ')}. Las respuestas pueden fallar.`
            : null,
        )
      } catch {
        if (!control.signal.aborted) setAviso('No se pudo comprobar el estado del servidor.')
      }
    }
    void revisar()
    const intervalo = window.setInterval(revisar, 30_000)
    document.addEventListener('visibilitychange', revisar)
    return () => {
      control.abort()
      window.clearInterval(intervalo)
      document.removeEventListener('visibilitychange', revisar)
    }
  }, [])

  return aviso
}
