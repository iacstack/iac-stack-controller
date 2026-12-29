// SPDX-License-Identifier: Apache-2.0
const { createBackend } = require('@backstage/backend-defaults');
const { createBackendModule } = require('@backstage/backend-plugin-api');
const { AuthorizeResult } = require('@backstage/plugin-permission-common');
const { policyExtensionPoint } = require('@backstage/plugin-permission-node/alpha');
const express = require('express');

const backend = createBackend();
backend.add(import('@backstage/plugin-auth-backend'));
backend.add(import('@backstage/plugin-auth-backend-module-oidc-provider'));
backend.add(import('@backstage/plugin-catalog-backend'));
backend.add(import('@backstage/plugin-catalog-backend-module-scaffolder-entity-model'));
backend.add(import('@backstage/plugin-scaffolder-backend'));
backend.add(import('@backstage/plugin-permission-backend'));
backend.add(import('@iacstack/backstage-plugin-iacstack-backend'));
backend.add(import('@iacstack/backstage-plugin-iacstack-backend/scaffolder'));
backend.add(createBackendModule({
  pluginId: 'permission',
  moduleId: 'kind-policy',
  register(reg) {
    reg.registerInit({
      deps: { policy: policyExtensionPoint },
      async init({ policy }) {
        policy.setPolicy({
          async handle({ permission }, user) {
            const name = permission.name;
            const allowed = user?.info.userEntityRef === 'user:default/squad' && (
              name === 'iacstack.consume' ||
              name === 'catalog.entity.read' ||
              name.startsWith('scaffolder.')
            );
            return { result: allowed ? AuthorizeResult.ALLOW : AuthorizeResult.DENY };
          },
        });
      },
    });
  },
}));
backend.start();

const frontend = express();
frontend.use(express.static('dist'));
frontend.get('*', (_, response) => response.send(`<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>IaC Stack · Kind</title><link rel="stylesheet" href="/app.css"></head>
<body><div id="root"></div><script src="/app.js"></script></body></html>`));
frontend.listen(3000, '127.0.0.1');
