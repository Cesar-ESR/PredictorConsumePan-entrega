// Explica cada número: rango de venta + cuánto cuesta que falte vs. que sobre (newsvendor).
import BarraRango from '../componentes/BarraRango.jsx'
import { pesos } from '../formato.js'

function Explicacion({ r }) {
  const { costo_faltante: cu, costo_sobrante: co, percentil_usado: pct, topado } = r.decision
  const diferencia = r.piezas - Math.round(r.pred)

  let razon
  if (topado === 'alto') razon = 'Que sobre casi no cuesta, así que conviene cubrir hasta los días más fuertes.'
  else if (cu > co) razon = `Que falte cuesta ${(cu / co).toFixed(1)} veces más que que sobre: conviene hornear un poco de más.`
  else if (cu < co) razon = `Que sobre cuesta ${(co / cu).toFixed(1)} veces más que que falte: conviene quedarse un poco corto.`
  else razon = 'Que falte y que sobre cuestan lo mismo: se hornea cerca del pronóstico.'

  return (
    <li className="panel porque">
      <h2>{r.nombre_plural}: {r.piezas}</h2>
      <BarraRango rango={r.rango} pred={r.pred} piezas={r.piezas} />
      <dl className="porque-datos">
        <div><dt>Si falta una</dt><dd>pierdes {pesos(cu)}</dd></div>
        <div><dt>Si sobra una</dt><dd>pierdes {pesos(co)}</dd></div>
        <div><dt>Pronóstico</dt><dd>~{Math.round(r.pred)}</dd></div>
        <div>
          <dt>Hornear</dt>
          <dd>{r.piezas} ({diferencia >= 0 ? '+' : ''}{diferencia})</dd>
        </div>
      </dl>
      <p>{razon} Se hornea lo suficiente para cubrir la venta en {Math.round(pct)} de cada 100 días.</p>
    </li>
  )
}

export default function PorQue({ datos }) {
  return (
    <section>
      <h1 className="titulo-pagina">¿Por qué ese número?</h1>
      <p className="intro">
        El modelo pronostica la venta, pero no basta con hornear el pronóstico: depende de cuánto pierdes si
        te falta pan y cuánto si te sobra.
      </p>
      <div className="leyendas" aria-hidden="true">
        <span className="leyenda leyenda-rango">Rango normal de venta</span>
        <span className="leyenda leyenda-pred">Pronóstico</span>
        <span className="leyenda leyenda-hornear">Hornear</span>
      </div>
      <ul className="lista-porque">
        {datos.recomendaciones.map((r) => <Explicacion key={r.producto_id} r={r} />)}
      </ul>
    </section>
  )
}
