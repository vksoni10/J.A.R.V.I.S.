# JARVIS documentation

JARVIS is a local-first personal assistant. This documentation describes the code currently in this
repository, including optional features and their default switches. It does not describe a public
hosted service, demo scenarios, or a redistribution license.

## Read in this order

1. [Install and run](installation.md) sets up the local Windows development environment.
2. [Architecture](architecture.md) traces browser, API, agents, storage, and local models.
3. [Feature reference](features.md) explains each user-visible capability and its data flow.
4. [Configuration](configuration.md) documents `.env` settings and optional feature switches.
5. [Technology stack](stack-reference.md) explains the runtimes, libraries, and local services.
6. [API reference](api.md) lists the HTTP and WebSocket surface.
7. [Development and operations](development.md) covers checks, migrations, local data, and common recovery.
8. [Security record](security-hardening.md) and [benchmarks](benchmarks.md) provide threat checks and
   measured local evaluation results.

The [project guide](project-guide.md) is the longer chronological build and knowledge-stack record.

## Personal-use boundaries

The browser UI and backend are intended to run on the same computer. Chat, embeddings, document
processing, voice, graph extraction, suggestions, and image questions use local components. Web
research and RSS news fetch public internet content when `ENABLE_INTERNET=true`; only the fetched
source text is passed to the local Ollama model for synthesis. Plugin code runs as the Windows user
and is not OS-sandboxed. Keep JARVIS bound to loopback and install only plugins you trust.
