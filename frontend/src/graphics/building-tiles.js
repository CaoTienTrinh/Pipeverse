// Read only the visible z14 vector tiles from Overture's versioned PMTiles v3 archive.
// Format: https://github.com/protomaps/PMTiles/blob/main/spec/v3/spec.md
window.VashaBuildings = (() => {
  const archive = 'https://overturemaps-extras-us-west-2.s3.amazonaws.com/tiles/2026-11-18.0/buildings.pmtiles';
  const directories = new Map();
  let installed = false;

  async function range(start, size, signal) {
    const response = await fetch(archive, {
      headers: { Range: 'bytes=' + start + '-' + (start + size - 1) }, signal
    });
    if (response.status !== 206 || !response.headers.get('Content-Range')?.startsWith('bytes ' + start + '-')) {
      await response.body?.cancel();
      throw Error('Building tile range unavailable');
    }
    const bytes = await response.arrayBuffer();
    if (bytes.byteLength !== size) throw Error('Incomplete building tile');
    return bytes;
  }

  const inflate = bytes => new Response(new Blob([bytes]).stream()
    .pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();

  // PMTiles stores the zoom levels consecutively, then uses Hilbert order within a level.
  function tileId(x, y) {
    const side = 2 ** 14;
    let id = (side * side - 1) / 3;
    for (let bit = side / 2; bit >= 1; bit /= 2) {
      const right = (x & bit) !== 0, top = (y & bit) !== 0;
      id += bit * bit * (right ? (top ? 2 : 3) : Number(top));
      if (!top) {
        if (right) { x = bit - 1 - x; y = bit - 1 - y; }
        [x, y] = [y, x];
      }
    }
    return id;
  }

  async function directory(bytes) {
    const data = new Uint8Array(await inflate(bytes));
    let cursor = 0;
    function read() {
      let value = 0;
      for (let scale = 1; scale <= Number.MAX_SAFE_INTEGER && cursor < data.length; scale *= 128) {
        const byte = data[cursor++];
        value += (byte & 127) * scale;
        if (byte < 128) return value;
      }
      throw Error('Invalid building directory');
    }
    const count = read();
    if (count > data.length / 4) throw Error('Invalid building entry count');
    let id = 0, end = 0;
    const entries = Array.from({length:count}, () => ({ id: id += read() }));
    for (const entry of entries) entry.run = read();
    for (const entry of entries) entry.size = read();
    for (const entry of entries) {
      const offset = read();
      entry.offset = offset ? offset - 1 : end;
      end = entry.offset + entry.size;
    }
    return entries;
  }

  // Share in-flight index reads between tiles. Only small directories stay in memory.
  function cached(offset, load) {
    if (directories.has(offset)) return directories.get(offset);
    if (directories.size >= 9) directories.delete(directories.keys().next().value);
    const pending = load().catch(error => { directories.delete(offset); throw error; });
    directories.set(offset, pending);
    return pending;
  }

  async function index() {
    const bytes = await range(0, 16384);
    const header = new DataView(bytes);
    const field = i => Number(header.getBigUint64(i, true));
    if (header.getUint8(7) !== 3 || header.getUint8(97) !== 2 || header.getUint8(98) !== 2 ||
        header.getUint8(99) !== 1 || header.getUint8(101) !== 14) throw Error('Unexpected building archive');
    return {
      root: await directory(bytes.slice(field(8), field(8) + field(16))),
      leaves: field(40), tiles: field(56)
    };
  }

  async function loadTile(request, controller) {
    const [x, y] = request.url.split('/').slice(-2).map(Number);
    const id = tileId(x, y);
    const { signal } = controller;
    const { root, leaves, tiles } = await cached(0, index);
    let entries = root;
    for (let depth = 0; depth < 4; depth++) {
      signal.throwIfAborted();
      const match = entries.findLast(entry => entry.id <= id);
      if (!match || (match.run && id >= match.id + match.run)) return { data:new ArrayBuffer(0) };
      if (match.run) {
        const bytes = await range(tiles + match.offset, match.size, signal);
        return { data:await inflate(bytes) };
      }
      const offset = leaves + match.offset;
      entries = await cached(offset, async () => directory(await range(offset, match.size)));
    }
    throw Error('Invalid building index depth');
  }

  function install(library) {
    if (!window.DecompressionStream || !Array.prototype.findLast || !AbortSignal.prototype.throwIfAborted) return false;
    if (!installed) library.addProtocol('vashabuildings', loadTile);
    installed = true;
    return true;
  }
  return { install };
})();
