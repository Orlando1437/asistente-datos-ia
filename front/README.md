# Asistente de datos con IA — frontend

React + Vite + TypeScript + Tailwind v4 + shadcn/ui. Contrato con el backend: `../docs/contrato-api.md`.

```bash
npm install
npm run dev      # http://localhost:5175
npm run build
npm run lint
npm test
```

El backend se configura con `VITE_API_URL` (por defecto `http://localhost:8035`, ver `.env.example`).

```bash
docker build -t asistente-datos-front --build-arg VITE_API_URL=http://localhost:8035 .
docker run -p 5175:80 asistente-datos-front
```
