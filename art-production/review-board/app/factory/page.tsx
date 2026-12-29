import type { Metadata } from "next";
import { Factory } from "@/components/factory/factory";

export const metadata: Metadata = { title: "Asset factory · Cohors Review Board" };

export default function Page() {
  return <Factory />;
}
