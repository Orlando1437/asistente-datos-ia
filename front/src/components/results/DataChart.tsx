import { Bar, BarChart, CartesianGrid, Line, LineChart, XAxis, YAxis } from 'recharts'
import {
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from '@/components/ui/chart'
import {
  aNumero,
  etiquetaColumna,
  formatoCompacto,
  formatoNumero,
  recortadorEtiquetas,
} from '@/lib/format'
import type { Grafico } from '@/types'

export default function DataChart({ grafico }: { grafico: Grafico }) {
  const series = grafico.series.slice(0, 5)
  // Claves neutras: los nombres de columna pueden traer puntos o espacios.
  const config: ChartConfig = Object.fromEntries(
    series.map((s, i) => [`s${i}`, { label: etiquetaColumna(s), color: `var(--chart-${i + 1})` }]),
  )
  const datos = grafico.datos.map((fila) => ({
    x: String(fila[grafico.eje_x] ?? '—'),
    ...Object.fromEntries(series.map((s, i) => [`s${i}`, aNumero(fila[s])])),
  }))

  if (!datos.length || !series.length) return null

  const recortar = recortadorEtiquetas(datos.map((d) => d.x))
  const barras = grafico.tipo === 'barras'
  // Con muchas categorías o nombres largos, las barras horizontales se leen mejor.
  const horizontal = barras && (datos.length > 6 || datos.some((d) => d.x.length > 12))
  const alto = horizontal ? Math.max(240, datos.length * (series.length * 14 + 16) + 60) : 280

  const comunes = (
    <>
      <ChartTooltip
        content={
          <ChartTooltipContent
            labelFormatter={(_, carga) => String(carga?.[0]?.payload?.x ?? '')}
            formatter={(valor, nombre, item) => (
              <div className="flex w-full items-center gap-2">
                <span
                  aria-hidden="true"
                  className="size-2.5 shrink-0 rounded-[2px]"
                  style={{ background: item.color }}
                />
                <span className="text-muted-foreground">{config[String(nombre)]?.label}</span>
                <span className="ml-auto pl-3 font-medium tabular-nums">
                  {typeof valor === 'number' ? formatoNumero(valor) : String(valor)}
                </span>
              </div>
            )}
          />
        }
      />
      {series.length > 1 && <ChartLegend content={<ChartLegendContent className="flex-wrap" />} />}
    </>
  )

  return (
    <figure className="rounded-xl border bg-card p-3">
      <figcaption className="mb-3 text-sm font-semibold [overflow-wrap:anywhere]">{grafico.titulo}</figcaption>
      <div className="max-h-[32rem] overflow-y-auto">
        <ChartContainer config={config} className="aspect-auto w-full" style={{ height: alto }}>
          {barras ? (
            <BarChart
              accessibilityLayer
              data={datos}
              layout={horizontal ? 'vertical' : 'horizontal'}
              margin={{ left: 0, right: 12, top: 4 }}
            >
              <CartesianGrid vertical={horizontal} horizontal={!horizontal} />
              {horizontal ? (
                <>
                  <XAxis type="number" tickFormatter={formatoCompacto} tickLine={false} axisLine={false} />
                  <YAxis
                    type="category"
                    dataKey="x"
                    width={112}
                    interval={0}
                    tickFormatter={recortar}
                    tickLine={false}
                    axisLine={false}
                  />
                </>
              ) : (
                <>
                  <XAxis dataKey="x" tickFormatter={recortar} tickLine={false} axisLine={false} />
                  <YAxis width={52} tickFormatter={formatoCompacto} tickLine={false} axisLine={false} />
                </>
              )}
              {comunes}
              {series.map((_, i) => (
                <Bar
                  key={i}
                  dataKey={`s${i}`}
                  fill={`var(--color-s${i})`}
                  radius={horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0]}
                  maxBarSize={44}
                  isAnimationActive={false}
                />
              ))}
            </BarChart>
          ) : (
            <LineChart accessibilityLayer data={datos} margin={{ left: 0, right: 28, top: 8 }}>
              <CartesianGrid vertical={false} />
              <XAxis dataKey="x" tickFormatter={recortar} tickLine={false} axisLine={false} minTickGap={16} />
              <YAxis width={52} tickFormatter={formatoCompacto} tickLine={false} axisLine={false} />
              {comunes}
              {series.map((_, i) => (
                <Line
                  key={i}
                  type="monotone"
                  dataKey={`s${i}`}
                  stroke={`var(--color-s${i})`}
                  strokeWidth={2}
                  dot={datos.length <= 31}
                  isAnimationActive={false}
                />
              ))}
            </LineChart>
          )}
        </ChartContainer>
      </div>
    </figure>
  )
}
