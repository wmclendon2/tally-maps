// Copyright (c) 2026 Woody McLendon
// SPDX-License-Identifier: MIT
/* Tally's engine: answers "how many people are in this shape?" in the browser, from
 * downloaded country packs. index.html's <meta name="tally-data"> says where the data is.
 *
 * resolve() is a port of ingest/resolve.py and must stay in step with it: same automatic
 * resolution, same detail step, same cell limit, so the browser's answers equal the Python
 * reference's (scripts/browser_parity.py checks them in headless Chrome).
 *
 * Data: dist/packs/catalog.json lists each country's packs (parts) with their res-3
 * footprints (scripts/build_packs.py). A query works out which parts its cells fall in,
 * downloads the ones this browser does not have yet, checks their SHA-256, keeps them in
 * IndexedDB and sums from there. So the first polygon over a country costs a download and
 * every later one, including offline, does not. Two parts of the same H3 cell (a cell on
 * a border) are both summed.
 *
 * Memory: only the one resolution a query reads is kept from each part, and only up to
 * MEMORY_BUDGET (see there). country() answers for a whole country straight from its
 * packs, with no outline: the country picker in app.js. A continent takes the same path, from
 * one small overview pack holding only its coarse levels (F-33). A big country has an overview
 * too, which stands in for its parts at those levels, for a drawn shape as well (F-25).
 *
 * A deploy that rebuilds a country renames its pack files (they are named by content), so
 * a page loaded before it asks for files that are gone. A 404 on a pack makes a query read
 * the catalog again and run once more (F-31); the page gets a "tally:data-updated"
 * event, and app.js offers a reload. */

