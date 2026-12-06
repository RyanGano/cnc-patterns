import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router/dom'
import { patterns } from 'virtual:patterns'
import { createAppRouter } from './router'
import './index.css'

const root = document.getElementById('root')
if (!root) throw new Error('#root missing from index.html')

createRoot(root).render(
  <StrictMode>
    <RouterProvider router={createAppRouter(patterns)} />
  </StrictMode>,
)
