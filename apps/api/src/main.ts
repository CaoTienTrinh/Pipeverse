import { ValidationPipe } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { NestFactory } from '@nestjs/core';
import { DocumentBuilder, SwaggerModule } from '@nestjs/swagger';
import type { NextFunction, Request, Response } from 'express';
import * as express from 'express';
import { AppModule } from './app.module';

async function bootstrap() {
  const app = await NestFactory.create(AppModule, { bodyParser: false });
  const jsonParser = express.json({
    limit: '10mb',
    verify: (req, _res, buf) => {
      (req as Request & { rawBody?: Buffer }).rawBody = buf;
    },
  });
  const urlencodedParser = express.urlencoded({ extended: true, limit: '10mb' });

  // Skip body-parser on local raw binary/JSON file uploads so files up to 50MB stream untouched
  app.use((req: Request, res: Response, next: NextFunction) => {
    if (req.path.startsWith('/storage/local-upload/')) {
      return next();
    }
    return jsonParser(req, res, (err) => {
      if (err) return next(err);
      return urlencodedParser(req, res, next);
    });
  });

  const config = app.get(ConfigService);

  const webOrigin = config.get<string>('WEB_ORIGIN', 'http://localhost:3000');
  app.enableCors({
    origin: webOrigin.split(',').map((o) => o.trim()),
    credentials: true,
  });

  app.useGlobalPipes(
    new ValidationPipe({
      whitelist: true,
      forbidNonWhitelisted: true,
      transform: true,
    }),
  );

  const swaggerConfig = new DocumentBuilder()
    .setTitle('Pipeverse API')
    .setDescription('NestJS metadata, auth, and job orchestration gateway')
    .setVersion('0.1.0')
    .addBearerAuth()
    .build();
  const document = SwaggerModule.createDocument(app, swaggerConfig);
  SwaggerModule.setup('docs', app, document);

  const port = Number(config.get<string>('API_PORT', '4000'));
  const host = config.get<string>('API_HOST', '127.0.0.1');
  await app.listen(port, host);
  console.log(`Pipeverse NestJS API listening on http://${host}:${port} (Swagger: /docs)`);
}

bootstrap();
