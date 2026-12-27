import { AssistantMessage } from '@/components/chat/AssistantMessage'
import type { Turno } from '@/lib/turnos'

type Props = { turnos: Turno[]; alReintentar: (pregunta: string) => void }

export function MessageList({ turnos, alReintentar }: Props) {
  const ultimaPregunta = turnos.findLast((t) => t.rol === 'usuario')?.contenido

  return (
    <div className="space-y-6 py-4">
      {turnos.map((turno, i) =>
        turno.rol === 'usuario' ? (
          <article key={turno.clave} aria-label="Tu pregunta" className="flex justify-end">
            <p className="max-w-[85%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 whitespace-pre-wrap text-primary-foreground [overflow-wrap:anywhere]">
              {turno.contenido}
            </p>
          </article>
        ) : (
          <AssistantMessage
            key={turno.clave}
            turno={turno}
            alReintentar={
              i === turnos.length - 1 && ultimaPregunta
                ? () => alReintentar(ultimaPregunta)
                : undefined
            }
          />
        ),
      )}
    </div>
  )
}
