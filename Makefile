.PHONY: test check zip clean

test:
	python3 -m pytest -q tests

check:
	python3 skills/code-style-refactor/scripts/check_style.py skills/code-style-refactor/references/example_text2cypher.py

zip: clean test
	mkdir -p dist
	cd skills && for s in python-agent-dev code-style-refactor; do \
	  zip -qr ../dist/$$s.zip $$s -x '*/__pycache__/*' '*/evals/*' '*.pyc'; \
	done
	@ls -l dist

clean:
	rm -rf dist
