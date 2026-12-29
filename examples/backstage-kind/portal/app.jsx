// SPDX-License-Identifier: Apache-2.0
import { createRoot } from 'react-dom/client';
import { ConfigReader } from '@backstage/config';
import { createApp } from '@backstage/frontend-defaults';
import { ApiBlueprint, createFrontendModule } from '@backstage/frontend-plugin-api';
import { createApiRef, discoveryApiRef, oauthRequestApiRef } from '@backstage/core-plugin-api';
import { OAuth2 } from '@backstage/core-app-api';
import { SignInPage } from '@backstage/core-components';
import { SignInPageBlueprint } from '@backstage/plugin-app-react';
import catalog from '@backstage/plugin-catalog/alpha';
import scaffolder from '@backstage/plugin-scaffolder/alpha';
import iacstack from '@iacstack/backstage-plugin-iacstack';
import '@backstage/ui/css/styles.css';

const apiRef = createApiRef({ id: 'auth.kind.oidc' });
const provider = { id: 'oidc', title: 'Kind', message: 'IaC Stack · Kind', apiRef };
const auth = createFrontendModule({
  pluginId: 'app',
  extensions: [
    ApiBlueprint.make({
      name: 'kind-oidc',
      params: define => define({
        api: apiRef,
        deps: { discoveryApi: discoveryApiRef, oauthRequestApi: oauthRequestApiRef },
        factory: deps => OAuth2.create({
          ...deps, environment: 'development', provider: { id: 'oidc', title: 'Kind' },
        }),
      }),
    }),
    SignInPageBlueprint.make({
      params: {
        loader: async () => props => <SignInPage {...props} provider={provider} />,
      },
    }),
  ],
});

const app = createApp({
  features: [auth, catalog, scaffolder, iacstack],
  advanced: {
    configLoader: async () => ({
      config: new ConfigReader({
        app: { title: 'IaC Stack · Kind', baseUrl: location.origin },
        backend: { baseUrl: 'http://localhost:7007' },
        auth: { environment: 'development' },
      }),
    }),
  },
});
createRoot(document.getElementById('root')).render(app.createRoot());
