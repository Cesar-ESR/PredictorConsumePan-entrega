// Textos y formatos compartidos por las pantallas.

/** "2026-12-15" -> "martes 15 de diciembre" (sin corrimiento por zona horaria). */
export function fechaLarga(iso) {
  const [a, m, d] = iso.split('-').map(Number)
  return new Date(a, m - 1, d).toLocaleDateString('es-MX', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
  })
}

export const pesos = (n) =>
  n.toLocaleString('es-MX', { style: 'currency', currency: 'MXN', maximumFractionDigits: 2 })

// Códigos de prediction.schema.json#/$defs/motivo
const ETIQUETAS_MOTIVO = {
  dia_semana: 'Día',
  quincena: 'Quincena',
  festivo: 'Festivo',
  temporada: 'Temporada',
  vacaciones_escolares: 'Vacaciones escolares',
  clima: 'Clima',
  tendencia_reciente: 'Tendencia reciente',
  agotado_reciente: 'Agotado',
}

/** {codigo, efecto, detalle} -> "Quincena: día 15" */
export function textoMotivo({ codigo, detalle }) {
  const etiqueta = ETIQUETAS_MOTIVO[codigo] ?? codigo
  return detalle ? `${etiqueta}: ${detalle}` : etiqueta
}
