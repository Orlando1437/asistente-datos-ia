"""Cliente de la API RAG (rag-api-ollama): preguntas sobre documentos (políticas, reglamentos).

Es opcional: si RAG_URL está vacío, la herramienta de documentos no se ofrece al modelo.
"""
import httpx


class RagClient:
    def __init__(self, url: str, timeout_segundos: float = 60, transport: httpx.BaseTransport | None = None):
        self.url = url
        self._http = httpx.Client(base_url=url, timeout=httpx.Timeout(timeout_segundos, connect=5), transport=transport)

    def preguntar(self, pregunta: str) -> dict:
        """Devuelve {"ok": bool, "respuesta": str, "fuentes": [documento, ...], "error": str|None}."""
        try:
            r = self._http.post("/api/preguntas", json={"pregunta": pregunta})
        except httpx.HTTPError:
            return {"ok": False, "error": "El servicio de documentos no respondió."}
        if r.status_code >= 400:
            try:
                detalle = r.json().get("detail") or r.text
            except ValueError:
                detalle = r.text
            return {"ok": False, "error": f"El servicio de documentos respondió {r.status_code}: {str(detalle)[:200]}"}
        datos = r.json().get("data") or {}
        documentos = sorted({f.get("documento", "") for f in datos.get("fuentes", [])} - {""})
        return {"ok": True, "respuesta": datos.get("respuesta", ""), "fuentes": documentos, "error": None}

    def estado(self) -> dict:
        try:
            r = self._http.get("/health", timeout=5)
            return {"status": "ok" if r.status_code == 200 else "degradado"}
        except httpx.HTTPError:
            return {"status": "no disponible"}
