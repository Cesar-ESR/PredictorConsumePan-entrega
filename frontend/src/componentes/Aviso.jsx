// Aviso amable cuando no hay recomendación que mostrar. El detalle técnico queda en la consola.
const TEXTOS = {
  'sin-recomendacion': {
    titulo: 'Todavía no hay recomendación para hoy',
    texto: 'El copiloto la prepara cada madrugada, antes de empezar a hornear. Vuelve a revisar en un rato.',
  },
  'sin-conexion': {
    titulo: 'No pudimos conectar con el copiloto',
    texto: 'Revisa tu conexión a internet e intenta de nuevo.',
  },
  servidor: {
    titulo: 'El copiloto tuvo un problema',
    texto: 'Intenta de nuevo en unos minutos.',
  },
}

export default function Aviso({ error, onReintentar }) {
  const { titulo, texto } = TEXTOS[error.tipo] ?? TEXTOS.servidor
  return (
    <div className="panel aviso" role="status">
      <img src="/trigo-espiga.svg" alt="" className="aviso-espiga" />
      <h1 className="aviso-titulo">{titulo}</h1>
      <p className="aviso-texto">{texto}</p>
      <button type="button" className="boton" onClick={onReintentar}>Volver a intentar</button>
    </div>
  )
}
