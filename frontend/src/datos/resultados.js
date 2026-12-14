// Cifras finales de ML. Salen de ml/README.md: backtesting en SageMaker y
// simulación en pesos con los precios de la entrevista (ml/simulate_costs.py, 13-dic-2026).
// Son resultados fijos de una evaluación, no datos del día: por eso viven aquí y no en la API.

export const modelo = {
  maeReferencia: 31.49, // promedio del mismo día de las últimas 4 semanas
  maeModelo: 17.66,
  mejoraPct: 43.9,
}

export const periodo = 'abril a septiembre de 2022'

// Pérdida mensual (MXN) = merma (lo que sobra) + venta perdida (lo que falta).
export const politicas = [
  { id: 'a_ojo', nombre: 'A ojo', detalle: 'hornear lo del mismo día de la semana pasada',
    merma: 2097, ventaPerdida: 8007, total: 10105, servicio: 78.6 },
  { id: 'promedio', nombre: 'Promedio de 4 semanas', detalle: 'la referencia del modelo',
    merma: 3219, ventaPerdida: 7545, total: 10765, servicio: 78.9 },
  { id: 'modelo', nombre: 'Solo el pronóstico', detalle: 'hornear lo que dice el modelo',
    merma: 2281, ventaPerdida: 4278, total: 6559, servicio: 88.5 },
  { id: 'copiloto', nombre: 'Copiloto', detalle: 'pronóstico + costo de que falte o sobre',
    merma: 2363, ventaPerdida: 3559, total: 5923, servicio: 90.8 },
]

export const ahorro = { pesosMes: 4182, pct: 41.4 }

export const entrevista = [
  'Sobran de 10 a 13 piezas de pan blanco al día.',
  'El pan se acaba antes de cerrar 2 de cada 5 días.',
  'Cuánto hornear se decide a ojo, cada madrugada.',
  'El dueño no usa celular: por eso la hoja del día se imprime.',
  'Precios: bolillo $3, concha $5 y dona $7. Cuesta hacerlos $0.50 el pan blanco y $2–3 el pan dulce.',
]
