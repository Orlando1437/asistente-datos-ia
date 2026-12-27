import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { aNumero, etiquetaColumna, formatoCelda, formatoNumero } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { Tabla } from '@/types'

function textoCelda(valor: unknown): string {
  if (valor === null || valor === undefined) return '—'
  if (typeof valor === 'boolean') return valor ? 'Sí' : 'No'
  return typeof valor === 'object' ? JSON.stringify(valor) : String(valor)
}

export function DataTable({ tabla }: { tabla: Tabla }) {
  const { columnas, filas, truncado } = tabla
  const numericas = columnas.map(
    (_, i) =>
      filas.some((f) => aNumero(f[i]) !== null) &&
      filas.every((f) => f[i] === null || aNumero(f[i]) !== null),
  )
  const conDecimales = columnas.map(
    (_, i) => numericas[i] && filas.some((f) => !Number.isInteger(aNumero(f[i]) ?? 0)),
  )
  const cuenta = filas.length === 1 ? '1 fila' : `${formatoNumero(filas.length)} filas`

  return (
    <div>
      <div className="overflow-hidden rounded-xl border bg-card">
        <Table
          containerClassName="max-h-[25.5rem] overflow-auto outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset"
          containerProps={{ tabIndex: 0, role: 'region', 'aria-label': 'Tabla de resultados' }}
        >
          <TableHeader className="sticky top-0 z-10 bg-muted">
            <TableRow>
              {columnas.map((columna, i) => (
                <TableHead key={i} scope="col" className={cn('px-3', numericas[i] && 'text-right')}>
                  {etiquetaColumna(columna)}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {filas.length === 0 && (
              <TableRow>
                <TableCell colSpan={columnas.length || 1} className="px-3 text-muted-foreground">
                  La consulta no devolvió filas.
                </TableCell>
              </TableRow>
            )}
            {filas.map((fila, i) => (
              <TableRow key={i}>
                {columnas.map((columna, j) => {
                  const numero = numericas[j] ? aNumero(fila[j]) : null
                  const texto = numero === null ? textoCelda(fila[j]) : formatoCelda(numero, columna, conDecimales[j])
                  return (
                    <TableCell
                      key={j}
                      title={texto.length > 40 ? texto : undefined}
                      className={cn('max-w-44 truncate px-3 sm:max-w-72', numericas[j] && 'text-right tabular-nums')}
                    >
                      {texto}
                    </TableCell>
                  )
                })}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <p className="mt-1 text-xs text-muted-foreground">
        {cuenta}
        {truncado && (
          <span className="font-medium text-aviso">
            {' '}
            · Resultado recortado: la consulta devolvió más filas de las que se muestran.
          </span>
        )}
      </p>
    </div>
  )
}
