# STRATUM Architecture

## Control plane

FastAPI exposes the authenticated platform API,
repository operations and engineering records.

PostgreSQL persists identity, repositories, pipeline
runs, issues, reviews, releases and deployments.

Redis supports application protection mechanisms.

## Source control plane

Native Git HTTP transport handles authenticated
repository operations. Trusted receive hooks evaluate
workflow definitions after branch updates.

Repository permissions govern read and write access.

## Execution plane

The execution worker claims queued pipeline runs and
retrieves their exact committed source.

Mandatory source and dependency inspections precede
workflow execution.

Approved workloads execute in resource-limited Docker
containers without mounting the host Docker socket.

Step status, exit codes and output are recorded.

## Delivery plane

Successful workflows can generate release artifacts.

Artifact content is persisted and associated with
its source pipeline and SHA-256 digest.

Deployment candidates are validated before activation.
Failed health checks preserve the prior active release.

## Collaboration plane

Repository owners manage collaborators and branch
protection.

Pull request approval applies to exact source and
target commits.

Merge conditions include independent approval,
successful CI, passing security inspections and
fast-forward compatibility.

Successful merges explicitly enqueue target workflows.

## Presentation plane

The React and TypeScript interface provides an
interactive landing page and authenticated workspace.

Engineering views retrieve actual API records.
Landing-page workflow models are clearly illustrative.

## Trust boundary

The supported deployment model is a private local
engineering platform for trusted users.

Public multi-tenant execution requires additional
isolation, infrastructure security and operational
hardening.
