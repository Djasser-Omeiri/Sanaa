import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource/poppins/400.css'
import '@fontsource/poppins/500.css'
import '@fontsource/poppins/600.css'
import '@fontsource/poppins/700.css'
import '@fontsource/poppins/800.css'
import './styles/global.css'
import './styles/auth.css'
import './styles/worker.css'
import './styles/client.css'
import './styles/staff.css'
import './styles/dashboard-theme.css' // colourful dashboards; remove this line to go back to the plain look
import App from './App.jsx'
import './i18n'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
