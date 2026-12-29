const item = {
  type: "object",
  properties: {
    id: { type: "string", description: "<ASSET-ID>|<slot>|<repo-relative path>" },
    asset_id: { type: "string" }, asset_name: { type: "string" }, category: { type: "string" },
    slot: { type: "string", description: "Brief slot, e.g. CON-02, MOD-02, TEX-01, AUDIO" },
    kind: { enum: ["image", "model", "audio", "video"] }, title: { type: "string" },
    path: { type: "string", description: "Repo-relative file path" },
    status: { enum: ["to_review", "changes_requested", "approved", "rejected"] },
    refs: { type: "array", items: { type: "object", properties: { label: { type: "string" }, path: { type: "string" } } } },
    meta: { type: "object" }, pipeline_status: { type: "string" }, pipeline_notes: { type: "string" },
    last_comment: { type: ["string", "null"] },
  },
};

const json = (schema: object) => ({ content: { "application/json": { schema } } });
const assetId = { name: "asset", in: "path", required: true, schema: { type: "string", example: "O-CLN-UNIT-02" } };
const jobId = { name: "job", in: "path", required: true, schema: { type: "integer" } };
const answers = { 200: { description: "Done" }, 400: { description: "Bad request" }, 404: { description: "Unknown asset or job" }, 409: { description: "The verdicts do not allow this step" }, 503: { description: "The factory service is not running" } };

/** Passed on to the asset factory (art-production/pipeline). Verdicts are not given there but on the items above. */
const factory = {
  "/api/factory/assets": {
    get: { summary: "Assets in production, and folders that can be added", responses: answers },
    post: { summary: "Put an asset into production", requestBody: json({ type: "object", required: ["id", "category"], properties: { id: { type: "string" }, category: { enum: ["characters", "vehicles", "buildings"] }, run_ahead: { type: "boolean" }, auto_advance: { type: "boolean" }, profile: { type: "object" } } }), responses: answers },
  },
  "/api/factory/assets/{asset}": {
    get: { summary: "One asset with its versions, jobs and reports", parameters: [assetId], responses: answers },
    post: { summary: "Change its settings", parameters: [assetId], requestBody: json({ type: "object", properties: { run_ahead: { type: "boolean" }, auto_advance: { type: "boolean" }, profile: { type: "object" } } }), responses: answers },
  },
  "/api/factory/assets/{asset}/references": { get: { summary: "Reference images to choose from", parameters: [assetId], responses: answers } },
  "/api/factory/assets/{asset}/jobs": {
    post: {
      summary: "Queue a stage. `variants` makes one candidate each; `until` runs ahead provisionally", parameters: [assetId],
      requestBody: json({ type: "object", required: ["stage"], properties: { stage: { type: "string" }, parents: { type: "object", description: "stage: version id; the newest usable versions when left out" }, params: { type: "object" }, variants: { type: "array", maxItems: 6, items: { type: "object" } }, until: { type: "string" } } }),
      responses: answers,
    },
  },
  "/api/factory/assets/{asset}/publish": { post: { summary: "Copy the approved final export into the game", parameters: [assetId], requestBody: json({ type: "object", properties: { replace: { type: "boolean" } } }), responses: answers } },
  "/api/factory/assets/{asset}/recipe": { post: { summary: "Keep the seed and settings of a version for this asset or its whole category, or forget them", parameters: [assetId], requestBody: json({ type: "object", properties: { version: { type: "string" }, scope: { enum: ["asset", "category"] }, forget: { type: "string", description: "Stage whose settings are forgotten" } } }), responses: answers } },
  "/api/factory/assets/{asset}/cleanup": {
    get: { summary: "Refused and stale versions that may be deleted", parameters: [assetId], responses: answers },
    post: { summary: "Delete some of them", parameters: [assetId], requestBody: json({ type: "object", required: ["versions"], properties: { versions: { type: "array", items: { type: "string" } } } }), responses: answers },
  },
  "/api/factory/animations": { get: { summary: "The clip library: clips, movements, providers, and files waiting in the incoming folder", responses: answers } },
  "/api/factory/animations/import": { post: { summary: "Take a file from the incoming folder into the library", requestBody: json({ type: "object", required: ["file"], properties: { file: { type: "string" }, title: { type: "string" } } }), responses: answers } },
  "/api/factory/animations/search": { post: { summary: "Search on Mixamo. Off unless COHORS_FACTORY_MIXAMO is set", requestBody: json({ type: "object", required: ["query"], properties: { query: { type: "string" } } }), responses: answers } },
  "/api/factory/animations/fetch": { post: { summary: "Download a found clip into the library", requestBody: json({ type: "object", required: ["id"], properties: { id: { type: "string" }, title: { type: "string" }, query: { type: "string" }, settings: { type: "object", properties: { overdrive: { type: "number" } } } } }), responses: answers } },
  "/api/factory/animations/session": { post: { summary: "Test whether the browser is signed in", responses: answers } },
  "/api/factory/jobs/{job}": { get: { summary: "State and progress of a job", parameters: [jobId], responses: answers } },
  "/api/factory/jobs/{job}/log": { get: { summary: "Its log", parameters: [jobId], responses: answers } },
  "/api/factory/jobs/{job}/cancel": { post: { summary: "Cancel it", parameters: [jobId], responses: answers } },
  "/api/factory/jobs/{job}/retry": { post: { summary: "Run a failed or cancelled job again", parameters: [jobId], responses: answers } },
  "/api/factory/stages": { get: { summary: "The stages and their settings", responses: answers } },
  "/api/factory/diagnostics": { get: { summary: "GPU, memory, disk and ComfyUI state", responses: answers } },
  "/api/factory/events": { get: { summary: "Server-sent events whenever a job or version changes", responses: { 200: { description: "text/event-stream" } } } },
};

