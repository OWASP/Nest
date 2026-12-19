.PHONY: cspell-dependency-vulnerability-audit

cspell-dependency-vulnerability-audit:
	@echo "Auditing cspell npm dependencies..."
	@$(MAKE) code-checks CMD='cd cspell && pnpm audit --audit-level=moderate'
