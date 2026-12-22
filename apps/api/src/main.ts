import "reflect-metadata";
import { Logger } from "@nestjs/common";
import { NestFactory } from "@nestjs/core";
import type { NestExpressApplication } from "@nestjs/platform-express";
import { AppConfig } from "./app.config.js";
import { AppModule } from "./app.module.js";
import { configureAppHttp } from "./http/app-http.js";

async function bootstrap() {
  const app = await NestFactory.create<NestExpressApplication>(AppModule, {
    bodyParser: false,
    abortOnError: false,
  });
  configureAppHttp(app, app.get(AppConfig));
  app.enableShutdownHooks();
  try {
    await app.listen(process.env.API_PORT ?? 3001);
  } catch {
    await app.close();
    throw new Error("Unable to initialize the App API.");
  }
}

bootstrap().catch(() => {
  new Logger("Bootstrap").error("App API failed to start.");
  process.exitCode = 1;
});
