/**
 * Conventional Commits — types are enforced, scopes are free-form.
 *
 * Format:  type(scope): subject
 * Example: feat(m03): add zone-and-schedule rule engine
 *          fix(mobile): reuse client_action_id across offline retry
 *          docs: realign SDS update plan to v2.1
 *
 * Scope is optional and unrestricted. Useful conventions, not rules:
 *   m01 … m13   the modules from SCOPE_v2 §9
 *   backend · frontend · mobile · ai
 *   docs · schema · types · ci · deps · repo
 *
 * Enforcing a scope allowlist was considered and dropped — it blocks commits
 * for a typo in a label nobody reads, which is friction without a payoff.
 */
export default {
  extends: ["@commitlint/config-conventional"],
  rules: {
    // Tables and stack traces in commit bodies are fine
    "body-max-line-length": [0, "always"],
    "footer-max-line-length": [0, "always"],
    "header-max-length": [2, "always", 100],
  },
};
