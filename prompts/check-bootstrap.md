# Check the repository foundation

Read `AGENTS.md` at the repository root, the core rule, and applicable task rules. Review the foundation in read-only mode.

1. Record the workspace, Git status if available, file inventory including dotfiles, and existing OpenSpec configuration.
2. Check that each adapter points to the shared contract and matches the relevant documentation and version. For the active client, report which instructions loaded, which files you opened manually, and which runtime behaviors remain unverified.
3. Check Markdown paths, imports, and rule routing. Parse YAML and frontmatter with available tools. If the OpenSpec CLI is available, validate the schema and verify how it reads the configuration using safe operations. Keep temporary artifacts outside the workspace.
4. Compare rules, workflow, prompts, and configuration for consistency around approval, data, verification, and archival. Check for non-English content, files outside foundation scope, dependencies, secrets, and conflicting or duplicated rules.
5. Return the file tree, findings with paths, checks performed, and checks not run. Report a pass only when the observed result supports it.
