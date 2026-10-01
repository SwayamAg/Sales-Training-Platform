// Frontend runtime configuration.
// BACKEND_URL: origin of the FastAPI backend. When the backend serves this
// frontend (the normal setup) it is the page's own origin. When the frontend
// is served on its own (serve.bat on port 5500, or opened as a file), it
// points at the API server on port 8000 — change it here if that differs.
window.APP_CONFIG = {
  BACKEND_URL: (window.location.protocol === 'file:' || window.location.port === '5500')
    ? 'http://127.0.0.1:8000'
    : window.location.origin,
};
