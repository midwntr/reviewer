.PHONY: test eval verify-cases cases demo clean

test:
	python3 -m unittest discover -s tests -v

eval:
	python3 evals/run_evals.py

verify-cases:
	python3 evals/verify_cases.py

cases:
	python3 evals/build_cases.py

demo:
	python3 evals/demo_action.py

clean:
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