const TallyStatic = (() => {
  // ingest/resolve.py
  const AUTO_TARGET_CELLS = 4000;
  const MAX_CELLS_LIMIT = 40000;
  const MAX_DETAIL = 2;
  // The level a shape's edge is counted at (F-52), from the level Normal shows it at.
  const EDGE_FULL_FROM = 6;
  const EDGE_COARSE = 7;
  // scripts/build_packs.py FORMAT[0]: a pack with another major is refused, not misread.
  const PACK_MAJOR = 1;

  // Up to shell v25 every part a session touched stayed unpacked in memory, all its
  // resolutions, for good: a box over the whole USA kept ~250 MB, India another ~270 MB,
  // and scripts/browser_countries.py's stress pass ended at 763 MB. Now a query
  // keeps just the resolution it reads from each part, copied out of the unpacked file
  // (the finest level is ~85% of a part, the coarse ones a few percent), and the least
  // recently used of those go once they pass this. The file stays in IndexedDB, so
  // another resolution later costs an unpack (~50 ms a part), not a download. One query
  // can still briefly need more: its 40,000-cell limit bounds how much that can be.
  const MEMORY_BUDGET = 96e6;
  // Parts downloaded or unpacked at once. Each holds its download (~5 MB) and the
  // unpacked file (up to ~20 MB) until its tables are copied out, so this bounds the peak
  // while India's 16 parts load, and three keep a connection busy.
  const PART_CONCURRENCY = 3;

  let ready = null;
  let manifest = null;
  let catalog = null;
  let catalogBase = null;
  // install() puts new maps in place of these four, never changes them: a count keeps the ones
  // it started with, so a release noticed halfway cannot lose it the packs it already has.
  let byRoot = new Map(); // res-3 cell -> parts whose footprint holds it
  let parts = new Map(); // url -> part (catalog entry plus iso3, name, maxRes)
  // Overview packs, coarse levels only (F-33, F-25). Not in `parts` or `byRoot`: a continent's
  // must never be read for a drawn shape, or it would count the same people twice.
  let overviews = new Map();
  // A big country's overviews, by iso3: one of its coarse levels, and one of res 7 alone for
  // the edges of huge shapes (F-52). Each holds exactly what the country's parts hold at its
  // levels, so it may stand in for them, all of them or none: see standIns().
  let countryOverviews = new Map();
  // Overviews the catalog listed and the host answered "gone" for. Names mean one content, so
  // these stay out of standIns for as long as the page is open.
  const notServed = new Set();
  const tables = new Map(); // `${url}|${res}` -> {hi, lo, pop, bytes}, least recently used first
  let tableBytes = 0;
  const pendingTables = new Map(); // `${url}|${res}` -> Promise<table>, while loading
  const pendingFiles = new Map(); // url -> Promise<stored file bytes>, while downloading

  // ---- IndexedDB: one record per part, keyed by its content-hashed file name ----------

  const DB_NAME = "tally-packs";
  const STORE = "parts";
  let dbPromise = null;

  // Resolves to null where storage is unavailable (some private windows): the app then
  // still works, it just downloads again next visit.
  function db() {
    dbPromise ??= new Promise((resolve) => {
      try {
        const req = indexedDB.open(DB_NAME, 1);
        req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: "url" });
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => {
          console.warn("IndexedDB unavailable:", req.error);
          resolve(null);
        };
      } catch (err) {
        console.warn("IndexedDB unavailable:", err);
        resolve(null);
      }
    });
    return dbPromise;
  }

  async function idb(mode, op) {
    const d = await db();
    if (!d) return undefined;
    return new Promise((resolve, reject) => {
      const tx = d.transaction(STORE, mode);
      const req = op(tx.objectStore(STORE));
      tx.oncomplete = () => resolve(req?.result);
      tx.onerror = tx.onabort = () => reject(tx.error);
    });
  }

  const storedKeys = () => idb("readonly", (s) => s.getAllKeys()).then((k) => k ?? []);

  // Ask once for storage the browser will not clear under pressure. Chrome grants it to
  // installed or often-used sites, Firefox asks the user, Safari treats it as a hint.
  let persistAsked = false;
  function askPersist() {
    if (persistAsked) return;
    persistAsked = true;
    navigator.storage?.persist?.().catch(() => {});
  }

  // ---- reading packs --------------------------------------------------------------

  const isGzip = (buf) => {
    const b = new Uint8Array(buf, 0, 2);
    return b[0] === 0x1f && b[1] === 0x8b;
  };

  // Hosts differ on .gz files: most serve the bytes as they are, some decode them on the
  // way out. Check for the gzip magic number rather than trusting either.
  async function gunzipIfNeeded(buf) {
    if (!isGzip(buf)) return buf;
    const stream = new Blob([buf]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Response(stream).arrayBuffer();
  }

  async function sha256Hex(buf) {
    if (!crypto.subtle) return null; // insecure context (http://<lan-ip>): cannot check
    const d = new Uint8Array(await crypto.subtle.digest("SHA-256", buf));
    return Array.from(d, (b) => b.toString(16).padStart(2, "0")).join("");
  }

  async function verify(buf, part) {
    const want = isGzip(buf) ? part.sha256 : part.raw_sha256;
    const got = await sha256Hex(buf);
    if (got && got !== want)
      throw said(new Error(`${part.name} data failed its checksum`), "err.checksum", { country: part.iso3, name: part.name });
  }

  // Layout: scripts/build_packs.py. The one section wanted is copied out of the unpacked
  // file, so the rest of it can be freed; a part without that resolution reads as empty.
  function extract(raw, res) {
    const dv = new DataView(raw);
    const magic = String.fromCharCode(...new Uint8Array(raw, 0, 4));
    if (magic !== "TLYP") throw new Error("not a Tally data pack");
    if (dv.getUint16(4, true) !== PACK_MAJOR) throw new DataUpdatedError(...UPDATED);
    const n = dv.getUint32(8, true);
    const header = JSON.parse(new TextDecoder().decode(new Uint8Array(raw, 12, n)));
    const start = Math.ceil((12 + n) / 8) * 8;
    const s = header.sections.find((x) => x.resolution === res);
    const count = s ? s.count : 0;
    const buf = s ? raw.slice(start + s.offset, start + s.offset + 12 * count) : new ArrayBuffer(0);
    return {
      hi: new Uint32Array(buf, 0, count),
      lo: new Uint32Array(buf, 4 * count, count),
      pop: new Float32Array(buf, 8 * count, count),
      bytes: buf.byteLength,
    };
  }

  // A small semaphore: see PART_CONCURRENCY.
  let active = 0;
  const waiting = [];
  async function limited(fn) {
    while (active >= PART_CONCURRENCY) await new Promise((r) => waiting.push(r));
    active++;
    try {
      return await fn();
    } finally {
      active--;
      waiting.shift()?.();
    }
  }

  // An error a person may read carries `key` and `vars` for app.js to say it in their
  // language (web/i18n/); `message` stays English, for the console and the checks.
  const said = (err, key, vars = {}) => Object.assign(err, { key, vars });

  // A pack the catalog this page read lists, but the host no longer has: renamed by a
  // later deploy. Never shown as it is; withFreshCatalog() reads the catalog again.
  class PackGoneError extends Error {
    constructor(part) {
      super(`${part.name} data has moved`);
      this.name = "PackGoneError";
      this.part = part;
    }
  }
  // What a query ends with when the data changed under the page and a retry could not
  // make up for it: app.js shows the message with a Reload button.
  class DataUpdatedError extends Error {
    constructor(
      message = "Tally's data has been updated. Reload to get the latest.",
      key = "err.dataUpdated",
      vars = {},
    ) {
      super(message);
      this.name = "DataUpdatedError";
      said(this, key, vars);
    }
  }
  const UPDATED = ["Tally has been updated. Reload to get the latest.", "err.updated"];
  const isGone = (err) => err?.name === "PackGoneError";

  // Stream the file so the caller can show progress; `no-store` keeps a second copy out
  // of the HTTP cache, since IndexedDB already holds one.
  async function download(part, onBytes) {
    const failed = () =>
      said(
        new Error(`Could not download ${part.name} data. Check the connection and try again.`),
        "err.download",
        { country: part.iso3, name: part.name },
      );
    // With no connection fetch rejects with the browser's own words ("Failed to fetch").
    const r = await fetch(new URL(part.url, catalogBase), { cache: "no-store" }).catch((err) => {
      console.warn(`${part.url}:`, err);
      throw failed();
    });
    if (r.status === 404 || r.status === 410) throw new PackGoneError(part);
    if (!r.ok) {
      console.warn(`${part.url}: HTTP ${r.status}`);
      throw failed();
    }
    const chunks = [];
    let got = 0;
    const reader = r.body.getReader();
    for (;;) {
      const { done, value } = await reader.read().catch((err) => {
        console.warn(`${part.url}:`, err);
        throw failed();
      });
      if (done) break;
      chunks.push(value);
      got += value.length;
      onBytes(got);
    }
    const buf = new Uint8Array(got);
    let at = 0;
    for (const c of chunks) {
      buf.set(c, at);
      at += c.length;
    }
    await verify(buf.buffer, part);
    return buf.buffer;
  }

  // The part's file as stored (gzipped, or not if the host unpacked it): from IndexedDB,
  // else downloaded, checked and stored. onBytes(received) is called only on a download.
  // `fresh` skips a stored copy that turned out to be unreadable.
  function fileFor(part, onBytes = () => {}, fresh = false) {
    if (!pendingFiles.has(part.url)) {
      const p = (async () => {
        if (!fresh) {
          const rec = await idb("readonly", (s) => s.get(part.url)).catch(() => undefined);
          if (rec?.buf) return { buf: rec.buf, stored: true };
        }
        onBytes(0);
        const buf = await download(part, onBytes);
        const record = { url: part.url, iso3: part.iso3, bytes: buf.byteLength, saved: Date.now(), buf };
        await idb("readwrite", (s) => s.put(record))
          .then(askPersist)
          .catch((err) => console.warn("could not keep the download:", err));
        return { buf, stored: false };
      })();
      pendingFiles.set(part.url, p);
      p.finally(() => pendingFiles.delete(part.url)).catch(() => {});
    }
    return pendingFiles.get(part.url);
  }

  function remember(key, table) {
    tables.set(key, table);
    tableBytes += table.bytes;
    for (const [k, t] of tables) {
      if (tableBytes <= MEMORY_BUDGET || k === key) break;
      tables.delete(k);
      tableBytes -= t.bytes;
    }
  }

  function forget(url) {
    for (const [k, t] of tables)
      if (k.startsWith(`${url}|`)) {
        tables.delete(k);
        tableBytes -= t.bytes;
      }
  }

  // One resolution of one part: from memory, else unpacked from its file.
  function tableFor(part, res, onBytes = () => {}) {
    const key = `${part.url}|${res}`;
    const hit = tables.get(key);
    if (hit) {
      tables.delete(key); // most recently used goes last
      tables.set(key, hit);
      return Promise.resolve(hit);
    }
    if (!pendingTables.has(key)) {
      const p = limited(async () => {
        let file = await fileFor(part, onBytes);
        let table;
        try {
          table = extract(await gunzipIfNeeded(file.buf), res);
        } catch (err) {
          if (!file.stored) throw err;
          console.warn(`stored ${part.url} unreadable, downloading again:`, err);
          file = await fileFor(part, onBytes, true);
          table = extract(await gunzipIfNeeded(file.buf), res);
        }
        file = null; // the download and the unpacked file can go now
        remember(key, table);
        return table;
      });
      pendingTables.set(key, p);
      p.finally(() => pendingTables.delete(key)).catch(() => {});
    }
    return pendingTables.get(key);
  }

  // Which of these parts an overview should stand in for at `res`, as part url -> overview:
  // a country's whenever it holds the level and costs less to get than the parts still missing.
  // So a shape over Delhi reads India's overview only at a level the overview has, and a
  // country saved for offline use keeps reading its own parts, with nothing to download.
  async function standIns(needed, res, held) {
    const out = new Map();
    const holder = (iso3) =>
      (held.get(iso3) ?? []).find((o) => o.minRes <= res && res <= o.maxRes && !notServed.has(o.url));
    const usable = needed.filter((p) => holder(p.iso3));
    if (!usable.length) return out;
    // Only a guess at what is cheapest, so storage failing must not stop the count: fileFor
    // goes on to download what it cannot read.
    const have = new Set(
      await storedKeys().catch((err) => {
        console.warn("could not read stored data:", err);
        return [];
      }),
    );
    const owed = (p) => (have.has(p.url) || tables.has(`${p.url}|${res}`) ? 0 : p.bytes);
    for (const iso3 of new Set(usable.map((p) => p.iso3))) {
      const o = holder(iso3);
      const own = usable.filter((p) => p.iso3 === iso3);
      if (owed(o) < own.reduce((a, p) => a + owed(p), 0)) for (const p of own) out.set(p.url, o);
    }
    return out;
  }

  // The parts' tables at `res`, by part url, reporting downloads as { received, total, names },
  // and the parts that failed, with their errors. Parts an overview stands in for all get its
  // one table, so count a table once, not once per part. An overview that cannot be had falls
  // back on the parts: with no connection, some of them may be saved here. One the host says
  // is gone may just have been renamed, so that goes to withFreshCatalog like any gone pack;
  // it comes back here, in notServed, if the catalog still lists it.
  // With `use(table, part)`, each table is handed over as it comes and then let go, so a
  // count that needs more of them than MEMORY_BUDGET never holds them all; `got` says `true`.
  // `held` is the countryOverviews of the catalog `needed` came from.
  async function gather(needed, res, held, onProgress, use = null) {
    const standing = await standIns(needed, res, held);
    const read = await readTables([...new Set(needed.map((p) => standing.get(p.url) ?? p))], res, onProgress, use);
    const stoodIn = new Set(standing.values());
    for (const f of read.failed) if (stoodIn.has(f.part) && isGone(f.error)) notServed.add(f.part.url);
    let failed = read.failed.filter((f) => !stoodIn.has(f.part));
    const lost = new Set(read.failed.filter((f) => stoodIn.has(f.part)).map((f) => f.part));
    const instead = needed.filter((p) => lost.has(standing.get(p.url)));
    let parts = new Map();
    if (instead.length && !read.failed.some((f) => isGone(f.error))) {
      const again = await readTables(instead, res, onProgress, use);
      parts = again.got;
      failed = [...failed, ...again.failed];
    }
    const got = new Map();
    for (const p of needed) {
      const table = read.got.get(standing.get(p.url)?.url ?? p.url) ?? parts.get(p.url);
      if (table) got.set(p.url, table);
    }
    // A renamed pack is not "missing": the caller reads the catalog again and retries.
    const gone = [...failed, ...read.failed].find((f) => isGone(f.error));
    if (gone) throw gone.error;
    if (failed.length && !got.size) throw failed[0].error;
    return { got, failed };
  }

  async function readTables(needed, res, onProgress, use) {
    const fetching = new Map(); // url -> bytes received so far
    const report = () => {
      const going = needed.filter((p) => fetching.has(p.url));
      onProgress({
        received: [...fetching.values()].reduce((a, b) => a + b, 0),
        total: going.reduce((a, p) => a + p.bytes, 0),
        names: [...new Set(going.map((p) => p.name))],
        iso3s: [...new Set(going.map((p) => p.iso3))],
      });
    };
    const settled = await Promise.allSettled(
      needed.map((p) =>
        tableFor(p, res, (n) => {
          fetching.set(p.url, n);
          report();
        }).then((t) => (use ? (use(t, p), true) : t)),
      ),
    );
    const got = new Map();
    const failed = [];
    settled.forEach((s, i) => {
      if (s.status === "fulfilled") got.set(needed[i].url, s.value);
      else failed.push({ part: needed[i], error: s.reason });
    });
    return { got, failed };
  }

  // Drop stored parts the catalog no longer lists (a rebuilt country gets new names).
  async function pruneStored() {
    const stale = (await storedKeys()).filter((k) => !parts.has(k) && !overviews.has(k));
    if (stale.length) await idb("readwrite", (s) => stale.forEach((k) => s.delete(k)));
  }

  // `cache: "no-cache"` asks the host whether the file changed (a 304 if not), so a
  // page never reads a catalog its browser kept from an earlier deploy.
  async function getJson(url) {
    const r = await fetch(url, { cache: "no-cache" });
    if (!r.ok) throw new Error(`${url.pathname}: HTTP ${r.status}`);
    return r.json();
  }

  const dataUrl = () => document.querySelector('meta[name="tally-data"]').content;

  // The manifest and catalog, read and checked; nothing is changed until both are in.
  async function readCatalog(manifestUrl) {
    const base = new URL(manifestUrl, location.href);
    const m = await getJson(base);
    const cBase = new URL(m.catalog, base);
    const c = await getJson(cBase);
    if (c.format?.[0] !== PACK_MAJOR) throw new DataUpdatedError(...UPDATED);
    m.min_resolution = c.min_resolution;
    m.nodataUrl = new URL(m.nodata, base).href;
    return { m, cBase, c };
  }

  // Index a catalog's parts, replacing any read before. Tables already unpacked stay:
  // they are keyed by file name, and a name always means the same content.
  function install({ m, cBase, c }) {
    manifest = m;
    catalogBase = cBase;
    catalog = c;
    parts = new Map();
    overviews = new Map();
    countryOverviews = new Map();
    byRoot = new Map();
    for (const country of catalog.countries) {
      for (const p of country.parts) {
        const part = {
          ...p,
          iso3: country.iso3,
          name: country.name,
          maxRes: country.max_resolution,
          source: country.source,
        };
        parts.set(part.url, part);
        for (const root of p.footprint) {
          if (!byRoot.has(root)) byRoot.set(root, []);
          byRoot.get(root).push(part);
        }
      }
      const own = [country.overview, country.edge_overview].filter(Boolean).map((o) => ({
        ...o,
        iso3: country.iso3,
        name: country.name,
        minRes: o.min_resolution ?? catalog.min_resolution,
        maxRes: o.max_resolution,
        source: country.source,
      }));
      for (const o of own) overviews.set(o.url, o);
      if (own.length) countryOverviews.set(country.iso3, own);
    }
    for (const c of catalog.continents ?? [])
      for (const p of c.parts)
        overviews.set(p.url, { ...p, iso3: c.iso3, name: c.name, maxRes: c.max_resolution, source: c.source });
    pruneStored().catch((err) => console.warn("could not tidy stored data:", err));
  }

  function load(manifestUrl) {
    if (ready) return ready;
    ready = (async () => {
      install(await readCatalog(manifestUrl));
      return manifest;
    })();
    ready.catch(() => (ready = null)); // let a later call retry after a network blip
    return ready;
  }

  // Read the manifest and catalog again; true when they are not the ones this page has
  // (another build date, or other pack files), and then tell the page.
  async function refresh() {
    await load(dataUrl());
    const fresh = await readCatalog(dataUrl());
    const names = (c) =>
      [...c.countries, ...(c.continents ?? [])]
        .flatMap((x) => [...x.parts, x.overview, x.edge_overview].filter(Boolean).map((p) => p.url))
        .join(" ");
    const changed = fresh.m.built !== manifest.built || names(fresh.c) !== names(catalog);
    if (changed) {
      install(fresh);
      window.dispatchEvent(new CustomEvent("tally:data-updated"));
    }
    return changed;
  }

  // Run `ask`; if a pack it needs has been renamed, read the catalog again and run it
  // once more. A second miss, or a 404 with nothing new in the catalog, ends in words a
  // person can act on, never an HTTP status. A missing overview only costs its parts, whatever
  // happens to the catalog read: each one joins notServed, so these retries run out.
  async function withFreshCatalog(ask) {
    let reread = false;
    for (;;) {
      try {
        return await ask();
      } catch (err) {
        if (!isGone(err)) throw err;
        const overview = notServed.has(err.part.url);
        if (reread) {
          if (!overview) throw new DataUpdatedError();
          continue;
        }
        reread = true;
        let changed = false;
        try {
          changed = await refresh();
        } catch (_) {
          if (!overview) throw new DataUpdatedError();
        }
        // Something else on the page may have read the new catalog first: then nothing changed
        // just now, but the pack is no longer listed, and a retry asks for the new one.
        const listed = parts.has(err.part.url) || overviews.has(err.part.url);
        if (!changed && listed && !overview)
          throw new DataUpdatedError(
            `Could not download ${err.part.name} data. Reload to try again.`,
            "err.downloadReload",
            { country: err.part.iso3, name: err.part.name },
          );
      }
    }
  }

  // ---- the resolver (ingest/resolve.py) ------------------------------------------------

  // Population of one cell (hex string), or 0 when the table has no row for it.
  function lookup(t, hex) {
    const hi = parseInt(hex.slice(0, -8), 16);
    const lo = parseInt(hex.slice(-8), 16);
    let a = 0;
    let b = t.hi.length - 1;
    while (a <= b) {
      const m = (a + b) >>> 1;
      const mh = t.hi[m];
      if (mh < hi || (mh === hi && t.lo[m] < lo)) a = m + 1;
      else if (mh > hi || t.lo[m] > lo) b = m - 1;
      else return t.pop[m];
    }
    return 0;
  }

  // People of `hex` (level r) in a level-F table: its descendants there are one run of rows,
  // from the index with every digit below r at 0 to the one with them all at 7.
  const DIGITS = Array.from({ length: 10 }, (_, r) =>
    Array.from({ length: 10 }, (_, F) => {
      let m = 0n;
      for (let d = r + 1; d <= F; d++) m |= 7n << BigInt((15 - d) * 3);
      return [Number(m >> 32n), Number(m & 0xffffffffn)];
    }),
  );
  function peopleUnder(t, hex, r, F) {
    if (r === F) return lookup(t, hex);
    const [mh, ml] = DIGITS[r][F];
    const hi = ((parseInt(hex.slice(0, -8), 16) & ~0x00f00000) | (F << 20)) >>> 0;
    const lo = parseInt(hex.slice(-8), 16);
    const hi0 = (hi & ~mh) >>> 0;
    const lo0 = (lo & ~ml) >>> 0;
    let a = 0;
    let b = t.hi.length;
    while (a < b) {
      const m = (a + b) >>> 1;
      if (t.hi[m] < hi0 || (t.hi[m] === hi0 && t.lo[m] < lo0)) a = m + 1;
      else b = m;
    }
    let sum = 0;
    for (; a < t.hi.length && (t.hi[a] < hi || (t.hi[a] === hi && t.lo[a] <= lo)); a++) sum += t.pop[a];
    return sum;
  }

  // ---- a shape's cells and its edge (ingest/edges.py, F-52) -----------------------------

  // Largest center-to-child-center distance at each level, radians (radii.js), +2%.
  const STEP = [0.14338, 0.054513, 0.020622, 0.0077951, 0.0029464, 0.0011137, 0.00042091, 0.00015909, 0.000060129].map((d) => d * 1.02);
  const DEG = 180 / Math.PI;
  // Every center of a level-F descendant lies within reach(r, F) of a level-r cell's center.
  const REACH = Array.from({ length: 10 }, (_, F) => {
    const out = new Array(10).fill(0);
    for (let r = F - 1; r >= 0; r--) out[r] = out[r + 1] + STEP[r];
    return out;
  });

  // Longitudes between the corners added to a longer side.
  const LONG_SIDE = 120;
  // A side of over 180 degrees is read as crossing the 180th meridian, as files write a shape
  // across it (+179 to -179). One drawn that long means what it looks like, so it gets corners
  // along it as it is drawn (app.js roundShape).
  function shortSides(ring) {
    const out = [ring[0]];
    for (let i = 1; i < ring.length; i++) {
      const [a, b] = [ring[i - 1], ring[i]];
      const n = Math.abs(b[0] - a[0]) > 180 ? Math.ceil(Math.abs(b[0] - a[0]) / LONG_SIDE) : 1;
      for (let k = 1; k < n; k++) out.push([a[0] + ((b[0] - a[0]) * k) / n, a[1] + ((b[1] - a[1]) * k) / n]);
      out.push(b);
    }
    return out;
  }

  // A file's box right round the world (-180 to 180) would fold to no width at all that way,
  // so it can only mean the whole way round.
  function openRing(ring) {
    const x0 = ring[0][0];
    const flat = ring.every(([x]) => Math.abs(((((x - x0 + 180) % 360) + 360) % 360) - 180) < 1e-6);
    return flat && ring.some(([x]) => Math.abs(x - x0) >= 180) ? shortSides(ring) : ring;
  }

  // The shape as flat arrays: one entry per side, the ring it is of, and each ring's part and role.
  function compile(geometry) {
    const polys = geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
    let n = 0;
    for (const p of polys) for (const r of p) n += r.length;
    const s = { x1: new Float64Array(n), y1: new Float64Array(n), x2: new Float64Array(n), y2: new Float64Array(n),
      ring: new Int32Array(n), n: 0, rings: [] };
    polys.forEach((rings, part) =>
      rings.forEach((ring, k) => {
        const id = s.rings.length;
        const m = { part, hole: k > 0, from: s.n, to: 0, w: Infinity, e: -Infinity, s: Infinity, n: -Infinity };
        s.rings.push(m);
        // Continuous longitudes: a step of more than 180 is the 180th meridian crossed.
        let x = ring[0][0];
        let y = ring[0][1];
        const add = (p) => {
          let nx = p[0];
          while (nx - x > 180) nx -= 360;
          while (nx - x < -180) nx += 360;
          if (nx !== x || p[1] !== y) {
            const i = s.n++;
            s.x1[i] = x; s.y1[i] = y; s.x2[i] = nx; s.y2[i] = p[1]; s.ring[i] = id;
          }
          x = nx; y = p[1];
          m.w = Math.min(m.w, x); m.e = Math.max(m.e, x); m.s = Math.min(m.s, y); m.n = Math.max(m.n, y);
        };
        for (const p of ring) add(p);
        add(ring[0]);
        m.to = s.n;
        if (m.e - m.w > 360 + 1e-6)
          throw said(new Error("This shape goes more than once round the world. Try a smaller one."), "err.roundWorld");
      }),
    );
    return s;
  }

  // Rings (ids) that hold the point, by ray casting over every side: only for the level-0 cells.
  function ringsAround(s, x, y) {
    const out = [];
    s.rings.forEach((m, id) => {
      if (y < m.s || y > m.n) return;
      for (const k of [-720, -360, 0, 360, 720]) {
        const px = x + k;
        if (px < m.w || px > m.e) continue;
        let odd = false;
        for (let i = m.from; i < m.to; i++)
          if (s.y1[i] > y !== s.y2[i] > y && px < s.x1[i] + ((y - s.y1[i]) / (s.y2[i] - s.y1[i])) * (s.x2[i] - s.x1[i])) odd = !odd;
        if (odd) { out.push(id); return; }
      }
    });
    return out;
  }

  // Inside the shape: in some part's outer ring and in none of its holes.
  function isIn(s, ids) {
    for (const a of ids)
      if (!s.rings[a].hole && !ids.some((b) => s.rings[b].hole && s.rings[b].part === s.rings[a].part)) return true;
    return false;
  }

  // Half the box round a cap of `reach` radians at latitude `lat`, in degrees of longitude.
  function halfWidth(lat, reach) {
    const q = Math.sin(reach) / Math.cos(lat / DEG);
    return Math.abs(lat) + reach * DEG >= 90 || q >= 1 ? 180 : Math.asin(q) * DEG;
  }

  // The sides that meet the box (cx ± hx, cy ± hy), out of `list`.
  function sidesNear(s, list, count, cx, cy, hx, hy) {
    if (hx >= 60) return list; // near a pole, or a huge cell: keep them all
    const out = new Int32Array(count);
    const { x1, y1, x2, y2 } = s;
    let n = 0;
    for (let j = 0; j < count; j++) {
      const i = list[j];
      const ay = y1[i] - cy, by = y2[i] - cy;
      if ((ay > hy && by > hy) || (ay < -hy && by < -hy)) continue;
      const mid = (x1[i] + x2[i]) / 2 - cx;
      const k = mid > 180 || mid < -180 ? Math.round(mid / 360) * 360 : 0;
      const ax = x1[i] - cx - k, bx = x2[i] - cx - k;
      if ((ax > hx && bx > hx) || (ax < -hx && bx < -hx)) continue;
      const dx = bx - ax, dy = by - ay;
      if (Math.abs(ax * dy - ay * dx) > Math.abs(dy) * hx + Math.abs(dx) * hy) continue;
      out[n++] = i;
    }
    return out.slice(0, n);
  }

  // The rings round (x, y), from the rings round (px, py): each side crossed on the way flips its ring.
  function flip(s, ids, list, px, py, x, y, wide) {
    const dx = x - px, dy = y - py;
    const top = Math.max(y, py), low = Math.min(y, py);
    const { x1, y1, x2, y2 } = s;
    let flips = null;
    for (let j = 0; j < list.length; j++) {
      const i = list[j];
      if ((y1[i] > top && y2[i] > top) || (y1[i] < low && y2[i] < low)) continue; // most sides, cheaply
      const mid = (s.x1[i] + s.x2[i]) / 2 - px;
      const base = mid > 180 || mid < -180 ? Math.round(mid / 360) * 360 : 0;
      for (let t = wide ? -1 : 0; t <= (wide ? 1 : 0); t++) {
        const ax = s.x1[i] - px - base + t * 360, ay = s.y1[i] - py;
        const bx = s.x2[i] - px - base + t * 360, by = s.y2[i] - py;
        if (dx * ay - dy * ax >= 0 === dx * by - dy * bx >= 0) continue; // both ends on one side of the path
        const ex = bx - ax, ey = by - ay;
        if (ey * ax - ex * ay >= 0 === ex * (dy - ay) - ey * (dx - ax) >= 0) continue; // the path stops short of it
        (flips ??= new Map()).set(s.ring[i], !flips.get(s.ring[i]));
      }
    }
    if (!flips) return ids;
    const out = ids.filter((id) => !flips.get(id));
    for (const [id, odd] of flips) if (odd && !ids.includes(id)) out.push(id);
    return out;
  }

  // Walk the cells down from level 0 to F, the same walk as ingest/edges.py. full(hex, res): every
  // level-F center under this cell is inside, and it is as coarse as it can be. edge(hex, res, go)
  // is asked before a cell the edge may cross is split: returning false leaves it for later, when
  // go() splits it.
  function walk(s, F, full, edge = () => true) {
    const down = (hex, res, x, y, ids, list, hx) => {
      if (res === F || !list.length) {
        if (isIn(s, ids)) full(hex, res);
        return;
      }
      const go = () => {
        for (const kid of h3.cellToChildren(hex, res + 1)) {
          let [ky, kx] = h3.cellToLatLng(kid);
          if (kx - x > 180) kx -= 360;
          else if (kx - x < -180) kx += 360;
          const inner = flip(s, ids, list, x, y, kx, ky, hx >= 60);
          const reach = REACH[F][res + 1];
          const w = halfWidth(ky, reach);
          const near = res + 1 === F ? list : sidesNear(s, list, list.length, kx, ky, w, reach * DEG * 1.0001);
          down(kid, res + 1, kx, ky, inner, near, w);
        }
      };
      if (edge(hex, res, go)) go();
    };
    const all = new Int32Array(s.n).map((_, i) => i);
    for (const hex of h3.getRes0Cells()) {
      const [y, x] = h3.cellToLatLng(hex);
      const reach = REACH[F][0];
      const w = halfWidth(y, reach);
      down(hex, 0, x, y, ringsAround(s, x, y), sidesNear(s, all, s.n, x, y, w, reach * DEG * 1.0001), w);
    }
  }

  // A ring that goes round a pole has no inside on a flat map; H3 fills some of those.
  function goesRoundAPole(geometry) {
    const polys = geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
    return polys.some((rings) =>
      rings.some((ring) => {
        let turned = 0;
        ring.forEach((p, i) => {
          const step = ring[(i + 1) % ring.length][0] - p[0];
          // A side of exactly 180 keeps its sign, or a box 180 wide would add up to a turn.
          turned += Math.abs(step) <= 180 ? step : ((((step + 540) % 360) + 360) % 360) - 180;
        });
        return Math.abs(turned) > 180;
      }),
    );
  }

  // The cells whose centers fall inside, each once: what h3.geo_to_cells gives, several times
  // faster for an outline with many corners.
  function cover(geometry, res) {
    if (goesRoundAPole(geometry)) return polarCover(geometry, res);
    const out = [];
    walk(compile(geometry), res, (hex, r) => {
      if (r === res) out.push(hex);
      else for (const k of h3.cellToChildren(hex, res)) out.push(k);
    });
    return out;
  }

  // The level-`shown` cells wholly inside, and those the edge may cross, each with a split() that
  // gives the cells under it, as coarse as can be, that are wholly inside: [[hex, res], ...].
  function splitEdge(geometry, shown, finest) {
    const whole = [];
    const edges = [];
    let under = null;
    walk(
      compile(geometry),
      finest,
      (hex, r) => {
        if (r > shown) under.push([hex, r]);
        else if (r === shown) whole.push(hex);
        else for (const k of h3.cellToChildren(hex, shown)) whole.push(k);
      },
      (hex, r, go) => {
        if (r !== shown) return true;
        edges.push({
          hex,
          split() {
            under = [];
            go();
            return under;
          },
        });
        return false;
      },
    );
    return { whole, edges };
  }

  // H3's own fill, unioned over a MultiPolygon.
  function polarCover(geometry, res) {
    try {
      if (geometry.type === "Polygon") return h3.polygonToCells(geometry.coordinates, res, true);
      const all = new Set();
      for (const rings of geometry.coordinates)
        for (const c of h3.polygonToCells(rings, res, true)) all.add(c);
      return [...all];
    } catch (err) {
      // H3's "the operation failed" (code 1), on some rings round or near a pole. Those it does
      // fill it fills correctly: circles round the North Pole matched every cell's distance.
      if (err?.code !== 1) throw err;
      throw said(
        new Error("Tally can't count this shape because it reaches too close to the North or South Pole. Try a smaller one."),
        "err.nearPole",
      );
    }
  }

  // polygonToCells leaves out whatever lies past 180 with no error, and a circle or a shape
  // drawn across the 180th meridian runs past it (F-39: a 50 km circle on Taveuni lost 39%
  // of its people). Wrapped, the ring jumps from +179 to -179, which H3 reads as crossing.
  const wrapLongitudes = (coords) =>
    typeof coords[0] === "number"
      ? [Math.abs(coords[0]) > 180 ? ((((coords[0] + 180) % 360) + 360) % 360) - 180 : coords[0], ...coords.slice(1)]
      : coords.map(wrapLongitudes);

  function unwrap(g) {
    if (g.type === "Feature") return unwrap(g.geometry);
    if (g.type === "FeatureCollection") {
      if (g.features?.length !== 1) throw new Error("FeatureCollection must contain exactly one feature");
      return unwrap(g.features[0].geometry);
    }
    if (g.type !== "Polygon" && g.type !== "MultiPolygon")
      throw new Error(`geometry must be a Polygon or MultiPolygon, got ${g.type}`);
    const open = (rings) => wrapLongitudes(rings.map(openRing));
    return { type: g.type, coordinates: g.type === "Polygon" ? open(g.coordinates) : g.coordinates.map(open) };
  }

  function polygonAreaKm2(geometry) {
    for (let res = manifest.min_resolution; res < 10; res++) {
      const cells = cover(geometry, res);
      if (cells.length >= 20 || res === 9)
        return cells.reduce((s, c) => s + h3.cellArea(c, "km2"), 0);
    }
    return 0;
  }

  function chooseResolution(area, baseRes, maxCells) {
    for (let res = baseRes; res >= manifest.min_resolution; res--)
      if (area / h3.getHexagonAreaAvg(res, "km2") <= maxCells) return res;
    return manifest.min_resolution;
  }

  function autoResolution(geometry, baseRes, area) {
    let res = chooseResolution(area, baseRes, AUTO_TARGET_CELLS);
    while (res > manifest.min_resolution && cover(geometry, res).length > AUTO_TARGET_CELLS) res--;
    return res;
  }

  function tooMany(needs, resolution) {
    const coarsest = resolution <= manifest.min_resolution;
    const hint = coarsest ? "Try a smaller area." : "Try less detail, or a smaller area.";
    return said(
      new Error(
        `That area needs ${needs.toLocaleString("en-US")} cells at H3 resolution ` +
          `${resolution}, over the ${MAX_CELLS_LIMIT.toLocaleString("en-US")} cell limit. ${hint}`,
      ),
      coarsest ? "err.tooManyMin" : "err.tooMany",
      { cells: needs, res: resolution, limit: MAX_CELLS_LIMIT },
    );
  }

  // The cells at `resolution` for this polygon, or the cell under its first vertex when the
  // polygon is smaller than one cell (ingest/resolve.py does the same).
  function cellsFor(geometry, resolution) {
    const cells = cover(geometry, resolution);
    if (cells.length > MAX_CELLS_LIMIT) throw tooMany(cells.length, resolution);
    if (cells.length) return cells;
    const ring = geometry.type === "Polygon" ? geometry.coordinates[0] : geometry.coordinates[0][0];
    const [lng, lat] = ring[0];
    return [h3.latLngToCell(lat, lng, resolution)];
  }

  const rootOf = (hex) => h3.cellToParent(hex, catalog.min_resolution);

  function partsFor(cells, roots) {
    const out = new Set();
    for (const hex of cells) for (const p of roots.get(rootOf(hex)) ?? []) out.add(p);
    return [...out];
  }

  // Lets the page draw and answer clicks, then goes on. A message, not a timer: a tab in the
  // background gets its timers once a second.
  const breathe = () =>
    new Promise((resolve) => {
      const { port1, port2 } = new MessageChannel();
      port1.onmessage = () => {
        port1.close();
        resolve();
      };
      port2.postMessage(null);
    });

  // onProgress({ received, total, names }) reports downloads while they run.
  function query(geojson, detail = 0, onProgress = () => {}) {
    return withFreshCatalog(() => queryOnce(geojson, detail, onProgress));
  }

  async function queryOnce(geojson, detail, onProgress) {
    const t0 = performance.now();
    await load(dataUrl());
    const [roots, held] = [byRoot, countryOverviews]; // this catalog's, to the end
    const geometry = unwrap(geojson);
    if (!(detail >= 0 && detail <= MAX_DETAIL)) throw new Error(`detail must be between 0 and ${MAX_DETAIL}`);
    const area = polygonAreaKm2(geometry);

    // The ceiling is the finest data any pack holds, lowered to the coarsest of the
    // countries this polygon touches: summing res 9 where one side only has res 8 would
    // quietly drop that side.
    let baseRes = Math.max(...[...parts.values()].map((p) => p.maxRes));
    let normal = autoResolution(geometry, baseRes, area);
    let resolution = Math.min(normal + detail, baseRes);
    let cells = cellsFor(geometry, resolution);
    let needed = partsFor(cells, roots);
    const ceiling = needed.length ? Math.min(...needed.map((p) => p.maxRes)) : baseRes;
    if (ceiling < baseRes) {
      baseRes = ceiling;
      normal = autoResolution(geometry, baseRes, area);
      resolution = Math.min(normal + detail, baseRes);
      cells = cellsFor(geometry, resolution);
    }

    // Hexagons wholly inside count in full. One the edge crosses counts only the people inside,
    // read at a finer level (F-52): the same level for Normal and Fine, so both give one total.
    const edgeLevel = () => Math.min(baseRes, normal >= EDGE_FULL_FROM ? 9 : EDGE_COARSE);
    const polar = goesRoundAPole(geometry);
    const splitAt = (res) =>
      edgeLevel() > res && !polar ? splitEdge(geometry, res, edgeLevel()) : { whole: [], edges: [] };
    const drawn = (s) => s.whole.length + s.edges.length;
    // The edge of a long thin shape crosses many times the hexagons whose centers are inside.
    // Normal picks its own level, so it may go coarser for that; Fine stays one finer, or refuses.
    let s = splitAt(resolution);
    if (drawn(s) > MAX_CELLS_LIMIT) {
      while (normal > manifest.min_resolution && drawn(splitAt(normal)) > MAX_CELLS_LIMIT) normal--;
      if (Math.min(normal + detail, baseRes) !== resolution) {
        resolution = Math.min(normal + detail, baseRes);
        cells = cellsFor(geometry, resolution);
        s = splitAt(resolution);
      }
      if (drawn(s) > MAX_CELLS_LIMIT) throw tooMany(drawn(s), resolution);
    }
    const finest = edgeLevel();
    const whole = drawn(s) ? s.whole : cells;
    let edges = s.edges;
    needed = partsFor([...whole, ...edges.map((e) => e.hex)], roots);
    const { got, failed } = await gather(needed, resolution, held, onProgress);
    const peopleIn = (hex) => {
      let p = 0;
      for (const part of roots.get(rootOf(hex)) ?? []) {
        const t = got.get(part.url);
        if (t) p += lookup(t, hex);
      }
      return p;
    };

    const out = [];
    for (const hex of whole) {
      const p = peopleIn(hex);
      if (p > 0) out.push({ h3: hex, population: p });
    }
    // Only an edge hexagon with people in it needs its finer levels, which may be a download.
    edges = edges.filter((e) => peopleIn(e.hex) > 0);
    if (edges.length) {
      const byEdgeRoot = new Map();
      let since = performance.now();
      for (const e of edges) {
        if (performance.now() - since > 40) {
          await breathe();
          since = performance.now();
        }
        e.under = e.split();
        e.people = 0;
        const root = rootOf(e.hex);
        if (!byEdgeRoot.has(root)) byEdgeRoot.set(root, []);
        byEdgeRoot.get(root).push(e);
      }
      const crossed = edges.filter((e) => e.under.length).map((e) => e.hex);
      const more = await gather(partsFor(crossed, roots), finest, held, onProgress, (t, part) => {
        // An overview has no footprint: it may hold any of them.
        for (const root of part.footprint ?? byEdgeRoot.keys())
          for (const e of byEdgeRoot.get(root) ?? [])
            for (const [hex, r] of e.under) e.people += peopleUnder(t, hex, r, finest);
      });
      // `cut`: some of the hexagon is outside the shape, so this is not everyone in it.
      const size = (r) => 7 ** (finest - r);
      for (const e of edges)
        if (e.people > 0) {
          const cut = e.under.reduce((a, [, r]) => a + size(r), 0) < size(resolution);
          out.push({ h3: e.hex, population: e.people, ...(cut ? { cut } : {}) });
        }
      failed.push(...more.failed);
    }
    out.sort((a, b) => (a.h3 < b.h3 ? -1 : 1));
    const total = out.reduce((a, c) => a + c.population, 0);
    return {
      total,
      // A pack may name two sources ("meta_hrsl, worldpop_100m"): list each one once.
      source: [...new Set(needed.flatMap((p) => String(p.source).split(", ")))].join(", ") || "none",
      resolution,
      base_resolution: baseRes,
      cell_count: cells.length,
      populated_cells: out.length,
      approx_area_km2: Math.round(area * 100) / 100,
      cells: out,
      elapsed_ms: Math.round((performance.now() - t0) * 10) / 10,
      // Static-only: countries left out because their data could not be fetched, and
      // whether the polygon touches any country this demo has at all.
      missing: [...new Set(failed.map((f) => f.part.name))],
      missing_iso3: [...new Set(failed.map((f) => f.part.iso3))],
      covered: needed.length > 0,
    };
  }

  // ---- saving whole countries for offline use (the ? panel) --------------------------

  async function countries() {
    await ready;
    const have = new Set(await storedKeys());
    return catalog.countries.map((c) => {
      const saved = c.parts.filter((p) => have.has(p.url));
      return {
        iso3: c.iso3,
        name: c.name,
        continent: c.continent ?? null, // older catalogs lack it
        bytes: c.bytes,
        parts: c.parts.length,
        savedParts: saved.length,
        savedBytes: saved.reduce((a, p) => a + p.bytes, 0),
        // Kept when it was read, not asked for, and not one of the parts above.
        overviewBytes: (countryOverviews.get(c.iso3) ?? [])
          .filter((o) => have.has(o.url))
          .reduce((a, o) => a + o.bytes, 0),
      };
    });
  }

  // The continents whose overview this browser holds: { key, iso3, bytes }.
  async function savedContinents() {
    await ready;
    const have = new Set(await storedKeys());
    return (catalog.continents ?? [])
      .map((c) => ({
        key: c.key,
        iso3: c.iso3,
        bytes: c.parts.filter((p) => have.has(p.url)).reduce((a, p) => a + p.bytes, 0),
      }))
      .filter((c) => c.bytes);
  }

  // Saving only stores the files (checked against their hashes); nothing is unpacked
  // into memory until a query reads it.
  function saveCountry(iso3, onProgress = () => {}) {
    return withFreshCatalog(() => saveOnce(iso3, onProgress));
  }

  async function saveOnce(iso3, onProgress) {
    await ready;
    const have = new Set(await storedKeys());
    const todo = [...parts.values()].filter((p) => p.iso3 === iso3 && !have.has(p.url));
    const total = todo.reduce((a, p) => a + p.bytes, 0);
    const got = new Map();
    await Promise.all(
      todo.map((p) =>
        limited(() =>
          fileFor(p, (n) => {
            got.set(p.url, n);
            onProgress({ received: [...got.values()].reduce((a, b) => a + b, 0), total });
          }),
        ),
      ),
    );
  }

  async function removeCountry(iso3) {
    await ready;
    // Its parts and its overview; a continent ("continent:Africa") has only an overview.
    const urls = [...parts.values(), ...overviews.values()].filter((p) => p.iso3 === iso3).map((p) => p.url);
    urls.forEach(forget);
    await idb("readwrite", (s) => urls.forEach((u) => s.delete(u)));
  }

  // ---- a whole country (the country picker) --------------------------------------------

  // The level to show a whole country at: the finest whose populated cells fit the same
  // budget a drawn polygon's Normal answer gets (ingest/resolve.py AUTO_TARGET_CELLS), so a
  // sparse country gets finer hexagons than its outline's area alone would allow. Detail
  // steps finer from there, never past the data or MAX_CELLS_LIMIT.
  // scripts/browser_countries.py works this out the same way in Python; keep them in step.
  function countryResolution(c, detail) {
    const counts = c.cells_by_resolution;
    const levels = Object.keys(counts).map(Number).sort((a, b) => a - b);
    let res = levels[0];
    for (const r of levels) if (counts[r] <= AUTO_TARGET_CELLS) res = r;
    res = Math.min(res + detail, c.max_resolution);
    while (res > levels[0] && counts[res] > MAX_CELLS_LIMIT) res--;
    return res;
  }

  const toHex = (hi, lo) => hi.toString(16) + lo.toString(16).padStart(8, "0");

  // Every populated cell of one country at one level, from its own packs: no outline and
  // no polyfill, so the total is the country's exactly (every level of a pack sums to it)
  // and a cell on the border carries only this country's people. Same answer shape as
  // query(), plus `country`.
  function country(iso3, detail = 0, onProgress = () => {}) {
    return withFreshCatalog(() => countryOnce(iso3, detail, onProgress));
  }

  async function countryOnce(iso3, detail, onProgress) {
    const t0 = performance.now();
    await load(dataUrl());
    // A continent answers to its code ("continent:Africa") just as a country does.
    const c = [...catalog.countries, ...(catalog.continents ?? [])].find((x) => x.iso3 === iso3);
    if (!c) throw new Error(`No data for ${iso3}`);
    if (!c.cells_by_resolution || !c.area_km2)
      throw said(new Error("This data is older than the country picker. Reload to update."), "err.oldData");
    if (!(detail >= 0 && detail <= MAX_DETAIL)) throw new Error(`detail must be between 0 and ${MAX_DETAIL}`);
    const resolution = countryResolution(c, detail);
    const needed = c.parts.map((p) => parts.get(p.url) ?? overviews.get(p.url));
    const { got, failed } = await gather(needed, resolution, countryOverviews, onProgress);
    const out = [];
    let total = 0;
    for (const t of new Set(got.values()))
      for (let i = 0; i < t.pop.length; i++) {
        out.push({ h3: toHex(t.hi[i], t.lo[i]), population: t.pop[i] });
        total += t.pop[i];
      }
    return {
      // The catalog's figure when every part came: the cells are float32, so their sum
      // can be a person off it (USA: 308,276,903 for 308,276,904).
      total: failed.length ? total : c.total,
      cells_total: total,
      source: c.source,
      resolution,
      base_resolution: c.max_resolution,
      cell_count: out.length,
      populated_cells: out.length,
      approx_area_km2: c.area_km2,
      cells: out,
      elapsed_ms: Math.round((performance.now() - t0) * 10) / 10,
      missing: failed.length ? [c.name] : [],
      missing_iso3: failed.length ? [c.iso3] : [],
      covered: true,
      country: {
        iso3: c.iso3,
        name: c.name,
        area_km2: c.area_km2,
        total: c.total,
        data_version: c.data_version,
      },
      // The continent's name, and how many countries its total adds up.
      ...(c.key ? { continent: c.key, continent_countries: c.countries.length } : {}),
    };
  }

  // The continents the catalog has an overview for.
  async function continents() {
    await ready;
    return (catalog.continents ?? []).map((c) => c.key);
  }

  // What the memory cap is holding, for scripts/browser_countries.py and for debugging.
  const memory = () => ({ tables: tables.size, bytes: tableBytes, budget: MEMORY_BUDGET });

  // Whether the data changed since this page read it (app.js asks when the tab comes
  // back); fires "tally:data-updated" when it has. Quietly false offline.
  const checkForUpdate = () => refresh().catch(() => false);

  return { load, query, country, countries, continents, savedContinents, saveCountry, removeCountry, memory, checkForUpdate, shortSides, openRing };
})();
