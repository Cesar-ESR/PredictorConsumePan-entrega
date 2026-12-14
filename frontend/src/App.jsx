import { useCallback, useEffect, useState } from 'react'
import { obtenerRecomendacion, usaDatosDePrueba } from './api.js'
import Aviso from './componentes/Aviso.jsx'
import HojaDelDia from './pantallas/HojaDelDia.jsx'
import ComoFunciona from './pantallas/ComoFunciona.jsx'
import PorQue from './pantallas/PorQue.jsx'
import Resultados from './pantallas/Resultados.jsx'

const PESTANAS = [
  { id: 'hoja', nombre: 'Hoja del día' },
  { id: 'porque', nombre: '¿Por qué ese número?' },
  { id: 'resultados', nombre: 'Resultados' },
  { id: 'arquitectura', nombre: 'Cómo funciona' },
]

export default function App() {
  const [pestana, setPestana] = useState('hoja')
  const [estado, setEstado] = useState({ cargando: true, datos: null, error: null })

  // Pide la recomendación; el estado "cargando" lo pone quien la llama.
  const cargar = useCallback(() => {
    obtenerRecomendacion()
      .then((datos) => setEstado({ cargando: false, datos, error: null }))
      .catch((error) => {
        console.error(error)
        setEstado({ cargando: false, datos: null, error })
      })
  }, [])

  useEffect(cargar, [cargar])

  const reintentar = () => {
    setEstado({ cargando: true, datos: null, error: null })
    cargar()
  }

  // Solo la hoja y el "¿por qué?" dependen de la recomendación; las demás pestañas se ven siempre.
  const necesitaDatos = pestana === 'hoja' || pestana === 'porque'
  let contenido
  if (necesitaDatos && estado.cargando) contenido = <p className="estado">Cargando la recomendación…</p>
  else if (necesitaDatos && estado.error) contenido = <Aviso error={estado.error} onReintentar={reintentar} />
  else if (pestana === 'hoja') contenido = <HojaDelDia datos={estado.datos} />
  else if (pestana === 'porque') contenido = <PorQue datos={estado.datos} />
  else if (pestana === 'resultados') contenido = <Resultados />
  else contenido = <ComoFunciona />

  return (
    <>
      <div className="contenedor">
        <header className="cabecera no-imprimir">
          <p className="marca">Copiloto de panaderías</p>
          {usaDatosDePrueba && <p className="etiqueta-prueba">Datos de ejemplo</p>}
        </header>
        {/* Las pestañas se pegan a la ventana: la activa comparte su fondo y su borde */}
        <nav className="pestanas no-imprimir" aria-label="Secciones">
          {PESTANAS.map((p) => {
            const activa = pestana === p.id
            return (
              <button key={p.id} type="button" aria-current={activa ? 'page' : undefined}
                className="pestana" onClick={() => setPestana(p.id)}>
                {activa && <img src="/favicon.svg" alt="" className="pestana-logo" />}
                {p.nombre}
              </button>
            )
          })}
        </nav>
        <main className="ventana">{contenido}</main>
      </div>
    </>
  )
}
