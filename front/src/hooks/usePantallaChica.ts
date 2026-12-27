import { useSyncExternalStore } from 'react'

// El mismo corte que `max-sm` de Tailwind.
const CONSULTA = '(width < 40rem)'

function suscribir(avisar: () => void) {
  const consulta = window.matchMedia(CONSULTA)
  consulta.addEventListener('change', avisar)
  return () => consulta.removeEventListener('change', avisar)
}

export function usePantallaChica(): boolean {
  return useSyncExternalStore(
    suscribir,
    () => window.matchMedia(CONSULTA).matches,
    () => false,
  )
}
