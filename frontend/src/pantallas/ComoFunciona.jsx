// Cómo funciona: lo que pasa cada madrugada, paso por paso, con el servicio de AWS de cada paso.
const PASOS = [
  {
    hora: '3:00 a. m.',
    titulo: 'Se despierta solo',
    texto: 'Cada madrugada, un programador de tareas arranca el proceso para la panadería, sin que nadie haga nada.',
    servicios: ['Amazon EventBridge Scheduler'],
  },
  {
    titulo: 'Lee las ventas recientes',
    texto: 'Toma las ventas de los últimos 35 días: cuántas piezas de cada pan se vendieron y a qué hora se acabaron.',
    servicios: ['Amazon S3', 'AWS Lambda'],
  },
  {
    titulo: 'Pronostica la venta del día',
    texto: 'Un modelo de aprendizaje automático (XGBoost) estima cuánto se va a vender de cada pan y su rango normal, según el día de la semana, la quincena, los festivos y lo que pasó ayer.',
    servicios: ['Amazon SageMaker'],
  },
  {
    titulo: 'Decide cuánto hornear',
    texto: 'Compara cuánto pierdes si te falta una pieza (la venta que no hiciste) contra cuánto si te sobra (lo que costó hacerla) y elige la cantidad que menos dinero pierde. Esta cuenta la hace el código, no la inteligencia artificial.',
    servicios: ['AWS Lambda'],
  },
  {
    titulo: 'Escribe el mensaje',
    texto: 'Una inteligencia artificial generativa redacta el mensaje para el panadero con las cantidades y sus motivos. El código revisa que cada cifra coincida; si no, usa un mensaje de respaldo.',
    servicios: ['Amazon Bedrock'],
  },
  {
    titulo: 'Lo deja listo para el panadero',
    texto: 'La recomendación se guarda y esta página la consulta cuando la abres. La hoja se puede imprimir para pegarla junto al horno.',
    servicios: ['Amazon DynamoDB', 'Amazon API Gateway', 'AWS Amplify'],
  },
]

export default function ComoFunciona() {
  return (
    <section>
      <h1 className="titulo-pagina">Cómo funciona</h1>
      <p className="intro">
        Todo corre en la nube de AWS, sin servidores encendidos todo el día: cada servicio se usa
        solo unos segundos cada madrugada.
      </p>

      <ol className="pasos">
        {PASOS.map((p, i) => (
          <li key={p.titulo} className="panel paso">
            <span className="paso-numero" aria-hidden="true">{i + 1}</span>
            <div className="paso-cuerpo">
              <h2 className="subtitulo">
                {p.titulo}
                {p.hora && <span className="paso-hora"> · {p.hora}</span>}
              </h2>
              <p className="paso-texto">{p.texto}</p>
              <ul className="servicios" aria-label="Servicios de AWS">
                {p.servicios.map((s) => <li key={s} className="servicio">{s}</li>)}
              </ul>
            </div>
          </li>
        ))}
      </ol>

      <blockquote className="mensaje">
        La inteligencia artificial redacta, pero nunca decide cuánto hornear: las cantidades salen de
        las cuentas y el código verifica cada cifra del mensaje.
      </blockquote>
    </section>
  )
}
