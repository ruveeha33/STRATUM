# STRATUM

### Independent Software Engineering Infrastructure

From the first commit to the final deployment.

STRATUM is a self-hosted software engineering platform
that integrates private Git repositories, collaborative
development, automated CI/CD, security inspection,
release management and continuous deployment into a
single engineering environment.

## Platform capabilities

| Module | Capability |
|---|---|
| Source control | Private repositories and native Git HTTP transport |
| Code intelligence | Branches, commits, file exploration and code differences |
| CI/CD | Version-controlled automated build and test workflows |
| Execution | Resource-limited Docker execution environments |
| Source security | Credential pattern inspection |
| Supply chain | OSV vulnerability inspection and CycloneDX SBOM |
| Releases | Persistent artifacts and SHA-256 verification |
| Deployment | Candidate health validation and atomic activation |
| Collaboration | Issues, comments, members and repository permissions |
| Pull requests | Independent, commit-bound code reviews |
| Branch protection | Server-enforced merge conditions |
| Identity | Authentication, expiring tokens and session management |
| Audit | Repository-scoped hash-chained audit records |
| Interface | Responsive, interactive engineering workspace |

## Architecture

```mermaid
flowchart TD
    U[Developer] --> F[React Engineering Workspace]
    U --> G[Native Git Client]
    F --> A[FastAPI Control Plane]
    G --> A
    A --> R[Git Repository Storage]
    A --> P[(PostgreSQL)]
    A --> C[(Redis)]
    R --> Q[Pipeline Queue]
    Q --> W[Execution Worker]
    W --> S[Source Security]
    S --> V[Dependency Inspection]
    V --> D[Isolated Docker Runner]
    D --> L[Release Registry]
    L --> H[Deployment Health Validation]
    H --> X[Active Application]
```

## Technology stack

- React and TypeScript
- Vite
- Python and FastAPI
- PostgreSQL
- Redis
- Git Smart HTTP
- Docker and Docker Compose
- OSV vulnerability intelligence
- CycloneDX SBOM
- Pytest and Playwright

## Requirements

- Linux or Windows with WSL
- Docker Engine and Docker Compose
- Python 3
- Node.js and npm
- Git
- curl and flock

## Getting started

Configure the local environment using `.env.example`.

Generate a strong database password before starting the
platform. Never commit the resulting `.env` file.

Install frontend dependencies:

```bash
cd frontend
npm ci
cd ..
```

Start the platform:

```bash
./stratum start
```

## Local services

| Service | Address |
|---|---|
| Main platform | http://localhost:4173/ |
| Engineering workspace | http://localhost:4173/#/overview |
| Backend API | http://localhost:8765/docs |
| Deployment hosting | http://localhost:8766/ |

## Platform management

```bash
./stratum start
./stratum stop
./stratum restart
./stratum status
./stratum logs
./stratum build
./stratum test
```

The launcher manages its own frontend and worker
processes. Manually started services may need to be
stopped separately.

## Engineering workflow

1. Register an account.
2. Create a private repository.
3. Generate a Git access token.
4. Clone or push using native Git.
5. Define `.stratum/pipeline.yml`.
6. Push a commit to a configured branch.
7. Inspect security and pipeline results.
8. Generate a verified release artifact.
9. Deploy to a configured environment.
10. Collaborate using issues and pull requests.

## Example pipeline

Create `.stratum/pipeline.yml`:

```yaml
name: Application CI
on:
  push:
    branches:
      - main
image: python:3.12-slim
steps:
  - name: Build
    run: python -m compileall -q app
  - name: Test
    run: python -m unittest discover -s tests -v
  - name: Package
    run: tar -czf /tmp/application.tar.gz app
artifact: application.tar.gz
```

The application must provide its own source and tests.

For static application deployment, package a `site/`
directory containing `index.html` and `health.json`,
then configure the workflow deployment environment.

## Verification

Recorded successful verification:

- 84 backend integration tests
- 36 browser acceptance tests
- 15 additional landing-page interaction checks
- 18 live pipeline scenarios
- Five engineering engines
- Complete Git-to-pull-request-to-deployment lifecycle

Negative test scenarios verified expected rejection of
defective applications, exposed credential patterns,
vulnerable dependencies, unauthorized merges and
unhealthy deployment candidates.

Landing-page demonstrations are illustrative.
Authenticated engineering workspaces use actual records.

## Security and limitations

STRATUM is designed for private, trusted-user,
local engineering environments.

Docker resource controls are not equivalent to complete
hostile multi-tenant isolation.

Dependency inspection is limited to supported manifests
and available vulnerability intelligence.

Feature branches can request deployment independently
of pull request approval. Branch-restricted deployment
requires further governance controls.

Audit hash chains do not provide externally anchored
tamper-proof guarantees.

The platform is not represented as production-certified
or suitable for unrestricted public execution of
untrusted workloads.

## Project objective

STRATUM demonstrates practical implementation of
continuous integration and continuous delivery,
including automated builds, testing, quality gates,
version-controlled workflows and deployment.

It extends these foundations into an integrated
software engineering infrastructure platform.

---

STRATUM / Independent Software Engineering Infrastructure
