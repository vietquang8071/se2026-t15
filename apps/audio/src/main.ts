import "reflect-metadata";
import { randomUUID } from "node:crypto";
import { NestFactory } from "@nestjs/core";
import { AppModule } from "./app.module.js";
import { positiveNumber } from "./audio/audio-types.js";

async function bootstrap() {
  const port = positiveNumber("AUDIO_PORT", 3002, 65535);
  if (!Number.isInteger(port))
    throw new Error("Invalid configuration: AUDIO_PORT");
  const host = process.env.AUDIO_HOST?.trim() || "127.0.0.1";
  const app = await NestFactory.create(AppModule, { bodyParser: true });
  app.use(
    (
      request: { header?: (name: string) => string | undefined },
      response: { setHeader: (name: string, value: string) => void },
      next: () => void,
    ) => {
      const incomingId = request.header?.("x-request-id")?.trim();
      const requestId =
        incomingId && /^[a-zA-Z0-9._-]{1,64}$/.test(incomingId)
          ? incomingId
          : randomUUID();
      response.setHeader("X-Request-Id", requestId);
      response.setHeader("Cache-Control", "no-store");
      response.setHeader("X-Content-Type-Options", "nosniff");
      next();
    },
  );
  app.enableShutdownHooks();
  await app.listen(port, host);
}

void bootstrap();