const spec = {
  openapi: "3.1.0",
  info: {
    title: "Cohors Review Board API",
    version: "1.0.0",
    description:
      "Local review of generated assets. Agents may list, read, submit candidates and comment. Only the owner (the UI, actor \"owner\") gives verdicts; never send actor \"owner\" from an agent. Item IDs contain | and / : URL-encode them.",
  },
  servers: [{ url: "http://localhost:3030" }],
  paths: {
    "/api/items": {
      get: {
        summary: "List items",
        parameters: ["status", "category", "asset", "kind"].map((name) => ({ name, in: "query", required: false, schema: { type: "string" } })),
        responses: { 200: { description: "Items", content: { "application/json": { schema: { type: "object", properties: { items: { type: "array", items: item } } } } } } },
      },
      post: {
        summary: "Submit a candidate for review (lands in to_review)",
        requestBody: {
          required: true,
          content: {
            "application/json": {
              schema: {
                type: "object",
                required: ["asset_id", "category", "slot", "kind", "path", "author"],
                properties: {
                  asset_id: { type: "string" }, category: { type: "string" }, slot: { type: "string" },
                  kind: { enum: ["image", "model", "audio", "video"] }, path: { type: "string" }, title: { type: "string" },
                  asset_name: { type: "string" }, thumb: { type: "string" }, notes: { type: "string" },
                  author: { type: "string", description: "Who submits, e.g. the agent or script name" },
                  replaces: { type: "string", description: "ID of the item this new version answers" },
                  refs: { type: "array", items: { type: "object" } }, media: { type: "array", items: { type: "object" } }, meta: { type: "object" },
                },
              },
            },
          },
        },
        responses: { 201: { description: "Created" }, 400: { description: "Invalid, file missing, or already on the board" } },
      },
    },
    "/api/items/{id}": {
      get: { summary: "One item with its history", parameters: [{ name: "id", in: "path", required: true, schema: { type: "string" } }], responses: { 200: { description: "Item and history" } } },
      post: {
        summary: "Owner verdict (UI only)",
        parameters: [{ name: "id", in: "path", required: true, schema: { type: "string" } }],
        requestBody: { content: { "application/json": { schema: { type: "object", properties: { verdict: { enum: ["to_review", "changes_requested", "approved", "rejected"] }, comment: { type: "string" }, actor: { enum: ["owner", "art-critic"], description: "The art critic (skill cohors-art-critique) decides on factory versions only" } } } } } },
        responses: { 200: { description: "Updated" }, 403: { description: "Not the owner" } },
      },
    },
    "/api/items/{id}/comments": {
      post: {
        summary: "Add a note without changing the status",
        parameters: [{ name: "id", in: "path", required: true, schema: { type: "string" } }],
        requestBody: { content: { "application/json": { schema: { type: "object", required: ["comment", "author"], properties: { comment: { type: "string" }, author: { type: "string" } } } } } },
        responses: { 201: { description: "Added" } },
      },
    },
    "/api/scan": { post: { summary: "Rescan art-production/ and assets/audio for candidates", responses: { 200: { description: "{found, added, gone}" } } } },
    "/api/file": { get: { summary: "Read a file from art-production/, assets/ or website/public/", parameters: [{ name: "p", in: "query", required: true, schema: { type: "string" } }], responses: { 200: { description: "File" }, 404: { description: "Missing or not allowed" } } } },
    ...factory,
  },
};

export function GET() {
  return Response.json(spec);
}
