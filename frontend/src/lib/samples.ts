// Built-in samples: fictional companies, so a visitor can see Lexa work without a
// document of their own. The texts are in src/data/sample-sources.json, and
// backend/scripts/build_samples.py turns them into the readings in src/data/samples.
export const SAMPLES = [
  { id: "offer", label: "A job offer" },
  { id: "checkout", label: "A subscription checkout" },
  { id: "email", label: "An HR email" },
] as const;
