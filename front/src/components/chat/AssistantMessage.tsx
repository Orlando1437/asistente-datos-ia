import { lazy, memo, Suspense } from 'react'
import { CircleAlertIcon, RotateCcwIcon } from 'lucide-react'
import { TextoRespuesta } from '@/components/chat/TextoRespuesta'
import { DataTable } from '@/components/results/DataTable'
import { Trace } from '@/components/trace/Trace'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Spinner } from '@/components/ui/spinner'
import { formatoNumero } from '@/lib/format'
import type { TurnoAsistente } from '@/lib/turnos'

// Recharts pesa bastante: solo se descarga cuando hay un gráfico que mostrar.
const DataChart = lazy(() => import('@/components/results/DataChart'))

type Props = { turno: TurnoAsistente; alReintentar?: () => void }

export const AssistantMessage = memo(function AssistantMessage({ turno, alReintentar }: Props) {
  const { estado, contenido, pasos, tabla, grafico, error, modelo, segundos } = turno
  const activo = estado === 'en_curso'
  const pensando = activo && !contenido && !pasos.some((p) => p.enCurso)

  return (
    <article aria-label="Respuesta del asistente" className="min-w-0 space-y-3">
      {pasos.length > 0 && (
        <Trace pasos={pasos} activo={activo} respondido={estado !== 'error' && contenido !== ''} />
      )}

      {pensando && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <Spinner aria-hidden="true" />
          Pensando…
        </p>
      )}

      {contenido && (
        <div className="w-fit max-w-full rounded-2xl rounded-bl-md bg-muted px-4 py-3">
          <TextoRespuesta>{contenido}</TextoRespuesta>
        </div>
      )}

      {tabla && <DataTable tabla={tabla} />}
      {grafico && (
        <Suspense fallback={<Skeleton className="h-72 rounded-xl" />}>
          <DataChart grafico={grafico} />
        </Suspense>
      )}

      {estado === 'error' && error && (
        <Alert variant="destructive">
          <CircleAlertIcon aria-hidden="true" />
          <AlertTitle className="[overflow-wrap:anywhere]">{error.titulo}</AlertTitle>
          <AlertDescription className="min-w-0 [overflow-wrap:anywhere]">{error.detalle}</AlertDescription>
        </Alert>
      )}
      {estado === 'detenido' && <p className="text-sm text-muted-foreground">Respuesta detenida.</p>}

      {alReintentar && (estado === 'error' || estado === 'detenido') && (
        <Button variant="outline" size="sm" className="pointer-coarse:h-10" onClick={alReintentar}>
          <RotateCcwIcon aria-hidden="true" />
          Volver a preguntar
        </Button>
      )}

      {(modelo || segundos != null) && (
        <p className="text-xs text-muted-foreground tabular-nums">
          {[modelo, segundos != null && `${formatoNumero(segundos)} s`].filter(Boolean).join(' · ')}
        </p>
      )}
    </article>
  )
})
