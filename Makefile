.PHONY: verify metrics serve sync
verify:
	python3 tools/verify.py
metrics:
	python3 tools/verify.py --metrics-only
serve:
	python3 -m http.server 8000 --bind 127.0.0.1
sync:
	sh tools/sync.sh
