import { useEffect, useRef, useState } from 'react'
import { ArrowUpIcon, SquareIcon } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'

const MINIMO = 3
const MAXIMO = 1000

type Props = {
  respondiendo: boolean
  deshabilitado: boolean
  alEnviar: (pregunta: string) => void
  alDetener: () => void
}

export function Composer({ respondiendo, deshabilitado, alEnviar, alDetener }: Props) {
  const [texto, setTexto] = useState('')
  const campo = useRef<HTMLTextAreaElement>(null)
  const bloqueado = respondiendo || deshabilitado
  const valido = texto.trim().length >= MINIMO && texto.trim().length <= MAXIMO

  // Devuelve el foco al campo al terminar, solo en equipos con ratón (evita abrir el teclado).
  useEffect(() => {
    if (!bloqueado && window.matchMedia('(pointer: fine)').matches) campo.current?.focus()
  }, [bloqueado])

  const enviar = () => {
    if (bloqueado || !valido) return
    alEnviar(texto.trim())
    setTexto('')
  }

  return (
    <form
      className="mx-auto w-full max-w-3xl px-3 pt-2 pb-[calc(0.75rem+env(safe-area-inset-bottom))] sm:px-4"
      onSubmit={(e) => {
        e.preventDefault()
        enviar()
      }}
    >
      <div className="flex items-end gap-2">
        <Textarea
          ref={campo}
          rows={1}
          value={texto}
          maxLength={MAXIMO}
          disabled={bloqueado}
          enterKeyHint="send"
          aria-label="Tu pregunta"
          aria-describedby="ayuda-pregunta"
          placeholder={respondiendo ? 'Respondiendo…' : 'Pregunta sobre las ventas…'}
          className="max-h-40 min-h-11 flex-1 resize-none rounded-xl bg-card px-3.5 py-2.5"
          onChange={(e) => setTexto(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              enviar()
            }
          }}
        />
        {respondiendo ? (
          <Button
            type="button"
            variant="outline"
            className="size-11 rounded-xl"
            onClick={alDetener}
            aria-label="Detener respuesta"
            title="Detener"
          >
            <SquareIcon aria-hidden="true" className="fill-current" />
          </Button>
        ) : (
          <Button
            type="submit"
            className="size-11 rounded-xl"
            disabled={deshabilitado || !valido}
            aria-label="Enviar pregunta"
            title="Enviar"
          >
            <ArrowUpIcon aria-hidden="true" />
          </Button>
        )}
      </div>
      <p id="ayuda-pregunta" className="mt-1 flex justify-between gap-3 text-xs text-muted-foreground">
        <span className="pointer-coarse:hidden">Enter envía · Shift + Enter agrega una línea</span>
        {texto.length > 0 && texto.trim().length < MINIMO && <span>Mínimo {MINIMO} caracteres</span>}
        {texto.length > MAXIMO * 0.8 && (
          <span className="ml-auto tabular-nums">
            {texto.length}/{MAXIMO}
          </span>
        )}
      </p>
    </form>
  )
}
