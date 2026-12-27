import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { alinearNumeros } from '@/lib/tablasMarkdown'

const PROSA =
  'max-w-[70ch] [overflow-wrap:anywhere] leading-relaxed [&>*+*]:mt-2 [&_a]:text-primary [&_a]:underline [&_code]:rounded [&_code]:bg-background [&_code]:px-1 [&_code]:font-mono [&_code]:text-[0.85em] [&_h1]:font-semibold [&_h2]:font-semibold [&_h3]:font-semibold [&_li+li]:mt-1 [&_ol]:list-decimal [&_ol]:pl-5 [&_pre]:overflow-x-auto [&_pre]:rounded-lg [&_pre]:bg-background [&_pre]:p-3 [&_pre_code]:bg-transparent [&_pre_code]:p-0 [&_strong]:font-semibold [&_ul]:list-disc [&_ul]:pl-5'

// Las columnas marcadas como numéricas van a la derecha y no se parten.
const CELDA =
  'px-3 data-[numero]:text-right data-[numero]:whitespace-nowrap data-[numero]:tabular-nums'

/** Quita el nodo del árbol que react-markdown pasa a cada componente: no es un atributo HTML. */
function sinNodo<P extends { node?: unknown }>(props: P): Omit<P, 'node'> {
  const copia = { ...props }
  delete copia.node
  return copia
}

const COMPONENTES: Components = {
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noreferrer">
      {children}
    </a>
  ),
  table: (props) => (
    <div className="overflow-hidden rounded-xl border bg-card">
      <Table
        {...sinNodo(props)}
        // En las celdas no se parten las palabras: si no caben, la tabla se desplaza.
        containerClassName="max-h-[25.5rem] overflow-auto [overflow-wrap:normal] outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset"
        containerProps={{ tabIndex: 0, role: 'region', 'aria-label': 'Tabla en la respuesta' }}
      />
    </div>
  ),
  thead: (props) => <TableHeader {...sinNodo(props)} className="sticky top-0 z-10 bg-muted" />,
  tbody: (props) => <TableBody {...sinNodo(props)} />,
  tr: (props) => <TableRow {...sinNodo(props)} />,
  th: (props) => <TableHead {...sinNodo(props)} scope="col" className={CELDA} />,
  td: (props) => <TableCell {...sinNodo(props)} className={`${CELDA} whitespace-normal`} />,
}

/** Markdown del modelo: sin HTML ni imágenes. */
export function TextoRespuesta({ children }: { children: string }) {
  return (
    <div className={PROSA}>
      <Markdown
        // Un solo "~" suele ser "aproximadamente", no texto tachado.
        remarkPlugins={[[remarkGfm, { singleTilde: false }]]}
        rehypePlugins={[alinearNumeros]}
        disallowedElements={['img']}
        components={COMPONENTES}
      >
        {children}
      </Markdown>
    </div>
  )
}
