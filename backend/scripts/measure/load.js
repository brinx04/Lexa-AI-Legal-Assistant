// How many requests a second can one API process answer? Started by load.py.
import http from "k6/http";
import { check } from "k6";

const RATES = __ENV.RATES.split(",").map(Number);
const STEP = Number(__ENV.STEP_S);
const DOCS = JSON.parse(open("/data/docs.json")); // [{user, id}]

const scenarios = {}, thresholds = {};
RATES.forEach((rate, i) => {
  scenarios[`r${rate}`] = {
    executor: "constant-arrival-rate", rate, timeUnit: "1s", duration: `${STEP}s`, startTime: `${i * (STEP + 3)}s`,
    preAllocatedVUs: 50, maxVUs: 400,
  };
  // Thresholds that always pass: they make k6 report each step on its own.
  thresholds[`http_req_duration{scenario:r${rate}}`] = ["max>=0"];
  thresholds[`http_req_failed{scenario:r${rate}}`] = ["rate>=0"];
  thresholds[`http_reqs{scenario:r${rate}}`] = ["count>=0"];
  thresholds[`dropped_iterations{scenario:r${rate}}`] = ["count>=0"];
});
export const options = { scenarios, thresholds, summaryTrendStats: ["med", "p(95)", "p(99)", "max"] };

export default function () {
  const doc = DOCS[Math.floor(Math.random() * DOCS.length)];
  const headers = { "X-API-Key": __ENV.API_KEY, "X-User-Email": doc.user };
  // What a browser does most: open the list, or open a finished reading.
  const path = Math.random() < 0.5 ? "/api/v1/documents" : `/api/v1/documents/${doc.id}`;
  check(http.get(`${__ENV.API}${path}`, { headers }), { ok: (r) => r.status === 200 });
}

export function handleSummary(data) {
  const steps = RATES.map((rate) => {
    const get = (m) => data.metrics[`${m}{scenario:r${rate}}`]?.values ?? {};
    return {
      asked_per_s: rate, answered_per_s: Math.round((get("http_reqs").count / STEP) * 10) / 10,
      median_ms: get("http_req_duration").med, p95_ms: get("http_req_duration")["p(95)"], p99_ms: get("http_req_duration")["p(99)"],
      failed_share: get("http_req_failed").rate, not_sent: get("dropped_iterations").count ?? 0,
    };
  });
  return { stdout: JSON.stringify(steps) };
}
