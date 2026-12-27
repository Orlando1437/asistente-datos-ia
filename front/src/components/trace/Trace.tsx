import { useState } from 'react'
import { CheckIcon, ChevronRightIcon, MinusIcon, XIcon } from 'lucide-react'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { Spinner } from '@/components/ui/spinner'
import { SqlBlock } from '@/components/trace/SqlBlock'
import { usePantallaChica } from '@/hooks/usePantallaChica'
import { duracion } from '@/lib/format'
import type { PasoVista } from '@/lib/turnos'
import { cn } from '@/lib/utils'
import type { Herramienta } from '@/types'

const NOMBRES: Record<Herramienta, string> = {
  listar_tablas: 'Listar las tablas',
  describir_tabla: 'Revisar una tabla',
  ejecutar_consulta: 'Consultar los datos',
  consultar_documentos: 'Buscar en documentos',
  mostrar_grafico: 'Preparar el gráfico',
}

type Estado = 'en_curso' | 'ok' | 'error' | 'interrumpido'

function Marca({ estado }: { estado: Estado }) {
  return (
    <span
      className={cn(
        'relative z-10 flex size-6 shrink-0 items-center justify-center rounded-full border bg-card',
        estado === 'ok' && 'border-exito/50 text-exito',
        estado === 'error' && 'border-destructive/50 text-destructive',
        estado === 'en_curso' && 'border-primary/50 text-primary',
        estado === 'interrumpido' && 'text-muted-foreground',
      )}
    >
      {estado === 'en_curso' ? (
        <Spinner className="size-3.5" />
      ) : estado === 'ok' ? (
        <CheckIcon className="size-3.5" role="img" aria-label="Correcto" />
      ) : estado === 'error' ? (
        <XIcon className="size-3.5" role="img" aria-label="Con error" />
      ) : (
        <MinusIcon className="size-3.5" role="img" aria-label="Interrumpido" />
      )}
    </span>
  )
}

function Detalle({ paso }: { paso: PasoVista }) {
  const { sql, ...resto } = paso.argumentos ?? {}
  const consulta = paso.herramienta === 'ejecutar_consulta' && typeof sql === 'string' ? sql : null
  const argumentos = consulta === null ? (paso.argumentos ?? {}) : resto
  const hayArgumentos = Object.keys(argumentos).length > 0

  return (
    <div className="space-y-2 pt-1 pb-3 pl-9">
      {/* En pantallas chicas el nombre técnico no está en la fila: se ve al abrir el paso. */}
      <p className="text-xs text-muted-foreground [overflow-wrap:anywhere] sm:hidden">
        Herramienta: <span className="font-mono">{paso.herramienta}</span>
      </p>
      {consulta !== null && <SqlBlock sql={consulta} />}
      {hayArgumentos && (
        <dl className="space-y-1 rounded-lg border bg-muted/60 p-3 font-mono text-xs">
          {Object.entries(argumentos).map(([clave, valor]) => (
            <div key={clave} className="flex flex-wrap gap-x-2">
              <dt className="min-w-0 text-muted-foreground [overflow-wrap:anywhere]">{clave}</dt>
              <dd className="max-h-48 min-w-0 overflow-auto whitespace-pre-wrap [overflow-wrap:anywhere]">
                {typeof valor === 'string' ? valor : JSON.stringify(valor)}
              </dd>
            </div>
          ))}
        </dl>
      )}
      {consulta === null && !hayArgumentos && (
        <p className="text-xs text-muted-foreground">Esta herramienta no recibió argumentos.</p>
      )}
    </div>
  )
}

type PropsTraza = { pasos: PasoVista[]; activo: boolean; respondido: boolean }

/**
 * En pantallas chicas, cuando ya hay respuesta, la traza se pliega a una línea que se puede abrir.
 * En escritorio y mientras el agente trabaja está siempre a la vista.
 */
