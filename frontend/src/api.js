// Única puerta de entrada a los datos. Forma de la respuesta: contracts/recomendacion.schema.json
import ejemplo from '../../contracts/examples/recomendacion.example.json'

const API_URL = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')

/** true si la página está usando datos de prueba (no hay VITE_API_URL). */
export const usaDatosDePrueba = !API_URL

/**
 * Recomendación del día para una panadería.
 * Sin VITE_API_URL devuelve el ejemplo del contrato; con ella llama a la API.
 */
export async function obtenerRecomendacion({ panaderiaId = 'demo-001', fecha } = {}) {
  if (usaDatosDePrueba) return ejemplo

  const params = new URLSearchParams({ panaderia_id: panaderiaId })
  if (fecha) params.set('fecha', fecha)
  let respuesta
  try {
    respuesta = await fetch(`${API_URL}/recomendacion?${params}`)
  } catch (causa) {
    // Sin internet, API caída u origen no permitido por CORS: el navegador no da más detalle.
    throw new ErrorDeApi('sin-conexion', 'No se pudo conectar con la API', causa)
  }
  if (respuesta.status === 404) {
    throw new ErrorDeApi('sin-recomendacion', 'No hay recomendación para esa fecha')
  }
  if (!respuesta.ok) {
    throw new ErrorDeApi('servidor', `La API respondió ${respuesta.status}`)
  }
  return respuesta.json()
}

/** Error con un `tipo` que la página traduce a un aviso: sin-recomendacion, sin-conexion o servidor. */
export class ErrorDeApi extends Error {
  constructor(tipo, mensaje, causa) {
    super(mensaje, { cause: causa })
    this.name = 'ErrorDeApi'
    this.tipo = tipo
  }
}
