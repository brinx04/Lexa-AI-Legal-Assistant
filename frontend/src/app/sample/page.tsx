import { redirect } from "next/navigation";
import { SAMPLES } from "@/lib/samples";

export default function SampleIndex() {
  redirect(`/sample/${SAMPLES[0].id}`);
}
