.PHONY: e2e-dependency-vulnerability-audit

e2e-dependency-vulnerability-audit:
	@echo "Auditing e2e npm dependencies..."
	@$(MAKE) code-checks CMD='cd e2e && pnpm audit --audit-level=moderate'
