// The page around the Python app. The Flask app runs in worker.js and answers
// requests with the same HTML it serves on a real server; this file turns them into
// page views:
// - app paths live in the URL hash (#/search?q=...), so links, back and forward and
//   reloads work on a static host,
// - forms, fetch("/summary") and navigator.sendBeacon("/dwell") are sent to the worker,
// - the "Our pick" prompt goes from here to Groq with the visitor's own key,
// - the about screen (start-up progress, the key, what runs where) can be reopened
//   from the strip at the top and from the footer.

(() => {
  const KEY_STORAGE = "groq-api-key";
  const GROQ_URL = "https://api.groq.com/openai/v1/chat/completions";
  const APP_HOST = "http://localhost";  // the host Flask's test client answers as

  const worker = new Worker("worker.js", {type: "module"});
  const pending = new Map();
  let nextId = 0, currentPath = null, started = false, entered = false;

  // --- The visitor's Groq key (never sent to the worker) -----------------------------

  const storage = {
    get: () => { try { return localStorage.getItem(KEY_STORAGE) || ""; } catch { return ""; } },
    set: value => { try { value ? localStorage.setItem(KEY_STORAGE, value) : localStorage.removeItem(KEY_STORAGE); } catch {} },
  };
  let groqKey = storage.get();

  // --- Talking to the worker -------------------------------------------------------

  function send(method, path, body, headers = {}) {
    const request = {
      method, path, body, llm: Boolean(groqKey),
      headers: {"User-Agent": navigator.userAgent, ...(currentPath ? {Referer: APP_HOST + currentPath} : {}), ...headers},
    };
    return new Promise(resolve => {
      const id = ++nextId;
      pending.set(id, resolve);
      worker.postMessage({id, request});
    });
  }

  worker.onmessage = ({data}) => {
    if (data.type === "progress") return showProgress(data.step, data.done);
    if (data.type === "sizes") return showSizes(data.sizes);
    if (data.type === "bytes") return showBytes(data.step, data.received);
    if (data.type === "ready") return onReady();
    if (data.type === "failed") return showFailure(data.error);
    pending.get(data.id)?.(data.response);
    pending.delete(data.id);
  };
  worker.onerror = event => showFailure(event.message || "The Python worker could not start.");

  const isAppPath = url => typeof url === "string" && url.startsWith("/") && !url.startsWith("//") && !url.startsWith("/static/");

  // --- The about screen -------------------------------------------------------------

  const about = document.getElementById("about");
  const enterButton = document.getElementById("enter");
  const startedAt = performance.now();

  // Each step has a bar that fills as its files download, and then stays full with the
  // step's size. The web app step downloads nothing: its bar fills when it starts.
  const sizes = {}, megabytes = bytes => (bytes / 1e6).toFixed(1);
  const stepItem = step => about.querySelector(`.about-steps [data-step="${step}"]`);
  for (const item of about.querySelectorAll(".about-steps li")) {
    item.insertAdjacentHTML("beforeend", '<span class="step-state"></span><span class="step-bar"><span></span></span>');
  }
  const setStep = (item, fraction, text) => {
    item.querySelector(".step-bar span").style.transform = `scaleX(${Math.min(1, fraction)})`;
    item.querySelector(".step-state").textContent = text;
  };

  function showSizes(stepSizes) {
    Object.assign(sizes, stepSizes);
    for (const [step, total] of Object.entries(sizes)) setStep(stepItem(step), 0, `${megabytes(total)} MB`);
  }

  function showBytes(step, received) {
    const item = stepItem(step), total = sizes[step];
    if (!item || !total || item.classList.contains("done")) return;
    setStep(item, received / total, `${megabytes(Math.min(received, total))} / ${megabytes(total)} MB`);
  }

  function showProgress(step, done) {
    const item = stepItem(step);
    if (!item) return;
    item.classList.toggle("active", !done);
    item.classList.toggle("done", Boolean(done));
    if (done) setStep(item, 1, sizes[step] ? `${megabytes(sizes[step])} MB` : "Ready");
    else if (!sizes[step]) setStep(item, 0, "Starting…");
  }

  function showFailure(message) {
    const box = about.querySelector(".about-error");
    box.hidden = false;
    box.textContent = `The app could not start: ${message}. Try reloading the page, or use a recent browser.`;
    enterButton.textContent = "Could not start";
  }

  async function onReady() {
    started = true;
    console.info(`Python app ready in ${((performance.now() - startedAt) / 1000).toFixed(1)} s`);
    await load(hashPath());  // rendered behind the about screen, so entering is instant
    enterButton.disabled = false;
    enterButton.textContent = "Enter the shop";
  }

  function openAbout() {
    enterButton.textContent = started ? "Back to the shop" : enterButton.textContent;
    about.hidden = false;
    document.documentElement.classList.add("about-open");
    about.scrollTop = 0;
    enterButton.focus({preventScroll: true});
  }

  function closeAbout() {
    if (!started) return;
    entered = true;
    about.hidden = true;
    document.documentElement.classList.remove("about-open");
  }

  enterButton.addEventListener("click", closeAbout);
  addEventListener("keydown", event => { if (event.key === "Escape" && entered && !about.hidden) closeAbout(); });
  document.addEventListener("click", event => {
    if (event.target.closest("[data-about]")) { event.preventDefault(); openAbout(); }
  });
  document.documentElement.classList.add("about-open");

  // The key form
  const keyForm = document.getElementById("key-form");
  const keyInput = document.getElementById("key-input");
  const keyRemove = document.getElementById("key-remove");
  const keyStatus = document.getElementById("key-status");

  function showKeyState(message) {
    keyInput.value = groqKey;
    keyRemove.hidden = !groqKey;
    keyStatus.textContent = message || (groqKey
      ? "AI pick is on, with your key."
      : "AI pick is off. Everything else works without a key.");
    for (const label of document.querySelectorAll(".strip-pick")) label.textContent = pickLabel();
  }
  const pickLabel = () => groqKey ? "AI pick on" : "AI pick off";

  function setKey(value, message) {
    groqKey = value;
    storage.set(groqKey);
    showKeyState(message);
    if (started) load(currentPath || hashPath());  // show or hide the Our pick box behind
  }

  keyForm.addEventListener("submit", event => {
    event.preventDefault();
    const value = keyInput.value.trim();
    if (value) setKey(value, "Saved. AI pick is on: search for something to see it.");
  });
  keyRemove.addEventListener("click", () => setKey("", "Key removed. AI pick is off."));
  showKeyState();

  // --- Page views -------------------------------------------------------------------

  const hashPath = () => decodeURI(location.hash.slice(1)) || "/";
  const scrollPositions = new Map();
  let ownNavigation = false;

  function navigate(path) {
    if (path === hashPath()) return load(path);
    ownNavigation = true;
    location.hash = path;  // hashchange loads it, and back and forward work as usual
  }

  addEventListener("hashchange", () => {
    if (!started) return;
    const restore = !ownNavigation;
    ownNavigation = false;
    load(hashPath(), restore);
  });

  async function load(path, restoreScroll = false) {
    if (currentPath) scrollPositions.set(currentPath, scrollY);
    document.documentElement.classList.add("loading");
    const response = await send("GET", path);
    document.documentElement.classList.remove("loading");
    if (response.status >= 300 && response.status < 400 && response.location) {
      const target = new URL(response.location, APP_HOST + path);
      const next = target.pathname + target.search;
      history.replaceState(null, "", "#" + next);
      return load(next);
    }
    render(response.body);
    currentPath = path;
    scrollTo(0, restoreScroll ? scrollPositions.get(path) || 0 : 0);
  }

  // Listeners and timers that a page's scripts add to window or document, removed when
  // the page is left (a real page load would drop them).
  let pageListeners = [], pageTimers = [];
  for (const target of [window, document]) {
    const add = target.addEventListener.bind(target);
    target.addEventListener = (type, listener, options) => {
      if (started) pageListeners.push([target, type, listener, options]);
      return add(type, listener, options);
    };
  }
  const setIntervalOriginal = window.setInterval.bind(window);
  window.setInterval = (...args) => { const id = setIntervalOriginal(...args); pageTimers.push(id); return id; };

  function leavePage() {
    dispatchEvent(new PageTransitionEvent("pagehide"));  // the product page sends its dwell time
    for (const [target, type, listener, options] of pageListeners) target.removeEventListener(type, listener, options);
    pageTimers.forEach(clearInterval);
    pageListeners = [];
    pageTimers = [];
  }

  function render(html) {
    leavePage();
    const page = new DOMParser().parseFromString(html, "text/html");
    document.title = page.title;
    for (const element of page.querySelectorAll("[href], [src]")) {
      for (const attribute of ["href", "src"]) {
        let value = element.getAttribute(attribute);
        if (value === null) continue;
        if (value.startsWith(APP_HOST + "/")) value = value.slice(APP_HOST.length);  // the "back to results" link
        if (value.startsWith("/static/")) element.setAttribute(attribute, value.slice(1));
        else if (isAppPath(value) && element.tagName === "A") element.setAttribute(attribute, "#" + value);
      }
    }
    describeDemo(page);
    // The about screen stays where it is (moving it would reset its scroll position).
    for (const node of [...document.body.childNodes]) if (node !== about) node.remove();
    about.before(...page.body.childNodes);
    // Scripts inserted this way do not run, so each one is re-created. The braces give
    // each page its own scope, as a new page load would.
    for (const old of document.body.querySelectorAll("script")) {
      const script = document.createElement("script");
      script.textContent = `{\n${old.textContent}\n}`;
      old.replaceWith(script);
    }
  }

  // What this copy of the site adds to the app's pages: the strip and the footer say
  // that it runs in the browser and link to the about screen.
  function describeDemo(page) {
    const strip = page.querySelector(".strip");
    if (strip) {
      strip.classList.add("demo-strip");
      strip.replaceChildren(
        Object.assign(page.createElement("span"), {className: "strip-long", textContent: "28,000 products, ranked by our own engine, running in your browser"}),
        Object.assign(page.createElement("span"), {className: "strip-short", textContent: "Running in your browser"}),
        Object.assign(page.createElement("button"), {type: "button", className: "strip-about", textContent: "About this demo"}),
        Object.assign(page.createElement("span"), {className: "strip-pick", textContent: pickLabel()}),
      );
      strip.querySelector(".strip-about").dataset.about = "";
    }
    const project = [...page.querySelectorAll(".site-footer nav")].find(nav => nav.getAttribute("aria-label") === "Project");
    if (project) {
      const item = page.createElement("li");
      item.append(Object.assign(page.createElement("a"), {href: "#", textContent: "About this demo"}));
      item.firstChild.dataset.about = "";
      project.querySelector("ul").append(item);
      project.append(Object.assign(page.createElement("p"), {
        className: "footer-setup",
        textContent: "This copy runs client-side: the Python server (Flask, pandas, NLTK) runs in your browser on " +
          "WebAssembly, with the index computed in advance. Your searches and visit stay in this tab.",
      }));
    }
    const legal = page.querySelector(".footer-legal");
    if (legal) legal.append(" This hosted version moves the server into your browser, so anyone can try it without one.");
    // The dashboard's simulated visitors come with this site, not from the --demo flag.
    const intro = page.querySelector(".dashboard .intro");
    if (intro) {
      for (const node of intro.childNodes) {
        if (node.nodeType === Node.TEXT_NODE && node.textContent.includes("(the app was started with")) {
          node.textContent = node.textContent.replace(/\(the app was started with\s*$/, "(they come with this demo, and your own visit is added live).");
          node.nextSibling?.remove();  // <code>--demo</code>
          if (node.nextSibling?.nodeType === Node.TEXT_NODE) node.nextSibling.textContent = node.nextSibling.textContent.replace(/^\)\./, "");
        }
      }
    }
  }

  // Forms of the app (the search boxes) become page views too.
  document.addEventListener("submit", event => {
    const form = event.target;
    const action = form.getAttribute("action");
    if (!isAppPath(action) || (form.method || "get").toLowerCase() !== "get") return;
    event.preventDefault();
    const query = new URLSearchParams(new FormData(form)).toString();
    navigate(action + (query ? "?" + query : ""));
  });

  // --- fetch and sendBeacon from the app's own scripts -------------------------------

  const realFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input.url;
    if (!isAppPath(url)) return realFetch(input, init);
    const response = await send(init.method || "GET", url, init.body);
    if (response.llm) return Response.json(await askGroq(response.llm));
    return new Response(response.body, {status: response.status, headers: {"Content-Type": response.type}});
  };

  const realBeacon = navigator.sendBeacon.bind(navigator);
  navigator.sendBeacon = (url, data) => {
    if (!isAppPath(url)) return realBeacon(url, data);
    Promise.resolve(data instanceof Blob ? data.text() : String(data ?? ""))
      .then(body => send("POST", url, body, {"Content-Type": "application/json"}));
    return true;
  };

  // --- The LLM call, with the visitor's key -----------------------------------------

  const answers = new Map();  // like rag.complete's cache: the same prompt is asked once

  async function askGroq({prompt, model}) {
    if (answers.has(prompt)) return {text: answers.get(prompt), model};
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 20000);
    let reply;
    try {
      reply = await realFetch(GROQ_URL, {
        method: "POST",
        headers: {"Authorization": `Bearer ${groqKey}`, "Content-Type": "application/json"},
        body: JSON.stringify({model, messages: [{role: "user", content: prompt}]}),
        signal: controller.signal,
      });
    } catch {
      return {text: null, error: "The summary service could not be reached."};
    } finally {
      clearTimeout(timeout);
    }
    // The same messages as rag.complete gives on the server.
    if (reply.status === 429) return {text: null, error: "The summary service is busy (rate limit reached). Try again in a minute."};
    if (reply.status === 401) return {text: null, error: "The summary service rejected the API key. Check it in About this demo, at the top."};
    if (!reply.ok) return {text: null, error: "The summary service failed to answer."};
    const text = (await reply.json()).choices?.[0]?.message?.content || "";
    answers.set(prompt, text);
    return {text, model};
  }
})();
