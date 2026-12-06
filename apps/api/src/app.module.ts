import { Module } from "@nestjs/common";
import { AppConfig } from "./app.config.js";
import { AppController } from "./app.controller.js";
import { AuthController } from "./auth/auth.controller.js";
import { AuthThrottleService } from "./auth/auth-throttle.service.js";
import { AuthService } from "./auth/auth.service.js";
import { SessionGuard } from "./auth/session.guard.js";
import { PrismaService } from "./prisma.service.js";

@Module({
  controllers: [AppController, AuthController],
  providers: [
    AppConfig,
    PrismaService,
    AuthService,
    AuthThrottleService,
    SessionGuard,
  ],
})
export class AppModule {}
