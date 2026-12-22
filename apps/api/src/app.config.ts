import { Injectable } from "@nestjs/common";
import { isIP } from "node:net";

const LOCAL_ORIGIN = "http://localhost:3000";
const LOCAL_HOSTS = ["localhost", "127.0.0.1", "[::1]"];

function parseWebOrigin(value: string | undefined, deployed: boolean) {
  const url = URL.parse(value ?? (deployed ? "" : LOCAL_ORIGIN));
  if (
    !url ||
    url.origin !== (value ?? LOCAL_ORIGIN) ||
    (url.protocol !== "https:" &&
      (deployed ||
        url.protocol !== "http:" ||
        !LOCAL_HOSTS.includes(url.hostname)))
  ) {
    throw new Error(
      "WEB_ORIGIN must be a canonical HTTPS origin or a development HTTP loopback origin.",
    );
  }
  return url;
}

function parseTrustedProxies(value: string | undefined, deployed: boolean) {
  const proxies = value?.trim()
    ? value.split(",").map((entry) => entry.trim())
    : [];
  if (
    (deployed && proxies.length === 0) ||
    proxies.some((proxy) => {
      const [address, prefix, extra] = proxy.split("/");
      const version = isIP(address);
      return (
        !version ||
        extra !== undefined ||
        (prefix !== undefined &&
          (!/^[1-9]\d*$/.test(prefix) ||
            Number(prefix) > (version === 4 ? 32 : 128)))
      );
    })
  ) {
    throw new Error(
      "TRUSTED_PROXY_CIDRS must specify trusted IP addresses or restricted CIDRs in deployed environments.",
    );
  }
  return proxies;
}

@Injectable()
export class AppConfig {
  readonly webOrigin: string;
  readonly secureCookie: boolean;
  readonly pilotRegistrationCode: string;
  readonly sessionTtlSeconds: number;
  readonly trustedProxies: string[];

  constructor() {
    const deployed =
      process.env.NODE_ENV === "production" ||
      process.env.NODE_ENV === "staging";
    const webOrigin = parseWebOrigin(process.env.WEB_ORIGIN, deployed);
    const pilotCode = process.env.PILOT_REGISTRATION_CODE;
    const ttl = process.env.SESSION_TTL_SECONDS ?? "604800";

    if (!pilotCode || Buffer.byteLength(pilotCode) > 128) {
      throw new Error(
        "PILOT_REGISTRATION_CODE must contain 1–128 UTF-8 bytes.",
      );
    }
    const sessionTtlSeconds = Number(ttl);
    if (
      !/^[1-9]\d*$/.test(ttl) ||
      !Number.isSafeInteger(sessionTtlSeconds) ||
      !Number.isFinite(
        new Date(Date.now() + sessionTtlSeconds * 1000).getTime(),
      )
    ) {
      throw new Error(
        "SESSION_TTL_SECONDS must be a positive integer within the supported date range.",
      );
    }

    this.webOrigin = webOrigin.origin;
    this.secureCookie = webOrigin.protocol === "https:";
    this.pilotRegistrationCode = pilotCode;
    this.sessionTtlSeconds = sessionTtlSeconds;
    this.trustedProxies = parseTrustedProxies(
      process.env.TRUSTED_PROXY_CIDRS,
      deployed,
    );
  }
}
