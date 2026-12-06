import { createHash, randomBytes, scrypt, timingSafeEqual } from "node:crypto";

const HASH_VERSION = "scrypt-v1";
const OPTIONS = { N: 32768, r: 8, p: 3, maxmem: 64 * 1024 * 1024 };
const KEY_BYTES = 64;
const SALT_BYTES = 16;
const dummyPasswordHash = encodeHash(
  randomBytes(SALT_BYTES),
  randomBytes(KEY_BYTES),
);

function deriveKey(password: string, salt: Buffer): Promise<Buffer> {
  return new Promise((resolve, reject) => {
    scrypt(password, salt, KEY_BYTES, OPTIONS, (error, key) => {
      if (error) reject(error);
      else resolve(key);
    });
  });
}

function encodeHash(salt: Buffer, key: Buffer) {
  return [HASH_VERSION, salt.toString("hex"), key.toString("hex")].join("$");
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
  return encodeHash(salt, key);
}

export async function verifyPassword(
  password: string,
  passwordHash = dummyPasswordHash,
) {
  const [version, salt, key, extra] = passwordHash.split("$");
  if (
    version !== HASH_VERSION ||
    !/^[0-9a-f]{32}$/.test(salt) ||
    !/^[0-9a-f]{128}$/.test(key) ||
    extra !== undefined
  ) {
    throw new Error("Invalid stored password hash.");
  }
  const actual = await deriveKey(password, Buffer.from(salt, "hex"));
  return timingSafeEqual(actual, Buffer.from(key, "hex"));
}

export function createSessionToken() {
  return randomBytes(32).toString("hex");
}
