// Pantalla principal: cuánto hornear hoy. Pensada también para imprimirse con letra grande.
import Motivos from '../componentes/Motivos.jsx'
import { fechaLarga } from '../formato.js'

function listaNombres(rs) {
  const n = rs.map((r) => r.nombre_plural)
  const texto = n.length > 1 ? `${n.slice(0, -1).join(', ')} y ${n.at(-1)}` : n[0]
  return texto.charAt(0).toUpperCase() + texto.slice(1)
}

export default function HojaDelDia({ datos }) {
  const total = datos.recomendaciones.reduce((s, r) => s + r.piezas, 0)
  // Panes cuyo precio no viene de la entrevista (supuesto o aproximado con un pan parecido).
  const sinPrecioReal = datos.recomendaciones.filter((r) => r.costos_fuente !== 'entrevista')

  return (
    <section>
      <p className="antetitulo">Hoy, {fechaLarga(datos.fecha)}</p>
      <header className="encabezado">
        <h1 className="titulo-pagina">Hornea {total} piezas</h1>
        <button type="button" className="boton no-imprimir" onClick={() => window.print()}>
          Imprimir hoja
        </button>
      </header>

      {datos.mensaje && <blockquote className="mensaje">{datos.mensaje.texto}</blockquote>}

      <ul className="tarjetas">
        {datos.recomendaciones.map((r) => (
          <li key={r.producto_id} className="panel tarjeta">
            <p className="tarjeta-piezas">{r.piezas}</p>
            <p className="tarjeta-nombre">{r.nombre_plural}</p>
            <p className="tarjeta-detalle">
              Venta esperada: ~{Math.round(r.pred)}
              <br />
              Rango normal: {r.rango.p10} a {r.rango.p90}
            </p>
            {r.decision.topado === 'alto' && (
              <p className="aviso-topado">Conviene hornear de más: casi no pierdes si sobra.</p>
            )}
            {r.decision.topado === 'bajo' && (
              <p className="aviso-topado">Conviene quedarse corto: lo que sobra sale caro.</p>
            )}
            <Motivos motivos={r.motivos} />
          </li>
        ))}
      </ul>

      <p className="nota">
        Precios y costos por pieza de la entrevista a una panadería de barrio.
        {sinPrecioReal.length > 0 &&
          ` ${listaNombres(sinPrecioReal)} usan un precio aproximado de un pan parecido.`}
      </p>
    </section>
  )
}
