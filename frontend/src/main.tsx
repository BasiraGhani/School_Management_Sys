import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import '@/lib/zodConfig'
import '@/i18n'
import { App } from '@/app/App'
import './index.css'

const rootElement = document.getElementById('root')
if (!rootElement) throw new Error('Missing #root element in index.html')

createRoot(rootElement).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
