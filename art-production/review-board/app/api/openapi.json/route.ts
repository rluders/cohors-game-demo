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
        requestBody: { content: { "application/json": { schema: { type: "object", properties: { verdict: { enum: ["to_review", "changes_requested", "approved", "rejected"] }, comment: { type: "string" }, actor: { const: "owner" } } } } } },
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
  },
};

export function GET() {
  return Response.json(spec);
}
