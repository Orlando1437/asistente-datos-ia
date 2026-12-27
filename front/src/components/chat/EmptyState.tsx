import { ArrowUpRightIcon } from 'lucide-react'
import { Skeleton } from '@/components/ui/skeleton'
import { useSuggestions } from '@/hooks/useSuggestions'

export function EmptyState({ alElegir }: { alElegir: (pregunta: string) => void }) {
  const sugerencias = useSuggestions()

  return (
    <div className="my-auto py-8">
      <h2 className="text-2xl font-semibold tracking-tight text-balance sm:text-3xl">
        Pregúntale a tus ventas
      </h2>
      <p className="mt-2 max-w-[60ch] text-pretty text-muted-foreground">
        Un agente con un modelo local consulta por SQL las ventas de una tienda de tecnología
        ficticia y te muestra cada paso que da.
      </p>
      <ul aria-label="Preguntas sugeridas" className="mt-6 grid gap-2 sm:grid-cols-2">
        {sugerencias === null
          ? [0, 1, 2, 3].map((i) => (
              <li key={i}>
                <Skeleton className="h-16 rounded-xl" />
              </li>
            ))
          : sugerencias.map((pregunta) => (
              <li key={pregunta}>
                <button
                  type="button"
                  onClick={() => alElegir(pregunta)}
                  className="flex h-full min-h-16 w-full items-center justify-between gap-3 rounded-xl border bg-card px-4 py-3 text-left text-sm outline-none transition-[transform,border-color] duration-150 ease-out focus-visible:ring-3 focus-visible:ring-ring/50 active:scale-[0.98] [@media(hover:hover)]:hover:border-primary"
                >
                  <span className="min-w-0 [overflow-wrap:anywhere]">{pregunta}</span>
                  <ArrowUpRightIcon aria-hidden="true" className="size-4 shrink-0 text-primary" />
                </button>
              </li>
            ))}
      </ul>
    </div>
  )
}
