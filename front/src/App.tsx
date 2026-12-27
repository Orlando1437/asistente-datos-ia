import { useLayoutEffect, useRef, useState } from 'react'
import { CircleAlertIcon, MenuIcon, TriangleAlertIcon } from 'lucide-react'
import { Composer } from '@/components/chat/Composer'
import { EmptyState } from '@/components/chat/EmptyState'
import { MessageList } from '@/components/chat/MessageList'
import { Sidebar } from '@/components/layout/Sidebar'
import { ThemeToggle } from '@/components/layout/ThemeToggle'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'
import { useChat } from '@/hooks/useChat'
import { useConversations } from '@/hooks/useConversations'
import { useHealth } from '@/hooks/useHealth'

export default function App() {
  const historial = useConversations()
  const chat = useChat(historial.refrescar)
  const aviso = useHealth()
  const [menu, setMenu] = useState(false)
  const zona = useRef<HTMLDivElement>(null)
  const pegado = useRef(true)

  // Sigue la respuesta mientras el usuario no se haya desplazado hacia arriba.
  useLayoutEffect(() => {
    const el = zona.current
    // Sin mensajes (portada) se muestra desde arriba: en pantallas bajas el título quedaba oculto.
    if (el && pegado.current) el.scrollTop = chat.turnos.length ? el.scrollHeight : 0
  }, [chat.turnos])

  const enviar = (pregunta: string) => {
    pegado.current = true
    void chat.enviar(pregunta)
  }

  const titulo = historial.items.find((c) => c.id === chat.conversacionId)?.titulo

  const barra = (
    <Sidebar
      items={historial.items}
      cargando={historial.cargando}
      error={historial.error}
      activaId={chat.conversacionId}
      alReintentar={() => void historial.refrescar()}
      alNueva={() => {
        chat.nueva()
        setMenu(false)
      }}
      alAbrir={(id) => {
        setMenu(false)
        pegado.current = true
        void chat.abrir(id)
      }}
      alQuitar={async (id) => {
        await historial.anular(id)
        if (id === chat.conversacionId) chat.nueva()
      }}
    />
  )

  const ultimo = chat.turnos.at(-1)
  const anuncio =
    ultimo?.rol !== 'asistente'
      ? ''
      : ultimo.estado === 'en_curso'
        ? 'El asistente está respondiendo'
        : ultimo.estado === 'completo'
          ? 'Respuesta lista'
          : ultimo.estado === 'detenido'
            ? 'Respuesta detenida'
            : ''

  return (
    <div className="flex h-dvh overflow-hidden pr-[env(safe-area-inset-right)] pl-[env(safe-area-inset-left)]">
      <aside className="hidden w-72 shrink-0 flex-col border-r bg-sidebar md:flex">
        <p className="px-4 pt-4 pb-1 font-semibold">Asistente de datos</p>
        {barra}
      </aside>

      <Sheet open={menu} onOpenChange={setMenu}>
        <SheetContent side="left" className="gap-0 bg-sidebar pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)]">
          <SheetHeader className="pt-[calc(1rem+env(safe-area-inset-top))]">
            <SheetTitle>Asistente de datos</SheetTitle>
            <SheetDescription className="sr-only">Historial de conversaciones</SheetDescription>
          </SheetHeader>
          {barra}
        </SheetContent>
      </Sheet>

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex shrink-0 items-center gap-2 border-b px-3 pt-[env(safe-area-inset-top)] sm:px-4">
          <Button
            variant="ghost"
            size="icon-lg"
            className="md:hidden pointer-coarse:size-11"
            onClick={() => setMenu(true)}
            aria-label="Abrir el historial"
          >
            <MenuIcon aria-hidden="true" />
          </Button>
          <h1 className="min-w-0 flex-1 truncate py-3.5 text-sm font-medium">
            {titulo ?? 'Nueva conversación'}
          </h1>
          <ThemeToggle />
        </header>

        {aviso && (
          <p role="status" className="flex shrink-0 items-start gap-2 bg-aviso-fondo px-4 py-2 text-sm text-aviso">
            <TriangleAlertIcon aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            {aviso}
          </p>
        )}

        <div
          ref={zona}
          className="min-h-0 flex-1 overflow-y-auto overscroll-contain"
          onScroll={(e) => {
            const el = e.currentTarget
            pegado.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80
          }}
        >
          <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col px-3 sm:px-4">
            {chat.cargando ? (
              <div className="space-y-4 py-4" role="status" aria-label="Cargando conversación">
                <Skeleton className="ml-auto h-10 w-2/3 rounded-2xl" />
                <Skeleton className="h-28 rounded-xl" />
                <Skeleton className="h-16 w-4/5 rounded-2xl" />
              </div>
            ) : chat.errorCarga ? (
              <div className="py-4">
                <Alert variant="destructive">
                  <CircleAlertIcon aria-hidden="true" />
                  <AlertTitle>{chat.errorCarga.titulo}</AlertTitle>
                  <AlertDescription>{chat.errorCarga.detalle}</AlertDescription>
                </Alert>
                <Button
                  variant="outline"
                  className="mt-3 pointer-coarse:h-11"
                  onClick={() => chat.conversacionId !== null && void chat.abrir(chat.conversacionId)}
                >
                  Reintentar
                </Button>
              </div>
            ) : chat.turnos.length ? (
              <MessageList turnos={chat.turnos} alReintentar={enviar} />
            ) : (
              <EmptyState alElegir={enviar} />
            )}
          </div>
        </div>

        <p aria-live="polite" className="sr-only">
          {anuncio}
        </p>
        <Composer
          respondiendo={chat.respondiendo}
          deshabilitado={chat.cargando || chat.errorCarga !== null}
          alEnviar={enviar}
          alDetener={chat.detener}
        />
      </main>
    </div>
  )
}
