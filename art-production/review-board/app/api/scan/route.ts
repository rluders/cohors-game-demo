import { scan } from "@/lib/scan";

export async function POST() {
  return Response.json(scan());
}
