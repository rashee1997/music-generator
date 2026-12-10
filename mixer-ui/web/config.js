// Where the page finds the API when it is not served by mixer-ui/api/server.py itself.
// Leave empty for same origin; set e.g. 'http://127.0.0.1:8765' when hosting mixer-ui/web/ with any static server.
// A ?api=<url> query parameter overrides this.
window.MIXER_API = window.MIXER_API || '';
