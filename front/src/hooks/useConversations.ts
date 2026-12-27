import { useCallback, useEffect, useRef, useState } from 'react'
import { api, comoApiError, type ApiError } from '@/lib/api'
import type { Conversacion } from '@/types'

export function useConversations() {
  const [items, setItems] = useState<Conversacion[]>([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState<ApiError | null>(null)
  const version = useRef(0)

  const refrescar = useCallback(() => {
    // Solo vale la respuesta de la petición más reciente.
    const actual = ++version.current
    const vigente = () => actual === version.current
    return api
      .conversaciones()
      .then((lista) => {
        if (!vigente()) return
        setItems(lista.items)
        setError(null)
      })
      .catch((e: unknown) => {
        if (vigente()) setError(comoApiError(e))
      })
      .finally(() => {
        if (vigente()) setCargando(false)
      })
  }, [])

  useEffect(() => {
    void refrescar()
  }, [refrescar])

  const anular = useCallback(
    async (id: number) => {
      await api.anularConversacion(id)
      setItems((previas) => previas.filter((c) => c.id !== id))
      void refrescar()
    },
    [refrescar],
  )

  return { items, cargando, error, refrescar, anular }
}
