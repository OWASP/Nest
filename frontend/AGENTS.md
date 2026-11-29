# Frontend

Follow the [repository guide](../AGENTS.md). Update this guide when a change alters how contributors fetch data, manage sessions, or test the frontend.

## Routes, shared components, and accessibility

- Start at the App Router page or route handler in [src/app/](src/app/). Check neighboring pages and the shared [components](src/components/) and [hooks](src/hooks/) before creating a second card, form, modal, or pagination control. Keep route-specific behavior with its owning route.
- Preserve the server/client boundary of the files you change. Put browser interaction in the component that needs it. Keep server credentials in [server environment configuration](src/utils/env.server.ts) and treat values in [browser environment configuration](src/utils/env.client.ts) as public.
- Preserve keyboard behavior, accessible names, and landmarks when replacing markup. For example, [BreadCrumbs](src/components/BreadCrumbs.tsx) wraps its links in a navigation landmark. Check the states the user can actually reach, including pending requests, an empty response, and a failed response.
- Use the [shared Markdown renderer](src/components/MarkdownWrapper.tsx) for external Markdown rendered in the browser. Its DOMPurify call requires a browser DOM. If a route prerenders on the server, defer this component until the browser renders it or use a sanitizer that supports server rendering.

## GraphQL and authentication

- Use the existing [server Apollo client](src/server/apolloClient.ts) or [browser Apollo client](src/utils/helpers/apolloClient.ts) according to where the request runs. Preserve the cookie and CSRF behavior for that environment when changing how a request is made.
- Change the GraphQL operation at its source and regenerate its typed document through the [root codegen workflow](../AGENTS.md#frontend-and-backend-api-contract). Use the generated operation types in callers and update fixtures that represent its result. Keep generated output derived from the schema and operations.
- For sign-in and sign-out changes, trace the [NextAuth route](src/app/api/auth/%5B...nextauth%5D/route.ts), [Django session synchronization](src/hooks/useDjangoSession.ts), and [logout hook](src/hooks/useLogout.ts). Nest keeps both a NextAuth session and a Django session. Preserve the Django authorization checks when changing which actions the UI shows.
- For mentorship issue URLs and mutations, carry the Relay issue ID through to the operation. The issue number is a display value scoped to its GitHub repository.

## Search and pagination

[useSearchPage](src/hooks/useSearchPage.ts) writes the query, sort field, sort order, and page to the URL. Callers supply facet filters separately. Changing them resets the page to one. The hook rebuilds the query string from its own search fields. If a route supports shareable facet filters, preserve their parameters whenever the hook updates the URL. Follow it and [the search request helper](src/server/fetchAlgoliaData.ts) when editing a search page. The helper calls the Django search proxy.

Preserve browser back and forward behavior and the page reset on query, sort, or filter changes. When a request is superseded or its page unmounts, cancel it and guard against results that arrive late. Treat deliberate cancellation separately from a failure of the latest request. The [hook tests](__tests__/unit/hooks/useSearchPage.test.tsx) cover these cases.

## Build and runtime configuration

- For browser settings, check the [example environment](.env.example) and [release image build](../.github/workflows/run-image-build.yaml). The deployed browser bundle gets its public settings at build time. For server-side settings supplied to running containers, check the [Terraform parameters](../infrastructure/modules/parameters/) and the [infrastructure guide](../infrastructure/AGENTS.md).
- When changing an SSR dependency or Next.js runtime configuration, check [standalone output and tracing](next.config.ts) against the [frontend image](../docker/frontend/Dockerfile). For example, the tracing configuration explicitly includes GraphQL's ESM files for Docker builds. Changes to the E2E GraphQL or CSRF URLs also need to account for the rewrites in Next.js and the [E2E Compose stack](../docker-compose/e2e/compose.yaml).

## Tests

- Follow the patterns in [Jest unit tests](__tests__/unit/) and [accessibility tests](__tests__/a11y/). Assert visible behavior and use the existing fixtures. For auth and navigation cases, check the defaults in [Jest setup](__tests__/jest.setup.ts) first. It mocks an authenticated session and Next.js navigation, so override those defaults in tests that exercise other states.
- Use `make test-frontend` from the repository root for type checks, unit tests, and accessibility tests. For a behavior that depends on browser navigation, real cookies, or both apps together, use the [Playwright workflow](../CONTRIBUTING.md#running-e2e-tests).
