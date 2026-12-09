// The frontend's starting point: the browser loads index.html, which loads this file, which draws <App/>.
// From here on, React controls everything inside the page element with the id "root".

// Core React library for building user-interface components.
import React from 'react'
// ReactDOM connects React to the browser's page (the DOM).
import ReactDOM from 'react-dom/client'
// The root component that contains the whole AeroGuard application.
import App from './App'
// Global styles, including the Tailwind CSS setup.
import './index.css'

// Find the empty root element in index.html and start the React tree inside it.
ReactDOM.createRoot(document.getElementById('root')!).render(
  // StrictMode highlights potential problems by rendering components twice (development mode only).
  <React.StrictMode>
    {/* The application itself. */}
    <App />
  {/* Close the StrictMode wrapper and the render call. */}
  </React.StrictMode>,
)
