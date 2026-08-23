### Task 1: active routing and documentation

1. Update `configs/model_routing.example.json` so no active route references
   `github_models_gpt`; retain the existing provider schema and aliases.
2. Update `.env.example` and `docs/LLM_PROVIDER_ROUTING.md` to use the stable
   Gemini model IDs and document the single-provider limitation and explicit
   live gate.
3. Add/update routing tests so all ten routes resolve only to Gemini and the
   retired provider cannot silently re-enter the active graph.

