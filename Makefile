.PHONY: test

# Stdlib-only unit tests for the version-monitor issue logic. No deps to install.
test:
	python3 -m unittest discover -s tests -p 'test_*.py' -v
