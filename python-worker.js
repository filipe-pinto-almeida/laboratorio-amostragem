/* Python executado num Web Worker para manter a página utilizável. */
const PYODIDE_BASE = 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/';
let pythonReady;

async function initialize() {
  self.postMessage({type: 'status', message: 'A carregar o Python no navegador…'});
  importScripts(`${PYODIDE_BASE}pyodide.js`);
  const pyodide = await loadPyodide({indexURL: PYODIDE_BASE});
  self.postMessage({type: 'status', message: 'A preparar o motor da simulação…'});
  const response = await fetch(new URL('simulador.py?v=20261128-2', self.location.href));
  if (!response.ok) throw new Error('Não foi possível carregar o código da simulação.');
  const source = await response.text();
  pyodide.runPython(source);
  return pyodide;
}

self.onmessage = async ({data}) => {
  if (data.type === 'init') {
    try {
      pythonReady ||= initialize();
      const pyodide = await pythonReady;
      self.postMessage({type: 'ready', pythonVersion: pyodide.runPython('import sys; sys.version.split()[0]')});
    } catch (error) {
      self.postMessage({type: 'error', phase: 'init', message: String(error.message || error)});
    }
    return;
  }
  if (data.type !== 'simulate') return;
  try {
    const pyodide = await pythonReady;
    if (!pyodide) throw new Error('O Python ainda não está pronto.');
    pyodide.globals.set('_web_config_json', JSON.stringify(data.config));
    const serialized = pyodide.runPython(`
import json
_web_config = json.loads(_web_config_json)
json.dumps(run_simulation(
    sample_n=_web_config['sample_n'],
    seed=_web_config['seed'],
    confidence=_web_config['confidence'],
    repetitions=_web_config['repetitions']
), ensure_ascii=False)
`);
    self.postMessage({type: 'result', requestId: data.requestId, result: JSON.parse(serialized)});
  } catch (error) {
    self.postMessage({type: 'error', phase: 'simulation', requestId: data.requestId, message: String(error.message || error)});
  }
};