export function Trace({ pasos, activo, respondido }: PropsTraza) {
  const plegable = usePantallaChica() && respondido
  const [abierta, setAbierta] = useState(false)
  const visible = !plegable || abierta

  const total = pasos.reduce((suma, p) => suma + (p.milisegundos ?? 0), 0)
  const errores = pasos.filter((p) => !p.enCurso && !p.ok).length
  const cuenta = pasos.length === 1 ? '1 paso' : `${pasos.length} pasos`

  return (
    <Collapsible open={visible} onOpenChange={setAbierta} asChild>
      <section aria-label="Traza del agente" className="rounded-xl border bg-card">
        {plegable ? (
          <h2>
            <CollapsibleTrigger className="group flex min-h-11 w-full items-center gap-2 rounded-xl px-3 py-2 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50 active:bg-muted [@media(hover:hover)]:hover:bg-muted/60">
              <span className="flex min-w-0 flex-1 flex-wrap items-baseline justify-between gap-x-3">
                <span className="text-sm font-semibold">Traza del agente</span>
                <span className="text-xs text-muted-foreground tabular-nums">
                  {cuenta}
                  {errores > 0 && <span className="text-destructive"> · {errores} con error</span>}
                  {total > 0 && ` · ${duracion(total)}`}
                </span>
              </span>
              <ChevronRightIcon
                aria-hidden="true"
                className="size-4 shrink-0 text-muted-foreground transition-transform duration-200 ease-[cubic-bezier(0.23,1,0.32,1)] group-data-[state=open]:rotate-90"
              />
            </CollapsibleTrigger>
          </h2>
        ) : (
          <div className="flex flex-wrap items-baseline justify-between gap-x-3 border-b px-3 py-2">
            <h2 className="text-sm font-semibold">Traza del agente</h2>
            <p className="text-xs text-muted-foreground tabular-nums">
              {cuenta}
              {total > 0 && ` · ${duracion(total)} en herramientas`}
            </p>
          </div>
        )}
        <CollapsibleContent
          className={cn(
            'overflow-hidden ease-[cubic-bezier(0.23,1,0.32,1)] data-[state=closed]:animate-collapsible-up data-[state=open]:animate-collapsible-down',
            plegable && 'border-t',
          )}
        >
          <ol className="px-2 py-1">
            {pasos.map((paso, i) => {
              const estado: Estado = paso.enCurso
                ? activo
                  ? 'en_curso'
                  : 'interrumpido'
                : paso.ok
                  ? 'ok'
                  : 'error'
              const nota =
                estado === 'en_curso'
                  ? 'En curso…'
                  : estado === 'interrumpido'
                    ? 'Interrumpido'
                    : estado === 'error'
                      ? (paso.error ?? 'La herramienta falló')
                      : paso.resumen
              return (
                <li key={paso.orden} className="relative">
                  {i < pasos.length - 1 && (
                    <span aria-hidden="true" className="absolute top-8 -bottom-2 left-[19px] w-px bg-border" />
                  )}
                  <Collapsible>
                    <CollapsibleTrigger className="group flex w-full items-start gap-3 rounded-lg px-2 py-2 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50 active:bg-muted [@media(hover:hover)]:hover:bg-muted/60">
                      <Marca estado={estado} />
                      <span className="min-w-0 flex-1">
                        <span className="flex flex-wrap items-baseline gap-x-2">
                          <span className="min-w-0 text-sm font-medium [overflow-wrap:anywhere]">
                            {NOMBRES[paso.herramienta] ?? paso.herramienta}
                          </span>
                          <span className="min-w-0 font-mono text-xs text-muted-foreground [overflow-wrap:anywhere] max-sm:hidden">
                            {paso.herramienta}
                          </span>
                        </span>
                        {nota && (
                          <span
                            className={cn(
                              'block text-xs [overflow-wrap:anywhere]',
                              estado === 'error' ? 'text-destructive' : 'text-muted-foreground',
                            )}
                          >
                            {nota}
                          </span>
                        )}
                      </span>
                      <span className="flex shrink-0 items-center gap-1 pt-0.5 text-xs text-muted-foreground tabular-nums">
                        {paso.milisegundos != null && duracion(paso.milisegundos)}
                        <ChevronRightIcon
                          aria-hidden="true"
                          className="size-4 transition-transform duration-150 group-data-[state=open]:rotate-90"
                        />
                      </span>
                    </CollapsibleTrigger>
                    <CollapsibleContent>
                      <Detalle paso={paso} />
                    </CollapsibleContent>
                  </Collapsible>
                </li>
              )
            })}
          </ol>
        </CollapsibleContent>
      </section>
    </Collapsible>
  )
}
