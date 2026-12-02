# Environment Setup

<cite>
**Referenced Files in This Document**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Performance Considerations](#performance-considerations)
8. [Troubleshooting Guide](#troubleshooting-guide)
9. [Conclusion](#conclusion)
10. [Appendices](#appendices)

## Introduction
This document provides comprehensive environment setup guidance for the B3Networks Qoder Integration. It covers infrastructure prerequisites, required services, system requirements, network connectivity, dependency installation (including the Python SDK qca-sdk), configuration and secrets management, environment-specific setup steps (development, staging, production), environment variables, security best practices, containerization options, and sample configuration references.

The repository currently includes an architecture overview file that outlines the integration’s components and interactions. Use this guide alongside that reference to plan and validate your deployment.

[No sources needed since this section summarizes without analyzing specific files]

## Project Structure
At present, the workspace contains a single architecture documentation artifact:
- B3Networks Qoder Integration Architecture.html

This file serves as the authoritative reference for the integration’s components and their relationships. The environment setup should align with the architectural boundaries shown there.

```mermaid
graph TB
A["B3Networks Qoder Integration<br/>Architecture Documentation"] --> B["Environment Setup Guide"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Core Components
Based on the referenced architecture documentation, the integration involves:
- AgentDuet platform
- Qoder Cloud Agents
- Integration runtime (your application/service)
- Configuration and secrets stores
- Network endpoints and APIs

Ensure each component is provisioned and reachable before proceeding with environment setup.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Architecture Overview
Use the architecture diagram from the referenced HTML to understand how your environment must be configured. Typical flows include:
- Your service authenticates to AgentDuet and/or Qoder Cloud Agents
- API calls are made over secure channels (HTTPS/TLS)
- Secrets are injected at runtime via a secrets manager or environment variables
- Logs and metrics are emitted for observability

```mermaid
graph TB
subgraph "Your Environment"
App["Integration Runtime"]
Env["Environment Variables"]
Sec["Secrets Manager"]
end
subgraph "External Services"
AD["AgentDuet Platform"]
QA["Qoder Cloud Agents"]
end
App --> |Auth + API| AD
App --> |Auth + API| QA
App --- Env
App --- Sec
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Detailed Component Analysis

### Infrastructure Prerequisites
- AgentDuet platform access and credentials
- Qoder Cloud Agents access and credentials
- DNS entries and firewall rules for outbound HTTPS/TLS to external services
- Time synchronization (NTP) across hosts
- OS packages for Python and build tools if running locally

Validate prerequisites by confirming:
- You can reach AgentDuet and Qoder Cloud Agents endpoints
- TLS certificates are valid and trusted
- Outbound ports (typically 443) are open

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### System Requirements
- Python **3.12+** (required by `agentduet==1.1.0b13`)
- Sufficient CPU and memory for your workload
- Disk space for logs and artifacts
- Container runtime (if using containers): Docker Engine or compatible

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Dependency Installation Procedures
- Install the AgentDuet SDK pinned: `pip install agentduet==1.1.0b13` (pulls `websockets>=15,<16`, `httpx>=0.27,<1`, `abxbus>=2.4,<3`)
- Install the Qoder Python SDK `qca-sdk` for the Forward Client
- Optional voice-model adapters: `pip install --pre "agentduet-adapters[<provider>]"` (production) or `pip install "agentduet[adapters]"` (experimentation)
- Ensure virtual environments are used to isolate dependencies
- Pin versions for reproducibility in CI/CD and production

Recommended steps:
- Create a Python 3.12+ virtual environment
- Install `agentduet==1.1.0b13`, `qca-sdk` and any additional dependencies
- Verify imports (`import agentduet`, `from qca import Forward`) and basic connectivity checks

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Configuration Management and Secrets
- Use environment variables for non-sensitive configuration
- Store sensitive values (API keys, tokens, client secrets) in a secrets manager
- Inject secrets at runtime; avoid hardcoding them in code or configs
- Rotate credentials regularly and limit scope

Best practices:
- Separate config per environment (dev/stage/prod)
- Validate configuration at startup
- Fail fast on missing or invalid secrets

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Environment-Specific Setup

#### Development
- Local machine or dev VM/container
- Minimal permissions and relaxed timeouts for faster iteration
- Local logging verbosity enabled
- Point to development endpoints if available

Steps:
- Provision local secrets via a local secrets store or .env file
- Configure environment variables for dev endpoints
- Run dependency install and smoke tests

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

#### Staging
- Mirrors production topology
- Use dedicated staging credentials and endpoints
- Enable structured logging and metrics
- Perform integration tests against staging services

Steps:
- Deploy to staging environment
- Load staging secrets into the secrets manager
- Validate connectivity and run end-to-end tests

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

#### Production
- Hardened hosts or managed containers
- Strict least-privilege IAM roles and network policies
- Centralized logging and monitoring
- Automated secret rotation and backup strategies

Steps:
- Provision production resources
- Import production secrets securely
- Apply environment variables and configuration
- Run health checks and readiness probes

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Environment Variables and Credential Management
AgentDuet SDK variables (read by `SessionManagerConfig.create()` / `VoiceAgent.from_env()`):
- `AGENTDUET_API_KEY` — connector API key from agentduet.com (secret)
- `AGENTDUET_CONNECTOR_UUID` — connector UUID identifying the agent's connection point
- `AGENTDUET_BASE_URL` — optional endpoint override (explicit `base_url=` wins; SDK warns on non-loopback `ws://` with plaintext credentials)

Qoder variables:
- `QODER_SA_KEY` — Service Account API Key from the secrets store (secret)
- `QODER_API_BASE_URL` (`https://api.qoder.com`) and `QODER_OPENAPI_BASE_URL` (`https://openapi.qoder.sh`) — region-matched endpoints
- `QODER_PAT` (`pt-…`) for development/testing only

Other:
- Feature flags and timeouts
- Logging levels and output formats (SDK logs under the `agentduet` logger hierarchy; it configures nothing itself)

Credential management:
- Never commit secrets to source control
- Use environment injection or mounted secret files
- Restrict access to secrets via RBAC

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Security Best Practices
- Enforce TLS for all external communications
- Validate and pin CA bundles where applicable
- Limit network egress to required endpoints only
- Use short-lived tokens and rotate frequently
- Audit access to secrets and monitor usage

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Containerization Options
If deploying via containers:
- Build images with minimal base OS
- Copy only necessary dependencies
- Inject secrets via environment variables or mounted volumes
- Set resource limits and requests
- Use read-only root filesystem where possible

Example workflow:
- Build image with pinned dependencies
- Push to registry
- Deploy with secrets and environment variables provided by orchestrator

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Sample Configuration References
Use these patterns when creating configuration files:
- One file per environment (e.g., dev.yaml, stage.yaml, prod.yaml)
- Externalize secrets; keep only non-sensitive defaults in files
- Include comments describing each field’s purpose and allowed values
- Validate configuration at startup and fail fast on errors

Reference the architecture document to map configuration fields to actual components.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Dependency Analysis
The integration depends on:
- `agentduet==1.1.0b13` (AgentDuet Python SDK, Python 3.12+)
- qca-sdk (Qoder Python SDK)
- AgentDuet platform
- Qoder Cloud Agents
- Secrets manager (optional but recommended)
- Container runtime (if applicable)

```mermaid
graph LR
ADSDK["agentduet==1.1.0b13"] --> App["Integration Runtime"]
SDK["qca-sdk"] --> App
App --> AD["AgentDuet Platform"]
App --> QA["Qoder Cloud Agents"]
App --> Sec["Secrets Manager"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Performance Considerations
- Tune connection pools and timeouts based on expected load
- Enable request/response caching where appropriate
- Monitor latency and error rates to AgentDuet and Qoder Cloud Agents
- Scale horizontally behind a load balancer if needed
- Use efficient serialization and minimize payload sizes

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Connectivity failures: verify DNS, firewall rules, and TLS trust chain
- Authentication errors: check token validity, scopes, and endpoint URLs
- Missing configuration: validate environment variables and secrets injection
- SDK import errors: ensure correct Python version and installed dependencies
- Container startup failures: inspect logs and verify secret mounts

Diagnostic steps:
- Enable verbose logging temporarily
- Test endpoints manually with curl or similar tools
- Validate secrets retrieval independently
- Review network policies and proxy settings

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Conclusion
Align your environment setup with the architecture outlined in the referenced documentation. Ensure prerequisites are met, dependencies are installed, and secrets are managed securely. Follow environment-specific steps for development, staging, and production, and apply security and performance best practices consistently.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Appendix A: Environment Variable Checklist
- AgentDuet endpoint URL
- Qoder Cloud Agents endpoint URL
- Authentication credentials (tokens/client IDs/secrets)
- Logging level and output format
- Timeouts and retry policies
- Feature toggles

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Appendix B: Pre-flight Validation Script Outline
- Check Python version and SDK availability
- Resolve and test connectivity to external endpoints
- Validate presence and readability of secrets
- Confirm environment variables are set correctly
- Report pass/fail status for each check

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)