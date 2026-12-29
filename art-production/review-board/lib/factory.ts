/** The asset factory (art-production/pipeline), a local service that runs ComfyUI and Blender jobs. */
export const FACTORY_URL = process.env.FACTORY_URL ?? "http://127.0.0.1:3031";

const ID = "[A-Z0-9]+(?:-[A-Z0-9]+)+";

/** What the browser may ask of the factory. Everything else is refused here. */
const ROUTES: [method: string, path: RegExp][] = [
  ["GET", /^(health|diagnostics|stages|assets|events|animations)$/],
  ["POST", /^animations\/(session|search|fetch|import)$/],
  ["POST", /^assets$/],
  ["GET", new RegExp(`^assets/${ID}(/references|/cleanup)?$`)],
  ["POST", new RegExp(`^assets/${ID}(/jobs|/publish|/cleanup|/recipe)?$`)],
  ["GET", /^jobs\/\d+(\/log)?$/],
  ["POST", /^jobs\/\d+\/(cancel|retry)$/],
];

export function factoryRoute(method: string, path: string): string | null {
  return ROUTES.some(([m, re]) => m === method && re.test(path)) ? `${FACTORY_URL}/v1/${path}` : null;
}

/** Tell the factory that an item has a new verdict. It reads the verdict back from this board, and also asks by
 *  itself every minute, so a factory that is not running misses nothing. */
export function tellFactory(item: string) {
  fetch(`${FACTORY_URL}/v1/verdicts`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ item }),
    signal: AbortSignal.timeout(5000),
  }).catch(() => {});
}
