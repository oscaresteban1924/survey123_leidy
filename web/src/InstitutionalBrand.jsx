import edu from './assets/edu.png'
import medellin from './assets/medellin.png'
import './institutional-brand.css'

export default function InstitutionalBrand() {
  return <header role="banner" className="institutional-brand" aria-label="Identidad institucional">
    <div className="institutional-title"><span>GESTIÓN DE INFORMACIÓN GEOGRÁFICA</span><strong>Encuestas y datos del territorio</strong>    <a href="https://www.medellin.gov.co/es/wp-content/uploads/2026/08/Manual-de-Identidad-Visual_V20.pdf" target="_blank" rel="noopener noreferrer">Manual de identidad visual de Medellín (PDF)</a></div>
    <div className="institutional-logos">
      <img className="institutional-edu" src={edu} alt="Empresa de Desarrollo Urbano — EDU"/>
      <img className="institutional-district" src={medellin} alt="Alcaldía de Medellín — Distrito de Ciencia, Tecnología e Innovación"/>
    </div>

  </header>
}
