// Resultados de la evaluación: qué tan bien pronostica el modelo y cuánto ahorra en pesos.
import { useState } from 'react'
import { ahorro, entrevista, modelo, periodo, politicas } from '../datos/resultados.js'
import { pesos } from '../formato.js'

const pct = (n) => `${n.toLocaleString('es-MX', { maximumFractionDigits: 1 })} %`
const redondo = (n) => pesos(n).replace(/\.00$/, '')

export default function Resultados() {
  const aOjo = politicas.find((p) => p.id === 'a_ojo')
  const copiloto = politicas.find((p) => p.id === 'copiloto')
  return (
    <section>
      <h1 className="titulo-pagina">Resultados</h1>
      <p className="intro">
        Probamos el copiloto con ventas reales de una panadería, de {periodo}: datos que el modelo
        nunca vio al entrenarse, con los precios de la panadería que entrevistamos.
      </p>

      <ul className="kpis">
        <li className="panel kpi">
          <p className="kpi-etiqueta">Pérdida al mes, contra hornear a ojo</p>
          <p className="kpi-valor">−{pct(ahorro.pct)}</p>
          <p className="kpi-detalle">≈ {redondo(ahorro.pesosMes)} menos al mes entre pan tirado y ventas perdidas</p>
        </li>
        <li className="panel kpi">
          <p className="kpi-etiqueta">Error del pronóstico</p>
          <p className="kpi-valor">−{pct(modelo.mejoraPct)}</p>
          <p className="kpi-detalle">
            Se equivoca por {modelo.maeModelo.toFixed(1)} piezas al día y por pan, contra {modelo.maeReferencia.toFixed(1)} del
            promedio de 4 semanas
          </p>
        </li>
        <li className="panel kpi">
          <p className="kpi-etiqueta">Clientes que encuentran su pan</p>
          <p className="kpi-valor">{pct(copiloto.servicio)}</p>
          <p className="kpi-detalle">contra {pct(aOjo.servicio)} horneando a ojo</p>
        </li>
      </ul>

      <GraficaPerdida />

      <div className="panel bloque">
        <h2 className="subtitulo">Lo que nos contó la panadería</h2>
        <ul className="lista-simple">
          {entrevista.map((t) => <li key={t}>{t}</li>)}
        </ul>
      </div>

      <p className="nota">
        Ventas reales de una panadería francesa (Kaggle), adaptadas a nuestros cinco panes. Cuernito y
        polvorón no estaban en la lista de precios: usan un precio aproximado de $7. Metodología completa en{' '}
        <a href="https://github.com/Cesar-ESR/PredictorConsumePan-entrega/blob/main/ml/README.md">ml/README.md</a>.
      </p>
    </section>
  )
}

// Barras horizontales con énfasis: el copiloto en color pan, las demás en gris trigo.
// Pasar el cursor (o el foco del teclado) por una barra muestra de qué se compone.
function GraficaPerdida() {
  const [activa, setActiva] = useState('copiloto')
  const maximo = Math.max(...politicas.map((p) => p.total))
  const elegida = politicas.find((p) => p.id === activa)
  return (
    <div className="panel bloque">
      <h2 className="subtitulo">Pérdida al mes según cómo se decide cuánto hornear</h2>
      <ul className="perdidas" aria-label="Pérdida mensual por forma de decidir">
        {politicas.map((p) => (
          <li key={p.id} className={`perdida-fila${p.id === 'copiloto' ? ' perdida-fila-destacada' : ''}`}
            tabIndex={0} onMouseEnter={() => setActiva(p.id)} onFocus={() => setActiva(p.id)}
            aria-label={`${p.nombre}: ${redondo(p.total)} al mes`}>
            <span className="perdida-nombre">{p.nombre}</span>
            <span className="perdida-pista">
              <span className="perdida-barra" style={{ width: `${(p.total / maximo) * 100}%` }} />
            </span>
            <span className="perdida-valor">{redondo(p.total)}</span>
          </li>
        ))}
      </ul>
      <p className="perdida-detalle" aria-live="polite">
        <strong>{elegida.nombre}</strong> ({elegida.detalle}): {redondo(elegida.merma)} de pan que sobra
        + {redondo(elegida.ventaPerdida)} de ventas perdidas por pan que faltó.
      </p>
      <details className="tabla-datos">
        <summary>Ver tabla</summary>
        <table>
          <thead>
            <tr><th>Forma de decidir</th><th>Pan que sobra</th><th>Ventas perdidas</th><th>Total al mes</th><th>Clientes atendidos</th></tr>
          </thead>
          <tbody>
            {politicas.map((p) => (
              <tr key={p.id}>
                <td>{p.nombre}</td><td>{redondo(p.merma)}</td><td>{redondo(p.ventaPerdida)}</td>
                <td>{redondo(p.total)}</td><td>{pct(p.servicio)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}
