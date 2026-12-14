import { textoMotivo } from '../formato.js'

export default function Motivos({ motivos }) {
  if (!motivos.length) return <p className="motivos-vacio">Día normal</p>
  return (
    <ul className="motivos">
      {motivos.map((m) => (
        <li key={m.codigo} className={`motivo motivo-${m.efecto}`}>
          <span aria-hidden="true">{m.efecto === 'sube' ? '▲' : '▼'}</span> {textoMotivo(m)}
        </li>
      ))}
    </ul>
  )
}
