import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'
import AdminGate from './AdminGate.jsx'
import ServiceResponse from './ServiceResponse.jsx'

// Owners arrive from the alert email at  /?respond=<token>  - a standalone page with no dashboard.
const params = new URLSearchParams(window.location.search)
const respondToken = params.get('respond')

createRoot(document.getElementById('root')).render(
  <StrictMode>
    {respondToken ? (
      <ServiceResponse token={respondToken} intent={params.get('intent')} />
    ) : (
      <AdminGate>
        <App />
      </AdminGate>
    )}
  </StrictMode>,
)
