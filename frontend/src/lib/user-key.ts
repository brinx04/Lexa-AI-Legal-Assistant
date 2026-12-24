import { createHash } from "node:crypto";

/** Names a user in events without their email. Must match `owner_tag` in backend/app/core/security.py. */
export const userKey = (email: string) =>
  createHash("sha256").update(email.trim().toLowerCase()).digest("hex").slice(0, 32);
