// Runs the Python web app off the main thread, so the page stays responsive while
// Pyodide starts. The page sends {id, request}, the worker answers {id, response}.
// While starting, it reports each step, and the bytes each step has downloaded.
// The runtime, the packages and the data download in parallel.

const HOME = "/home/pyodide";
const progress = (step, done) => postMessage({type: "progress", step, done});

// --- Download progress: every fetch made during a step counts towards that step ---------

const received = {python: 0, packages: 0, data: 0};
const reported = {};
let phase = null;

function count(step, bytes) {
  received[step] += bytes;
  const now = performance.now();
  if (now - (reported[step] ?? 0) > 80) {  // at most about a dozen updates a second
    reported[step] = now;
    postMessage({type: "bytes", step, received: received[step]});
  }
}

function counted(response, step) {
  if (!step || !response.body) return response;
  const body = response.body.pipeThrough(new TransformStream({
    transform(chunk, controller) { count(step, chunk.byteLength); controller.enqueue(chunk); },
  }));
  return new Response(body, {status: response.status, statusText: response.statusText, headers: response.headers});
}

const nativeFetch = globalThis.fetch.bind(globalThis);
// Pyodide and micropip download with fetch, so wrapping it measures their downloads too.
globalThis.fetch = async (input, init) => counted(await nativeFetch(input, init), phase);

async function fetchBytes(path, version) {
  const response = counted(await nativeFetch(`${path}?v=${version}`), "data");
  if (!response.ok) throw new Error(`Could not download ${path} (${response.status})`);
  return new Uint8Array(await response.arrayBuffer());
}

// --- Start-up ---------------------------------------------------------------------------

// Downloads a file so it is in the browser's cache when Pyodide or micropip asks for it.
async function prefetch(url) {
  try { await counted(await nativeFetch(url), "packages").arrayBuffer(); } catch {}  // they retry anyway
}

async function start() {
  const manifest = await (await nativeFetch("manifest.json", {cache: "no-cache"})).json();
  const {pyodide: indexURL, packages, package_files, files, wheels, sizes} = manifest;
  postMessage({type: "sizes", sizes});

  // The three downloads run at the same time: the runtime, the packages and our data.
  const wheelURLs = wheels.map(name => new URL("wheels/" + name, location).href);
  progress("python");
  progress("packages");
  progress("data");
  const downloads = Object.fromEntries(Object.entries(files).map(([path, version]) => [path, fetchBytes(path, version)]));
  Promise.all(Object.values(downloads)).then(() => progress("data", true), () => {});
  const packageDownloads = Promise.all([...package_files.map(name => indexURL + name), ...wheelURLs].map(prefetch));

  phase = "python";
  const {loadPyodide} = await import(indexURL + "pyodide.mjs");
  const pyodide = await loadPyodide({indexURL});
  phase = null;  // the packages were counted by prefetch, and now come from the cache
  progress("python", true);

  await packageDownloads;
  await pyodide.loadPackage(packages);
  const micropip = pyodide.pyimport("micropip");
  await micropip.install.callKwargs(wheelURLs, {deps: false});
  progress("packages", true);

  pyodide.FS.mkdirTree(`${HOME}/data`);
  for (const [path, bytes] of Object.entries(downloads)) {
    const data = await bytes;
    if (path === "python.zip") pyodide.unpackArchive(data, "zip", {extractDir: `${HOME}/app`});
    else if (path === "nltk_data.zip") pyodide.unpackArchive(data, "zip", {extractDir: `${HOME}/nltk_data`});
    else pyodide.FS.writeFile(`${HOME}/${path}`, data);
  }

  progress("app");
  pyodide.runPython(`
import sys
sys.path.insert(0, "${HOME}/app")
import nltk
nltk.data.path.insert(0, "${HOME}/nltk_data")
import boot
browser = boot.Browser("${HOME}/data")
`);
  const browser = pyodide.globals.get("browser");
  progress("app", true);
  return browser;
}

const ready = start();
ready.then(() => postMessage({type: "ready"}), error => postMessage({type: "failed", error: String(error)}));

onmessage = async event => {
  const {id, request} = event.data;
  try {
    const browser = await ready;
    postMessage({id, response: JSON.parse(browser.request(JSON.stringify(request)))});
  } catch (error) {
    postMessage({id, response: {status: 500, type: "text/plain", body: String(error)}});
  }
};
