import { useEffect, useState } from 'react'
import { CheckIcon, CopyIcon } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { copiarTexto } from '@/lib/format'

const PARTES =
  /('(?:[^']|'')*'|\b(?:SELECT|FROM|WHERE|GROUP|ORDER|BY|HAVING|LIMIT|OFFSET|JOIN|LEFT|RIGHT|INNER|OUTER|FULL|CROSS|ON|AS|AND|OR|NOT|IN|IS|NULL|LIKE|BETWEEN|CASE|WHEN|THEN|ELSE|END|DISTINCT|UNION|ALL|WITH|OVER|PARTITION|DESC|ASC|SUM|COUNT|AVG|MIN|MAX|ROUND|COALESCE|EXTRACT|DATE_TRUNC)\b|\b\d+(?:\.\d+)?\b)/gi

/** Muestra el SQL tal cual llegó; solo colorea palabras clave, cadenas y números. */
export function SqlBlock({ sql }: { sql: string }) {
  const [copia, setCopia] = useState<'lista' | 'copiado' | 'fallo'>('lista')

  useEffect(() => {
    if (copia === 'lista') return
    const espera = window.setTimeout(() => setCopia('lista'), 2000)
    return () => window.clearTimeout(espera)
  }, [copia])

  const texto = copia === 'copiado' ? 'Copiado' : copia === 'fallo' ? 'No se pudo copiar' : 'Copiar'

  return (
    <div className="overflow-hidden rounded-lg border bg-muted/60">
      <div className="flex items-center justify-between border-b py-1 pr-1 pl-3">
        <span className="text-xs font-medium text-muted-foreground">SQL</span>
        <Button
          variant="ghost"
          size="xs"
          className="pointer-coarse:h-9"
          onClick={async () => setCopia((await copiarTexto(sql)) ? 'copiado' : 'fallo')}
        >
          {copia === 'copiado' ? <CheckIcon aria-hidden="true" /> : <CopyIcon aria-hidden="true" />}
          <span aria-live="polite">{texto}</span>
        </Button>
      </div>
      <pre
        tabIndex={0}
        aria-label="Consulta SQL"
        className="max-h-72 overflow-auto p-3 font-mono text-xs leading-relaxed whitespace-pre-wrap [overflow-wrap:anywhere] outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset"
      >
        <code>
          {sql.split(PARTES).map((parte, i) =>
            i % 2 === 0 ? (
              parte
            ) : (
              <span
                key={i}
                className={
                  parte.startsWith("'")
                    ? 'text-exito'
                    : /^\d/.test(parte)
                      ? 'text-aviso'
                      : 'font-semibold text-primary'
                }
              >
                {parte}
              </span>
            ),
          )}
        </code>
      </pre>
    </div>
  )
}
