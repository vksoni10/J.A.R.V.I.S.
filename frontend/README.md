# JARVIS web interface

React + Vite + Tailwind. It talks to the backend through Vite's proxy, so the browser only ever
connects to this server.

    npm install        # once
    npm run dev        # http://127.0.0.1:5173  (start the backend first)
    npm test           # unit, component and accessibility tests
    npm run lint
    npm run build

Open the app at http://127.0.0.1:5173 (not localhost): the backend only accepts that origin.
