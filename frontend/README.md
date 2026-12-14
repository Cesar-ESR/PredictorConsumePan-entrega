# frontend/ — página web

React + Vite, desplegada en AWS Amplify Hosting. Lee la recomendación del día desde la API; no llama a SageMaker ni a Bedrock directamente.

## Correr en local

```powershell
cd frontend
npm install
npm run dev
```

Abre http://localhost:5173.

## Datos: de prueba o de la API

Toda la página lee de un solo lugar: [`src/api.js`](src/api.js). La forma de los datos es [`contracts/recomendacion.schema.json`](../contracts/recomendacion.schema.json).

- **Sin `VITE_API_URL`** (lo normal mientras no hay API): usa [`contracts/examples/recomendacion.example.json`](../contracts/examples/recomendacion.example.json). Arriba a la derecha aparece la etiqueta "Datos de ejemplo".
- **Con la API**: copia `.env.example` como `.env.local` y pon la URL de API Gateway. La página llama a `GET {VITE_API_URL}/recomendacion?panaderia_id=demo-001` (opcional `&fecha=AAAA-MM-DD`). El nombre de la ruta se confirma con backend al crear la API.

Para probar otros casos (p. ej. `decision.topado: "alto"` o `mensaje: null`) edita una copia del ejemplo; si cambias el contrato, avísale a la otra persona primero.

## Pantallas

| Pantalla | Archivo | Estado |
|---|---|---|
| Hoja del día (cuánto hornear; se imprime en letra grande) | `src/pantallas/HojaDelDia.jsx` | lista con datos de prueba |
| ¿Por qué ese número? (rango, costo de faltar vs. sobrar) | `src/pantallas/PorQue.jsx` | lista con datos de prueba |
| Resultados (error vs. "a ojo", ahorro en pesos) | `src/pantallas/Pendiente.jsx` | pendiente |
| Cómo funciona (arquitectura AWS) | `src/pantallas/Pendiente.jsx` | pendiente |

## Comandos

- `npm run build`: genera `dist/` (lo que publica Amplify).
- `npm run lint`: revisa el código con oxlint.
