import assert from "node:assert/strict";
import test from "node:test";
import { validateAuthForm } from "./auth-validation.ts";

const validValues = {
  pilotCode: "test-pilot-code",
  name: "Minh Anh",
  email: "minh@example.com",
  password: "securepass",
  confirmPassword: "securepass",
};

test("sign-up accepts a complete matching form", () => {
  assert.deepEqual(validateAuthForm("sign-up", validValues), {});
});

test("sign-up reports required, malformed, short, and mismatched values", () => {
  const errors = validateAuthForm("sign-up", {
    name: " ",
    pilotCode: "test-pilot-code",
    email: "invalid-address",
    password: "short",
    confirmPassword: "different",
  });
  assert.deepEqual(Object.keys(errors).sort(), [
    "confirmPassword",
    "email",
    "name",
    "password",
  ]);
});

test("sign-in checks credentials without sign-up-only rules", () => {
  assert.deepEqual(
    validateAuthForm("sign-in", {
      name: "",
      pilotCode: "",
      email: "member@example.com",
      password: "x",
      confirmPassword: "",
    }),
    {},
  );
});

test("sign-in requires both email and password", () => {
  const errors = validateAuthForm("sign-in", {
    ...validValues,
    email: " ",
    password: "",
  });
  assert.deepEqual(Object.keys(errors).sort(), ["email", "password"]);
});

test("sign-up validates code points and UTF-8 bytes independently", () => {
  const password = "🔑".repeat(64);
  assert.deepEqual(
    validateAuthForm("sign-up", {
      ...validValues,
      name: "ế".repeat(100),
      password,
      confirmPassword: password,
      pilotCode: "🔑".repeat(32),
    }),
    {},
  );
  const invalid = validateAuthForm("sign-up", {
    ...validValues,
    name: "ế".repeat(101),
    password: "🔑".repeat(65),
    confirmPassword: "🔑".repeat(65),
    pilotCode: "🔑".repeat(33),
  });
  assert.deepEqual(Object.keys(invalid).sort(), [
    "name",
    "password",
    "pilotCode",
  ]);
  const short = validateAuthForm("sign-up", {
    ...validValues,
    password: "🔑".repeat(7),
    confirmPassword: "🔑".repeat(7),
  });
  assert.ok(short.password);
});

test("auth email follows the normalized API address rules", () => {
  assert.equal(
    validateAuthForm("sign-in", {
      ...validValues,
      email: "  ĐẶNG@ví-dụ.vn  ",
    }).email,
    undefined,
  );
  for (const email of [
    "user@-domain.test",
    "a..b@domain.test",
    "a".repeat(255) + "@domain.test",
  ]) {
    assert.ok(validateAuthForm("sign-in", { ...validValues, email }).email);
  }
});
