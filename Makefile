.PHONY: smoke test evidence dashboard brief clean

PYTHON ?= python3

smoke:
	$(PYTHON) scripts/smoke_repo.py

test: smoke

evidence:
	REDTEAM_EVIDENCE_DIR=evidence/local $(PYTHON) scripts/run_before_after_tests.py

dashboard:
	streamlit run dashboard/streamlit_dashboard.py

brief:
	$(PYTHON) scripts/render_project_brief.py

clean:
	rm -f evidence/local/*.csv evidence/local/*.jsonl evidence/local/*.sqlite
	rm -f evidence/*.csv evidence/*.jsonl evidence/*.sqlite
	rm -rf .evidence_tmp
