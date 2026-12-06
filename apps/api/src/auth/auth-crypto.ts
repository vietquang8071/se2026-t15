import { createHash, randomBytes, scrypt, timingSafeEqual } from "node:crypto";
const KEY_BYTES = 64;
const SALT_BYTES = 16;
const dummyPasswordHash = `${randomBytes(SALT_BYTES).toString("hex")}:${randomBytes(KEY_BYTES).toString("hex")}`;

function deriveKey(password: string, salt: Buffer): Promise<Buffer> {
  return new Promise((resolve, reject) => {
    scrypt(password, salt, KEY_BYTES, (error, key) => {
      if (error) reject(error);
      else resolve(key);
    });
  });
}

export function sha256(value: string) {
  return createHash("sha256").update(value).digest("hex");
}

export function secretsMatch(left: string, right: string) {
  const digest = (value: string) => createHash("sha256").update(value).digest();
  return timingSafeEqual(digest(left), digest(right));
}

export async function hashPassword(password: string) {
  const salt = randomBytes(SALT_BYTES);
  const key = await deriveKey(password, salt);
  return `${salt.toString("hex")}:${key.toString("hex")}`;
}

export async function verifyPassword(
  password: string,
  passwordHash = dummyPasswordHash,
) {
  const [salt, key] = passwordHash.split(":");
  const actual = await deriveKey(password, Buffer.from(salt, "hex"));
  return timingSafeEqual(actual, Buffer.from(key, "hex"));
}

export function createSessionToken() {
  return randomBytes(32).toString("hex");
}
