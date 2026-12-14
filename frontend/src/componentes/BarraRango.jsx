// Barra horizontal: rango normal de venta (p10–p90), pronóstico y cuánto hornear.
export default function BarraRango({ rango, pred, piezas }) {
  const max = Math.max(rango.p90, piezas, pred) * 1.1 || 1
  const pos = (v) => `${(v / max) * 100}%`

  return (
    <div className="barra" role="img"
      aria-label={`Venta normal entre ${rango.p10} y ${rango.p90}; pronóstico ${Math.round(pred)}; hornear ${piezas}`}>
      <div className="barra-pista" />
      <div className="barra-rango" style={{ left: pos(rango.p10), width: pos(rango.p90 - rango.p10) }} />
      <div className="barra-marca barra-pred" style={{ left: pos(pred) }} title="Pronóstico" />
      <div className="barra-marca barra-hornear" style={{ left: pos(piezas) }} title="Hornear" />
      <span className="barra-etq" style={{ left: pos(rango.p10) }}>{rango.p10}</span>
      <span className="barra-etq" style={{ left: pos(rango.p90) }}>{rango.p90}</span>
    </div>
  )
}
