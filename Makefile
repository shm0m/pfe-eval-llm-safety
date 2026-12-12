.PHONY: smoke test evidence dashboard front brief clean

PYTHON ?= python3

smoke:
	$(PYTHON) scripts/smoke_repo.py

test: smoke

evidence:
	REDTEAM_EVIDENCE_DIR=evidence/local $(PYTHON) scripts/run_before_after_tests.py

dashboard:
	streamlit run dashboard/streamlit_dashboard.py

front:
	$(PYTHON) dashboard/serve_front.py

brief:
	$(PYTHON) scripts/render_project_brief.py

clean:
	rm -f evidence/local/*.csv evidence/local/*.sqlite
	find evidence/local -maxdepth 1 -name '*.jsonl' ! -name audit_log.jsonl -delete
	rm -f evidence/*.csv evidence/*.jsonl evidence/*.sqlite
	rm -rf .evidence_tmp
